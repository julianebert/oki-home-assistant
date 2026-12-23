"""To-do lists for the oki integration."""

from collections.abc import Awaitable
from typing import override

from homeassistant.components.todo import (
    DOMAIN as TODO_DOMAIN,
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import OkiError, ShoppingItem, ShoppingList
from .const import DOMAIN
from .coordinator import OkiConfigEntry, OkiStateCoordinator
from .entity import OkiEntity

PARALLEL_UPDATES = 1


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OkiConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up one to-do list per shopping list and follow later changes."""
    coordinator = entry.runtime_data.state
    known: set[str] = set()

    @callback
    def sync_lists() -> None:
        current = set(coordinator.data.lists)
        async_add_entities(
            OkiShoppingList(coordinator, list_id) for list_id in current - known
        )
        known.clear()
        known.update(current)

        registry = er.async_get(hass)
        unique_ids = {f"{entry.unique_id}_{list_id}" for list_id in current}
        for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
            if entity.domain == TODO_DOMAIN and entity.unique_id not in unique_ids:
                registry.async_remove(entity.entity_id)

    sync_lists()
    entry.async_on_unload(coordinator.async_add_listener(sync_lists))


class OkiShoppingList(OkiEntity[OkiStateCoordinator], TodoListEntity):
    """A shopping list."""

    _attr_translation_key = "shopping_list"
    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
    )

    def __init__(self, coordinator: OkiStateCoordinator, list_id: str) -> None:
        """Initialize the list."""
        super().__init__(coordinator, list_id)
        self._list_id = list_id
        self._attr_name = coordinator.data.lists[list_id].name

    @property
    def _list(self) -> ShoppingList | None:
        return self.coordinator.data.lists.get(self._list_id)

    @property
    @override
    def available(self) -> bool:
        """Return whether the list still exists."""
        return super().available and self._list is not None

    @property
    @override
    def todo_items(self) -> list[TodoItem] | None:
        """Return the items of the list."""
        if self._list is None:
            return None
        return [
            TodoItem(
                uid=item.id,
                summary=item.text,
                status=(
                    TodoItemStatus.COMPLETED
                    if item.checked
                    else TodoItemStatus.NEEDS_ACTION
                ),
            )
            for item in self._list.items
        ]

    @override
    async def async_create_todo_item(self, item: TodoItem) -> None:
        """Add an item."""
        await self._change(
            self.coordinator.client.add_item(self._list_id, item.summary or "")
        )

    @override
    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Check off or rename an item."""
        assert item.uid
        old = self._find(item.uid)
        checked = item.status == TodoItemStatus.COMPLETED
        change: dict[str, str | bool] = {}
        if old is None or old.checked != checked:
            change["checked"] = checked
        # Nur bei echter Änderung, sonst würde oki den Text neu auswerten.
        if item.summary and (old is None or old.text != item.summary.strip()):
            change["text"] = item.summary
        if change:
            await self._change(self.coordinator.client.update_item(item.uid, **change))

    @override
    async def async_delete_todo_items(self, uids: list[str]) -> None:
        """Delete items."""

        async def delete_all() -> None:
            for uid in uids:
                await self.coordinator.client.delete_item(uid)

        await self._change(delete_all())

    def _find(self, uid: str) -> ShoppingItem | None:
        items = self._list.items if self._list else []
        return next((item for item in items if item.id == uid), None)

    async def _change(self, request: Awaitable[None]) -> None:
        try:
            await request
        except OkiError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="change_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        finally:
            await self.coordinator.async_refresh()

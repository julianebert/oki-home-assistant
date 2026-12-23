"""Tests against a mocked oki API."""

import asyncio
from collections.abc import AsyncGenerator, Callable
from datetime import timedelta
from typing import Any
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.oki.api import CONNECTED, OkiError
from homeassistant.config_entries import SOURCE_REAUTH, SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_API_TOKEN, CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util

URL = "https://oki.test"
API = f"{URL}/api/home-assistant"
DATA = {CONF_URL: URL, CONF_API_TOKEN: "oki_ha_test"}

DISH = {
    "title": "Linsensuppe",
    "servings": 4,
    "prepMinutes": 10,
    "cookMinutes": 30,
    "path": "/recipes/r1",
    "imageUrl": "https://db.oki.test/linsen.jpg",
}
MILK = {"id": "i1", "text": "2 l Milch", "checked": False}
BREAD = {"id": "i2", "text": "Brot", "checked": True}


def mock_state(
    mock: AiohttpClientMocker,
    lists: list[dict[str, Any]] | None = None,
    dinner: list[dict[str, Any]] | None = None,
    user: str = "u1",
) -> None:
    """Mock the response with lists and dinner."""
    if lists is None:
        lists = [{"id": "l1", "name": "Einkaufsliste", "items": [MILK, BREAD]}]
    mock.get(
        f"{API}/state",
        json={
            "userId": user,
            "lists": lists,
            "dinner": [DISH] if dinner is None else dinner,
        },
    )


def mock_cook_mode(mock: AiohttpClientMocker, *recipes: str) -> None:
    """Mock the cook mode."""
    mock.get(
        f"{API}/cook-mode", json={"active": bool(recipes), "recipes": list(recipes)}
    )


@pytest.fixture(autouse=True)
def events() -> Any:
    """Replace the open connection: put events or errors, None closes it."""
    queue: asyncio.Queue[str | Exception | None] = asyncio.Queue()

    async def listen(_: Any) -> AsyncGenerator[str]:
        while (event := await queue.get()) is not None:
            if isinstance(event, Exception):
                raise event
            yield event

    with patch("custom_components.oki.api.OkiClient.listen_cook_mode", listen):
        yield queue


async def wait_for(condition: Callable[[], bool]) -> None:
    """Wait until background work leads to the condition."""
    async with asyncio.timeout(2):
        while not condition():
            await asyncio.sleep(0.01)


async def setup(hass: HomeAssistant) -> MockConfigEntry:
    """Set up the integration."""
    entry = MockConfigEntry(domain="oki", unique_id="u1", data=DATA, title="oki")
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def tick(hass: HomeAssistant, seconds: int) -> None:
    """Let time pass so that the coordinators poll again."""
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=seconds))
    await asyncio.sleep(0.05)
    await hass.async_block_till_done()


def state_of(hass: HomeAssistant, entity_id: str) -> str:
    """Return the state of an entity."""
    state = hass.states.get(entity_id)
    assert state, f"{entity_id} missing, have {hass.states.async_entity_ids()}"
    return state.state


async def test_entities(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """All entities show the data from oki."""
    mock_state(aioclient_mock)
    mock_cook_mode(aioclient_mock, "Linsensuppe")
    entry = await setup(hass)

    assert state_of(hass, "todo.oki_einkaufsliste") == "1"
    assert state_of(hass, "binary_sensor.oki_cook_mode") == "on"
    dinner = hass.states.get("sensor.oki_dinner_today")
    assert dinner and dinner.state == "Linsensuppe"
    assert dinner.attributes["entity_picture"] == DISH["imageUrl"]
    assert dinner.attributes["dishes"][0]["cook_minutes"] == 30
    assert dinner.attributes["dishes"][0]["url"] == f"{URL}/recipes/r1"

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_nothing_planned(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Without a plan the sensor says so."""
    mock_state(aioclient_mock, dinner=[])
    mock_cook_mode(aioclient_mock)
    await setup(hass)
    assert state_of(hass, "sensor.oki_dinner_today") == "Nichts geplant"
    assert state_of(hass, "binary_sensor.oki_cook_mode") == "off"


async def test_long_dinner(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Home Assistant allows 255 characters per state."""
    mock_state(aioclient_mock, dinner=[{**DISH, "title": "x" * 200}] * 2)
    mock_cook_mode(aioclient_mock)
    await setup(hass)
    assert len(state_of(hass, "sensor.oki_dinner_today")) == 255


async def test_change_items(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Changes to the list are sent to oki."""
    mock_state(aioclient_mock)
    mock_cook_mode(aioclient_mock)
    await setup(hass)
    aioclient_mock.post(f"{API}/items", json={"ok": True})
    aioclient_mock.patch(f"{API}/items/i1", json={"ok": True})
    aioclient_mock.delete(f"{API}/items/i2", json={"ok": True})

    async def call(action: str, **data: str) -> None:
        aioclient_mock.mock_calls.clear()
        await hass.services.async_call(
            "todo",
            action,
            {"entity_id": "todo.oki_einkaufsliste", **data},
            blocking=True,
        )

    def sent() -> tuple[str, str, Any]:
        method, url, body, _ = aioclient_mock.mock_calls[0]
        return method.upper(), url.path.rsplit("/api/home-assistant/")[1], body

    await call("add_item", item="500 g Mehl")
    assert sent() == ("POST", "items", {"listId": "l1", "text": "500 g Mehl"})
    await call("update_item", item="2 l Milch", status="completed")
    assert sent() == ("PATCH", "items/i1", {"checked": True})
    await call("update_item", item="2 l Milch", rename="Hafermilch")
    assert sent() == ("PATCH", "items/i1", {"text": "Hafermilch"})
    await call("remove_completed_items")
    assert sent()[:2] == ("DELETE", "items/i2")


async def test_lists_come_and_go(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """New lists appear without a restart, deleted ones vanish."""
    mock_state(aioclient_mock)
    mock_cook_mode(aioclient_mock)
    await setup(hass)

    aioclient_mock.clear_requests()
    mock_cook_mode(aioclient_mock)
    mock_state(aioclient_mock, lists=[{"id": "l2", "name": "Baumarkt", "items": []}])
    await tick(hass, 61)
    assert hass.states.async_entity_ids("todo") == ["todo.oki_baumarkt"]


async def test_cook_mode_survives_short_outage(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A short outage must not trigger automations, a long one is visible."""
    mock_state(aioclient_mock)
    mock_cook_mode(aioclient_mock, "Linsensuppe")
    await setup(hass)

    aioclient_mock.clear_requests()
    mock_state(aioclient_mock)
    aioclient_mock.get(f"{API}/cook-mode", status=502)
    for step in range(1, 4):
        await tick(hass, 16 * step)
        assert state_of(hass, "binary_sensor.oki_cook_mode") == "on"
    await tick(hass, 16 * 4)
    assert state_of(hass, "binary_sensor.oki_cook_mode") == "unavailable"


async def test_config_flow(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Errors are shown, then the entry is created, but only once per account."""
    mock_cook_mode(aioclient_mock)

    async def submit(flow_id: str, **data: str) -> Any:
        return await hass.config_entries.flow.async_configure(flow_id, {**DATA, **data})

    flow = await hass.config_entries.flow.async_init(
        "oki", context={"source": SOURCE_USER}
    )
    flow_id = flow["flow_id"]
    assert (await submit(flow_id, url="oki.test"))["errors"] == {"url": "invalid_url"}
    aioclient_mock.get(f"{API}/state", status=401)
    assert (await submit(flow_id))["errors"] == {"base": "invalid_auth"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{API}/state", exc=TimeoutError)
    assert (await submit(flow_id))["errors"] == {"base": "cannot_connect"}
    aioclient_mock.clear_requests()
    mock_state(aioclient_mock)
    mock_cook_mode(aioclient_mock)
    result = await submit(flow_id, url=f"{URL}/ ")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == DATA
    await hass.async_block_till_done()

    flow = await hass.config_entries.flow.async_init(
        "oki", context={"source": SOURCE_USER}
    )
    assert (await submit(flow["flow_id"]))["reason"] == "already_configured"


async def test_new_key_after_revocation(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A revoked key asks for a new one of the same account."""
    aioclient_mock.get(f"{API}/state", status=401)
    entry = await setup(hass)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]

    aioclient_mock.clear_requests()
    mock_state(aioclient_mock)
    mock_cook_mode(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(
        flows[0]["flow_id"], {CONF_API_TOKEN: "oki_ha_new"}
    )
    assert result["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert entry.data[CONF_API_TOKEN] == "oki_ha_new"
    assert entry.state is ConfigEntryState.LOADED


async def test_live_cook_mode(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    events: asyncio.Queue[str | Exception | None],
) -> None:
    """Events switch the sensor without waiting for the next poll."""
    mock_state(aioclient_mock)
    mock_cook_mode(aioclient_mock)
    entry = await setup(hass)
    cook_mode = entry.runtime_data.cook_mode
    events.put_nowait(CONNECTED)
    await wait_for(lambda: cook_mode.update_interval == timedelta(seconds=60))

    states: list[tuple[str, list[str]]] = []
    stop = hass.bus.async_listen(
        "state_changed",
        lambda event: states.append(
            (
                event.data["new_state"].state,
                event.data["new_state"].attributes.get("recipes"),
            )
        ),
    )
    aioclient_mock.clear_requests()
    mock_cook_mode(aioclient_mock, "Linsensuppe")
    events.put_nowait("create")
    await wait_for(lambda: len(states) == 2)
    # Erst schalten, dann den Titel nachreichen.
    assert states == [("on", []), ("on", ["Linsensuppe"])]

    calls = aioclient_mock.call_count
    events.put_nowait("update")
    await wait_for(events.empty)
    assert aioclient_mock.call_count == calls

    aioclient_mock.clear_requests()
    mock_cook_mode(aioclient_mock)
    events.put_nowait("delete")
    await wait_for(lambda: len(states) == 3)
    assert states[-1] == ("off", [])
    stop()

    # Fällt die Verbindung aus, wird wieder öfter abgefragt.
    events.put_nowait(OkiError("weg"))
    await wait_for(lambda: cook_mode.update_interval == timedelta(seconds=15))
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_outdated_answer(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    events: asyncio.Queue[str | Exception | None],
) -> None:
    """An answer from before the event does not switch the sensor off again."""
    mock_state(aioclient_mock)
    mock_cook_mode(aioclient_mock)
    entry = await setup(hass)
    cook_mode = entry.runtime_data.cook_mode
    old, new = cook_mode.data, type(cook_mode.data)(True, ["Linsensuppe"])
    answer = asyncio.Event()
    calls = 0

    async def get_cook_mode(_: Any) -> Any:
        nonlocal calls
        calls += 1
        if calls > 1:
            return new
        await answer.wait()
        return old

    with patch("custom_components.oki.api.OkiClient.get_cook_mode", get_cook_mode):
        poll = hass.async_create_task(cook_mode.async_refresh())
        await wait_for(lambda: calls == 1)
        events.put_nowait("create")
        await wait_for(lambda: cook_mode.data.active)
        answer.set()
        await poll
    assert cook_mode.data == new

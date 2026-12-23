"""Client for the oki API."""

from dataclasses import dataclass
from datetime import date
from typing import Any

from aiohttp import ClientError, ClientSession, ClientTimeout

TIMEOUT = ClientTimeout(total=20)


class OkiError(Exception):
    """oki is not reachable or refused the request."""


class OkiAuthError(OkiError):
    """The access key is not valid (any more)."""


@dataclass(frozen=True)
class CookMode:
    """Open cook modes in the household."""

    active: bool
    recipes: list[str]


@dataclass(frozen=True)
class ShoppingItem:
    """An item on a shopping list."""

    id: str
    text: str
    checked: bool


@dataclass(frozen=True)
class ShoppingList:
    """A shopping list with its items."""

    id: str
    name: str
    items: list[ShoppingItem]


@dataclass(frozen=True)
class Dish:
    """A planned dish."""

    title: str
    servings: float | None
    prep_minutes: int | None
    cook_minutes: int | None
    url: str | None
    image_url: str | None


@dataclass(frozen=True)
class OkiState:
    """Shopping lists and the dinner of one day."""

    user_id: str
    lists: dict[str, ShoppingList]
    dinner: list[Dish]


class OkiClient:
    """Talks to the oki API with the access key of one user."""

    def __init__(self, session: ClientSession, url: str, key: str) -> None:
        """Initialize the client."""
        self._session = session
        self._url = url.rstrip("/")
        self._headers = {"Authorization": f"Bearer {key}"}

    async def get_cook_mode(self) -> CookMode:
        """Return whether someone is cooking."""
        data = await self._request("GET", "cook-mode")
        try:
            return CookMode(active=data["active"], recipes=data["recipes"])
        except (KeyError, TypeError) as err:
            raise OkiError("Unexpected response") from err

    async def get_state(self, day: date) -> OkiState:
        """Return the shopping lists and the dinner of the given day."""
        data = await self._request("GET", "state", params={"date": day.isoformat()})
        try:
            return OkiState(
                user_id=data["userId"],
                lists={
                    entry["id"]: ShoppingList(
                        id=entry["id"],
                        name=entry["name"],
                        items=[ShoppingItem(**item) for item in entry["items"]],
                    )
                    for entry in data["lists"]
                },
                dinner=[
                    Dish(
                        title=dish["title"],
                        servings=dish["servings"],
                        prep_minutes=dish["prepMinutes"],
                        cook_minutes=dish["cookMinutes"],
                        url=f"{self._url}{dish['path']}" if dish["path"] else None,
                        image_url=dish["imageUrl"],
                    )
                    for dish in data["dinner"]
                ],
            )
        except (KeyError, TypeError) as err:
            raise OkiError("Unexpected response") from err

    async def add_item(self, list_id: str, text: str) -> None:
        """Add an item such as "2 l Milch"."""
        await self._request("POST", "items", json={"listId": list_id, "text": text})

    async def update_item(self, item_id: str, **change: Any) -> None:
        """Change `text` and/or `checked` of an item."""
        await self._request("PATCH", f"items/{item_id}", json=change)

    async def delete_item(self, item_id: str) -> None:
        """Delete an item."""
        await self._request("DELETE", f"items/{item_id}")

    async def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        try:
            async with self._session.request(
                method,
                f"{self._url}/api/home-assistant/{path}",
                headers=self._headers,
                timeout=TIMEOUT,
                allow_redirects=False,
                **kwargs,
            ) as response:
                if response.status == 401:
                    raise OkiAuthError("Access key rejected")
                if response.status != 200:
                    raise OkiError(f"HTTP status {response.status}")
                return await response.json()
        except (ClientError, TimeoutError, ValueError) as err:
            raise OkiError(str(err) or type(err).__name__) from err

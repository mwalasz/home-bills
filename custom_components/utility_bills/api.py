"""HTTP and WebSocket API used by the Bills page."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from http import HTTPStatus
from typing import Any

import voluptuous as vol
from aiohttp import BodyPartReader, web
from homeassistant.components import websocket_api
from homeassistant.components.http import KEY_HASS, KEY_HASS_USER, HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import CoreState, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect

from . import documents, similar, stats
from .const import (
    CATEGORIES,
    CATEGORY_UNITS,
    COLORS,
    CONF_ADMIN_ONLY,
    CONF_KEEP_FILE,
    DEFAULT_ADMIN_ONLY,
    DEFAULT_COLORS,
    DEFAULT_KEEP_FILE,
    DOMAIN,
    KEEP_FILE_CHOICES,
    KEEP_ORIGINAL,
    MAX_FILE_SIZE,
    MAX_PAGES,
    SIGNAL_UPDATED,
)
from .layout import Word
from .manager import FIELDS, BillManager, DuplicateBillError

_FILE_HEADERS = {
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "sandbox; default-src 'none'",
}

_FAILED = (
    ConfigEntryState.SETUP_ERROR,
    ConfigEntryState.SETUP_RETRY,
    ConfigEntryState.MIGRATION_ERROR,
    ConfigEntryState.FAILED_UNLOAD,
)


def _get_manager(hass: HomeAssistant) -> BillManager | None:
    entries = hass.config_entries.async_loaded_entries(DOMAIN)
    return entries[0].runtime_data if entries else None


def _why_not(hass: HomeAssistant) -> tuple[str, str]:
    """Return a code and a message for why there is no manager right now."""
    entries = hass.config_entries.async_entries(DOMAIN)
    if not entries:
        return "not_set_up", "Home Bills is not set up"
    if entries[0].disabled_by:
        return "disabled", "Home Bills is disabled"
    if entries[0].state in _FAILED:
        return "failed", "Home Bills could not start"
    if hass.state is not CoreState.running:
        return "ha_starting", "Home Assistant is still starting"
    return "starting", "Home Bills is still starting"


def _may_use(manager: BillManager, user: Any) -> bool:
    return user.is_admin or not manager.entry.options.get(
        CONF_ADMIN_ONLY, DEFAULT_ADMIN_ONLY
    )


@callback
def async_register(hass: HomeAssistant) -> None:
    """Register everything once."""
    hass.http.register_view(UploadView())
    hass.http.register_view(FileView())
    hass.http.register_view(PageView())
    for command in (
        ws_subscribe,
        ws_save,
        ws_find_similar,
        ws_set_colors,
        ws_paid,
        ws_delete,
        ws_ocr,
        ws_find_personal,
    ):
        websocket_api.async_register_command(hass, command)


# --- HTTP ---------------------------------------------------------------------


class _BillView(HomeAssistantView):
    requires_auth = True

    def _manager(self, request: web.Request) -> BillManager:
        manager = _get_manager(request.app[KEY_HASS])
        if manager is None:
            raise web.HTTPServiceUnavailable(
                text=json.dumps({"message": _why_not(request.app[KEY_HASS])[1]}),
                content_type="application/json",
            )
        if not _may_use(manager, request[KEY_HASS_USER]):
            raise web.HTTPForbidden
        return manager

    def _bill(
        self, request: web.Request, bill_id: str
    ) -> tuple[BillManager, dict[str, Any]]:
        manager = self._manager(request)
        bill = manager.bills.get(bill_id)
        if bill is None or not bill["file"]:
            raise web.HTTPNotFound
        return manager, bill


class UploadView(_BillView):
    """Take a new bill."""

    url = f"/api/{DOMAIN}/upload"
    name = f"api:{DOMAIN}:upload"

    async def post(self, request: web.Request) -> web.Response:
        """Store one file and return the draft read from it."""
        manager = self._manager(request)
        # The default limit of Home Assistant is lower than a phone photo needs.
        request._client_max_size = MAX_FILE_SIZE + 65536
        reader = await request.multipart()
        part = await reader.next()
        if not isinstance(part, BodyPartReader) or part.name != "file":
            return self.json_message("No file received", HTTPStatus.BAD_REQUEST)
        data = bytearray()
        while chunk := await part.read_chunk(65536):
            data += chunk
            if len(data) > MAX_FILE_SIZE:
                return self.json_message(
                    "The file is larger than 25 MB", HTTPStatus.REQUEST_ENTITY_TOO_LARGE
                )
        try:
            bill = await manager.async_add_file(part.filename or "bill", bytes(data))
        except DuplicateBillError as err:
            return self.json(
                {"message": str(err), "duplicate_of": err.bill_id}, HTTPStatus.CONFLICT
            )
        except HomeAssistantError as err:
            return self.json_message(str(err), HTTPStatus.BAD_REQUEST)
        return self.json(bill)


class FileView(_BillView):
    """Give back the original file."""

    url = f"/api/{DOMAIN}/{{bill_id}}/file"
    name = f"api:{DOMAIN}:file"

    async def get(self, request: web.Request, bill_id: str) -> web.StreamResponse:
        """Send the file."""
        manager, bill = self._bill(request, bill_id)
        return web.FileResponse(
            manager.path(bill),
            headers={**_FILE_HEADERS, "Content-Type": bill["file"]["mime"]},
        )


class PageView(_BillView):
    """Show a page of a bill as an image."""

    url = f"/api/{DOMAIN}/{{bill_id}}/page/{{number:\\d+}}"
    name = f"api:{DOMAIN}:page"

    async def get(
        self, request: web.Request, bill_id: str, number: str
    ) -> web.Response:
        """Render the page."""
        manager, bill = self._bill(request, bill_id)
        try:
            image = await request.app[KEY_HASS].async_add_executor_job(
                documents.render_page,
                manager.path(bill),
                bill["file"]["mime"],
                int(number),
            )
        except (documents.DocumentError, FileNotFoundError) as err:
            raise web.HTTPNotFound from err
        return web.Response(
            body=image, content_type="image/jpeg", headers=_FILE_HEADERS
        )


# --- WebSocket ----------------------------------------------------------------

type _Handler = Callable[
    [BillManager, websocket_api.ActiveConnection, dict[str, Any]], Awaitable[Any]
]


def _command(schema: dict[Any, Any]) -> Callable[[_Handler], Any]:
    """Wrap a handler with the access check and error reporting."""

    def decorator(handler: _Handler) -> Any:
        @websocket_api.websocket_command(schema)
        @websocket_api.async_response
        async def wrapper(
            hass: HomeAssistant,
            connection: websocket_api.ActiveConnection,
            msg: dict[str, Any],
        ) -> None:
            manager = _get_manager(hass)
            if manager is None:
                connection.send_error(msg["id"], *_why_not(hass))
                return
            if not _may_use(manager, connection.user):
                connection.send_error(msg["id"], "unauthorized", "Unauthorized")
                return
            try:
                result = await handler(manager, connection, msg)
            except HomeAssistantError as err:
                connection.send_error(msg["id"], "invalid", str(err))
                return
            connection.send_result(msg["id"], result)

        return wrapper

    return decorator


def _snapshot(manager: BillManager) -> dict[str, Any]:
    cost, usage = stats.daily_series(manager.bills.values())
    return {
        "bills": sorted(manager.bills.values(), key=stats.bill_date, reverse=True),
        "cost": stats.monthly(cost),
        "usage": stats.monthly(usage),
        "categories": CATEGORIES,
        "category_units": CATEGORY_UNITS,
        "colors": {**DEFAULT_COLORS, **manager.colors},
        "palette": COLORS,
        "currency": manager.hass.config.currency,
        "keep_file": manager.entry.options.get(CONF_KEEP_FILE, DEFAULT_KEEP_FILE),
    }


@_command({vol.Required("type"): f"{DOMAIN}/subscribe"})
async def ws_subscribe(
    manager: BillManager,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Send everything now and after each change."""
    hass = manager.hass

    @callback
    def _send() -> None:
        # A reload, such as after a change of the options, makes a new manager.
        current = _get_manager(hass)
        if current and _may_use(current, connection.user):
            connection.send_message(
                websocket_api.event_message(msg["id"], _snapshot(current))
            )

    connection.subscriptions[msg["id"]] = async_dispatcher_connect(
        hass, SIGNAL_UPDATED, _send
    )
    # The result must reach the page before the first event.
    hass.loop.call_soon(_send)


_MONTH = vol.All(str, vol.Match(r"^20\d\d-(0[1-9]|1[0-2])$"))
_FRACTION = vol.All(vol.Coerce(float), vol.Range(min=0, max=1))


@_command(
    {
        vol.Required("type"): f"{DOMAIN}/save",
        vol.Optional("bill_id"): str,
        vol.Required("fields"): {vol.Optional(key): FIELDS[key] for key in FIELDS},
        vol.Optional("keep_file", default=KEEP_ORIGINAL): vol.In(KEEP_FILE_CHOICES),
        # Per page, a list of [x0, y0, x1, y1] as fractions of the page.
        vol.Optional("boxes"): vol.All(
            [vol.All([vol.ExactSequence([_FRACTION] * 4)], vol.Length(max=500))],
            vol.Length(max=MAX_PAGES),
        ),
        # Also add the bill for each month from the first to the last one.
        vol.Optional("months"): vol.ExactSequence([_MONTH, _MONTH]),
    }
)
async def ws_save(
    manager: BillManager,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> dict[str, Any]:
    """Save and confirm a bill, or add one that has no file."""
    return await manager.async_save(
        msg.get("bill_id"),
        msg["fields"],
        msg["keep_file"],
        msg.get("boxes"),
        msg.get("months"),
    )


@_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_colors",
        # Categories left out get their usual colour.
        vol.Required("colors"): {vol.In(CATEGORIES): vol.In(COLORS)},
    }
)
async def ws_set_colors(
    manager: BillManager,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Choose the colours of the categories."""
    await manager.async_set_colors(msg["colors"])


@_command(
    {
        vol.Required("type"): f"{DOMAIN}/find_similar",
        vol.Optional("bill_id"): str,
        vol.Required("fields"): {vol.Optional(key): FIELDS[key] for key in FIELDS},
    }
)
async def ws_find_similar(
    manager: BillManager,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> list[str]:
    """Return the ids of saved bills that look like the one being entered."""
    bill = {
        "currency": manager.hass.config.currency,
        **msg["fields"],
        "id": msg.get("bill_id"),
    }
    return similar.find(bill, manager.bills.values())


@_command(
    {
        vol.Required("type"): f"{DOMAIN}/set_paid",
        vol.Required("bill_id"): str,
        vol.Required("paid"): bool,
    }
)
async def ws_paid(
    manager: BillManager,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Mark a bill as paid or unpaid."""
    await manager.async_set_paid(msg["bill_id"], msg["paid"])


@_command({vol.Required("type"): f"{DOMAIN}/delete", vol.Required("bill_id"): str})
async def ws_delete(
    manager: BillManager,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Delete a bill."""
    await manager.async_delete(msg["bill_id"])


@_command(
    {vol.Required("type"): f"{DOMAIN}/find_personal", vol.Required("bill_id"): str}
)
async def ws_find_personal(
    manager: BillManager,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> list[Any]:
    """Return the areas of the file that hold personal details."""
    return await manager.async_find_personal(msg["bill_id"])


_COORDINATE = vol.All(vol.Coerce(float), vol.Range(min=-1e5, max=1e5))


@_command(
    {
        vol.Required("type"): f"{DOMAIN}/ocr",
        vol.Required("bill_id"): str,
        # Per page, a list of [text, x0, y0, x1, y1] made level for reading, then
        # the same box as fractions of the page image.
        vol.Required("pages"): vol.All(
            [
                vol.All(
                    [
                        vol.ExactSequence(
                            [vol.All(str, vol.Length(max=200)), *[_COORDINATE] * 8]
                        )
                    ],
                    vol.Length(max=5000),
                )
            ],
            vol.Length(max=MAX_PAGES),
        ),
        # Leave the fields as they are, and only find what to hide or pick.
        vol.Optional("keep_fields", default=False): bool,
    }
)
async def ws_ocr(
    manager: BillManager,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> dict[str, Any]:
    """Fill a draft from the words the browser recognised."""
    pages = [
        [Word(*word[:5], area=tuple(word[5:])) for word in page]
        for page in msg["pages"]
    ]
    return await manager.async_apply_ocr(msg["bill_id"], pages, msg["keep_fields"])

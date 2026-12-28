"""Let AI Task open a bill's file. Bills are not listed in the media browser."""

from __future__ import annotations

from homeassistant.components.media_source import (
    BrowseMediaSource,
    MediaSource,
    MediaSourceItem,
    PlayMedia,
    Unresolvable,
)
from homeassistant.components.media_source.error import BrowseError
from homeassistant.core import HomeAssistant

from .const import DOMAIN


async def async_get_media_source(hass: HomeAssistant) -> BillMediaSource:
    """Set up the media source."""
    return BillMediaSource(hass)


class BillMediaSource(MediaSource):
    """Resolve a bill id to its file."""

    name = "Utility Bills"

    def __init__(self, hass: HomeAssistant) -> None:
        """Initialize the source."""
        super().__init__(DOMAIN)
        self.hass = hass

    async def async_resolve_media(self, item: MediaSourceItem) -> PlayMedia:
        """Return the file. Its URL still checks who asks."""
        for entry in self.hass.config_entries.async_loaded_entries(DOMAIN):
            manager = entry.runtime_data
            bill = manager.bills.get(item.identifier)
            if bill and bill["file"]:
                return PlayMedia(
                    f"/api/{DOMAIN}/{bill['id']}/file",
                    bill["file"]["mime"],
                    path=manager.path(bill),
                )
        raise Unresolvable("Unknown bill")

    async def async_browse_media(self, item: MediaSourceItem) -> BrowseMediaSource:
        """Refuse to list bills, because every user can open the media browser."""
        raise BrowseError("Open bills from the Bills page")

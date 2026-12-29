"""The integration inside Home Assistant."""

from __future__ import annotations

import asyncio
import io
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from aiohttp import FormData
from homeassistant.components import media_source
from homeassistant.components.ai_task import (
    DATA_COMPONENT,
    AITaskEntity,
    AITaskEntityFeature,
    GenDataTaskResult,
)
from homeassistant.components.media_player import BrowseError
from homeassistant.components.media_source import Unresolvable
from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.config_entries import ConfigEntryDisabler, ConfigEntryState
from homeassistant.core import CoreState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from PIL import Image
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from .samples import ELECTRICITY, GAS, PERSONAL, make_pdf

DOMAIN = "utility_bills"


def form(data: bytes, name: str = "bill.pdf") -> FormData:
    """Build an upload."""
    result = FormData()
    result.add_field("file", data, filename=name)
    return result


async def upload(client, data: bytes, name: str = "bill.pdf"):
    """Upload a file."""
    return await client.post(f"/api/{DOMAIN}/upload", data=form(data, name))


async def ws(client, kind: str, **values):
    """Send a command and return the answer."""
    await client.send_json_auto_id({"type": f"{DOMAIN}/{kind}", **values})
    return await client.receive_json()


async def test_upload_check_and_statistics(
    entry, hass, hass_client, hass_ws_client
) -> None:
    """The whole way from a PDF to long-term statistics."""
    client, socket = await hass_client(), await hass_ws_client()
    response = await upload(client, make_pdf(ELECTRICITY))
    assert response.status == 200
    bill = await response.json()
    assert (bill["status"], bill["source"]) == ("draft", "text")
    assert (bill["amount"], bill["usage"]) == (423.17, 412)
    assert hass.states.get("sensor.electricity_latest_bill") is None

    answer = await ws(
        socket,
        "save",
        bill_id=bill["id"],
        fields={
            "paid": False,
            "amount": 610.0,
            "period_start": "2026-04-01",
            "period_end": "2026-05-31",
        },
    )
    assert answer["success"], answer
    assert answer["result"]["status"] == "confirmed"
    await async_wait_recording_done(hass)
    await hass.async_block_till_done()

    state = hass.states.get("sensor.electricity_latest_bill")
    assert float(state.state) == 610
    assert state.attributes["usage"] == 412
    assert float(hass.states.get("sensor.bills_unpaid_bills").state) == 610
    assert hass.states.get("sensor.bills_next_payment_due").state == "2026-06-22"

    async def _statistics():
        return await get_instance(hass).async_add_executor_job(
            statistics_during_period,
            hass,
            dt_util.utc_from_timestamp(0),
            None,
            None,
            "month",
            None,
            {"change"},
        )

    result = await _statistics()
    cost = [row["change"] for row in result[f"{DOMAIN}:electricity_cost_pln"]]
    assert cost == [pytest.approx(300, abs=0.01), pytest.approx(310, abs=0.01)]
    usage = result[f"{DOMAIN}:electricity_usage_kwh"]
    assert sum(row["change"] for row in usage) == pytest.approx(412, abs=0.01)

    # Paying and deleting reach the sensors, the statistics and the disk.
    assert (await ws(socket, "set_paid", bill_id=bill["id"], paid=True))["success"]
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.bills_unpaid_bills").state) == 0
    path = entry.runtime_data.path(bill)
    assert path.exists()
    assert (await ws(socket, "delete", bill_id=bill["id"]))["success"]
    await async_wait_recording_done(hass)
    assert not path.exists()
    assert not await _statistics()


async def test_ocr_words(entry, hass, hass_client, hass_ws_client) -> None:
    """A photo waits for OCR, and its words fill the fields."""
    client, socket = await hass_client(), await hass_ws_client()
    buffer = io.BytesIO()
    Image.new("RGB", (800, 1000), "white").save(buffer, "JPEG")
    bill = await (await upload(client, buffer.getvalue(), "photo.jpg")).json()
    assert bill["source"] is None

    page = await client.get(f"/api/{DOMAIN}/{bill['id']}/page/0")
    assert page.status == 200
    assert (await client.get(f"/api/{DOMAIN}/{bill['id']}/page/1")).status == 404

    words = []
    for x, y, text, size in GAS:
        for word in text.split(" "):
            width = len(word) * size * 0.6
            words.append(
                [
                    word,
                    x,
                    y - size,
                    x + width,
                    y,
                    x / 595,
                    (y - size) / 842,
                    min(1, (x + width) / 595),
                    y / 842,
                ]
            )
            x += width + size * 0.4
    answer = await ws(socket, "ocr", bill_id=bill["id"], pages=[words])
    assert answer["success"], answer
    assert answer["result"]["source"] == "ocr"
    assert answer["result"]["amount"] == 753.01
    assert answer["result"]["category"] == "gas"


async def test_seller_is_remembered(entry, hass, hass_client, hass_ws_client) -> None:
    """A correction carries over to the next bill of the same seller."""
    client, socket = await hass_client(), await hass_ws_client()
    bill = await (await upload(client, make_pdf(ELECTRICITY))).json()
    fields = {"provider": "My power company", "category": "other"}
    assert (await ws(socket, "save", bill_id=bill["id"], fields=fields))["success"]
    second = make_pdf([*ELECTRICITY, (40, 500, "Kolejna faktura", 9)])
    bill = await (await upload(client, second)).json()
    assert (bill["provider"], bill["category"]) == ("My power company", "other")


async def test_rejected_files(entry, hass, hass_client) -> None:
    """Duplicates, unknown types, broken and oversized files are refused."""
    client = await hass_client()
    data = make_pdf(GAS)
    first = await (await upload(client, data)).json()
    again = await upload(client, data)
    assert again.status == 409
    assert (await again.json())["duplicate_of"] == first["id"]
    assert (await upload(client, b"<html>", "x.pdf")).status == 400
    assert (await upload(client, b"%PDF-1.4 broken")).status == 400
    with patch("custom_components.utility_bills.api.MAX_FILE_SIZE", 10):
        assert (await upload(client, data)).status == 413
    assert len(entry.runtime_data.bills) == 1
    assert len(list(entry.runtime_data.folder.iterdir())) == 1


@pytest.mark.parametrize(
    "fields",
    [
        {"amount": 5.0},
        {"category": "gas", "amount": 5.0},
        {"category": "gas", "amount": 5.0, "period_start": "2026-01-01"},
        {
            "category": "gas",
            "amount": 5.0,
            "period_start": "2026-02-01",
            "period_end": "2026-01-01",
        },
        {"category": "gas", "amount": 5.0, "issue_date": "2026-01-01", "usage": 3},
        {"category": "spaceship"},
        {"amount": "NaN"},
    ],
)
async def test_invalid_fields(entry, hass, hass_ws_client, fields) -> None:
    """A bill that cannot be counted is not saved."""
    answer = await ws(await hass_ws_client(), "save", fields=fields)
    assert not answer["success"]
    assert not entry.runtime_data.bills


async def test_access(
    entry,
    hass,
    hass_client,
    hass_client_no_auth,
    hass_ws_client,
    hass_read_only_access_token,
) -> None:
    """Only administrators see bills, until the option allows everyone."""
    bill = await (await upload(await hass_client(), make_pdf(GAS))).json()
    url = f"/api/{DOMAIN}/{bill['id']}/file"
    assert (await (await hass_client_no_auth()).get(url)).status == 401

    member = await hass_client(hass_read_only_access_token)
    socket = await hass_ws_client(hass, hass_read_only_access_token)
    assert (await member.get(url)).status == 403
    assert (await upload(member, b"")).status == 403
    assert (await ws(socket, "subscribe"))["error"]["code"] == "unauthorized"

    hass.config_entries.async_update_entry(entry, options={"admin_only": False})
    await hass.async_block_till_done()
    assert (await ws(socket, "subscribe"))["success"]
    event = await socket.receive_json()
    assert [item["id"] for item in event["event"]["bills"]] == [bill["id"]]


async def test_ai_result_and_fallback(entry, hass, hass_client) -> None:
    """The AI fields are used when valid, and local reading when it fails."""
    client = await hass_client()
    object.__setattr__(entry, "options", {"ai_task_entity": "ai_task.test"})
    target = "homeassistant.components.ai_task.async_generate_data"

    result = SimpleNamespace(
        data={
            "category": "gas",
            "amount": 12.5,
            "issue_date": "soon",
            "currency": "EUR",
            "status": "confirmed",
        }
    )

    with patch(target, return_value=result) as call:
        bill = await (await upload(client, make_pdf(ELECTRICITY))).json()
    assert call.call_args.kwargs["entity_id"] == "ai_task.test"
    assert (bill["source"], bill["amount"], bill["currency"]) == ("ai", 12.5, "EUR")
    assert (bill["status"], bill["issue_date"]) == ("draft", None)

    with patch(target, side_effect=TimeoutError("slow")):
        bill = await (await upload(client, make_pdf(GAS))).json()
    assert (bill["source"], bill["amount"]) == ("text", 753.01)
    assert "slow" in bill["ai_error"]


async def test_keep_redacted_copy(entry, hass, hass_client, hass_ws_client) -> None:
    """The original is replaced, and drafts leave no personal data behind."""
    client, socket = await hass_client(), await hass_ws_client()
    data = make_pdf(PERSONAL)
    bill = await (await upload(client, data, "90012345.pdf")).json()
    assert bill["candidates"]["amounts"]
    boxes = (await ws(socket, "find_personal", bill_id=bill["id"]))["result"]
    assert boxes == bill["personal"] != [[]]

    request = {"bill_id": bill["id"], "fields": {}, "keep_file": "redacted"}
    answer = await ws(socket, "save", **request, boxes=[[]])
    assert answer["error"]["message"] == "Mark at least one area to hide"
    assert entry.runtime_data.bills[bill["id"]]["status"] == "draft"

    answer = await ws(socket, "save", **request, boxes=boxes)
    assert answer["success"], answer
    saved = answer["result"]
    assert (saved["file"]["name"], saved["file"]["redacted"]) == ("bill.pdf", True)
    assert not {"candidates", "personal", "ai_error"} & saved.keys()
    files = list(entry.runtime_data.folder.iterdir())
    assert len(files) == 1
    assert files[0].read_bytes() != data
    assert (await client.get(f"/api/{DOMAIN}/{bill['id']}/page/0")).status == 200
    assert (await upload(client, data)).status == 409


async def test_keep_no_file(entry, hass, hass_client, hass_ws_client) -> None:
    """Only the fields stay, and the same file is still recognised."""
    client, socket = await hass_client(), await hass_ws_client()
    data = make_pdf(PERSONAL)
    bill = await (await upload(client, data)).json()
    answer = await ws(
        socket, "save", bill_id=bill["id"], fields={}, keep_file="nothing"
    )
    assert answer["result"]["file"] is None
    assert not list(entry.runtime_data.folder.iterdir())
    assert (await client.get(f"/api/{DOMAIN}/{bill['id']}/file")).status == 404
    assert (await upload(client, data)).status == 409


async def test_failed_copy_saves_nothing(
    entry, hass, hass_client, hass_ws_client
) -> None:
    """A bill never claims to be hidden when it is not."""
    client, socket = await hass_client(), await hass_ws_client()
    bill = await (await upload(client, make_pdf(PERSONAL))).json()
    target = "custom_components.utility_bills.documents.redact"
    with patch(target, side_effect=OSError("disk full")):
        answer = await ws(
            socket,
            "save",
            bill_id=bill["id"],
            fields={},
            keep_file="redacted",
            boxes=[[[0, 0, 1, 0.5]]],
        )
    assert not answer["success"]
    assert entry.runtime_data.bills[bill["id"]]["status"] == "draft"
    assert entry.runtime_data.path(bill).exists()


async def test_uncounted_bill(entry, hass, hass_client, hass_ws_client) -> None:
    """A bill kept out of the statistics may lack an amount, and is remembered."""
    client, socket = await hass_client(), await hass_ws_client()
    bill = await (await upload(client, make_pdf(ELECTRICITY))).json()
    fields = {"count_cost": False, "amount": None}
    answer = await ws(socket, "save", bill_id=bill["id"], fields=fields)
    assert answer["success"], answer
    await async_wait_recording_done(hass)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.electricity_latest_bill").state == "unknown"
    assert float(hass.states.get("sensor.bills_cost_this_year").state) == 0

    second = make_pdf([*ELECTRICITY, (40, 500, "Kolejna faktura", 9)])
    bill = await (await upload(client, second)).json()
    assert (bill["count_cost"], bill["count_usage"]) == (False, True)


async def test_bills_of_the_first_version(entry, hass, hass_storage) -> None:
    """Bills saved by 0.1.0 load, count, and keep their file."""
    manager = entry.runtime_data
    await manager.async_save(
        None, {"category": "gas", "amount": 50.0, "issue_date": "2026-05-01"}
    )
    stored = hass_storage[DOMAIN]["data"]["bills"][0]
    for key in ("count_cost", "count_usage", "file_hash"):
        del stored[key]
    stored["file"] = {"name": "a.pdf", "mime": "application/pdf", "sha256": "abc"}
    await manager.async_load()
    (bill,) = manager.bills.values()
    assert (bill["count_cost"], bill["count_usage"]) == (True, True)
    assert bill["file_hash"] == "abc"


async def test_options(entry, hass, hass_ws_client) -> None:
    """The choice made in the options reaches the page."""
    socket = await hass_ws_client()
    assert (await ws(socket, "subscribe"))["success"]
    assert (await socket.receive_json())["event"]["keep_file"] == "redacted"
    flow = await hass.config_entries.options.async_init(entry.entry_id)
    assert flow["type"] == "form"
    options = {"admin_only": True, "keep_file": "nothing"}
    result = await hass.config_entries.options.async_configure(flow["flow_id"], options)
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()
    socket = await hass_ws_client()
    assert (await ws(socket, "subscribe"))["success"]
    assert (await socket.receive_json())["event"]["keep_file"] == "nothing"


async def test_repeat(entry, hass, hass_ws_client, freezer) -> None:
    """A bill is copied to other months, and later months do not count yet."""
    socket = await hass_ws_client()
    freezer.move_to("2026-03-10T12:00:00+00:00")
    fields = {
        "category": "rent",
        "provider": "Spółdzielnia",
        "amount": 1000.0,
        "period_start": "2026-01-01",
        "period_end": "2026-01-31",
        "due_date": "2026-01-10",
        "invoice_number": "1/2026",
        "paid": False,
    }
    answer = await ws(socket, "save", fields=fields, months=["2026-01", "2026-06"])
    assert answer["success"], answer
    assert answer["result"]["copies"] == 5
    bills = sorted(entry.runtime_data.bills.values(), key=lambda b: b["due_date"])
    assert [b["due_date"][:7] for b in bills] == [f"2026-0{i}" for i in range(1, 7)]
    assert [b["invoice_number"] for b in bills] == ["1/2026"] + [None] * 5
    assert len({b["id"] for b in bills}) == 6
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.bills_unpaid_bills").state) == 3000
    latest = hass.states.get("sensor.rent_latest_bill")
    assert latest.attributes["period_start"] == "2026-03-01"

    # Once more adds only what is missing, and a wrong range adds nothing.
    again = {"bill_id": answer["result"]["id"], "fields": {}}
    answer = await ws(socket, "save", **again, months=["2026-05", "2026-07"])
    assert answer["result"]["copies"] == 1
    assert not (await ws(socket, "save", **again, months=["2026-05", "2026-04"]))[
        "success"
    ]
    assert not (await ws(socket, "save", **again, months=["2026-13", "2026-14"]))[
        "success"
    ]
    assert len(entry.runtime_data.bills) == 7


GAS_BILL = {
    "category": "gas",
    "provider": "P",
    "amount": 100.0,
    "currency": "PLN",
    "issue_date": "2026-05-01",
}


async def daily_statistics(hass) -> dict:
    """Return what the recorder holds."""
    await async_wait_recording_done(hass)
    return await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        dt_util.utc_from_timestamp(0),
        None,
        None,
        "day",
        None,
        {"change"},
    )


@pytest.mark.parametrize("key", ["issue_date", "due_date"])
@pytest.mark.parametrize("day", ["0026-05-01", "1026-05-01", "9999-05-01"])
async def test_mistyped_year(entry, hass, hass_ws_client, day, key) -> None:
    """A wrong year is refused, and does not get in the way of the next bill."""
    socket = await hass_ws_client()
    answer = await ws(socket, "save", fields={**GAS_BILL, key: day})
    assert answer["error"]["message"] == "Check the year in the dates"
    assert not entry.runtime_data.bills
    assert (await ws(socket, "save", fields=GAS_BILL))["success"]


async def test_statistics_never_block_a_bill(
    entry, hass, hass_ws_client, hass_storage
) -> None:
    """A bill is saved when the recorder refuses it, and published later."""
    socket = await hass_ws_client()
    target = "custom_components.utility_bills.manager.async_add_external_statistics"
    with patch(target, side_effect=HomeAssistantError("no")):
        assert (await ws(socket, "save", fields=GAS_BILL))["success"]
    assert len(hass_storage[DOMAIN]["data"]["bills"]) == 1
    assert not await daily_statistics(hass)
    water = {**GAS_BILL, "category": "water"}
    assert (await ws(socket, "save", fields=water))["success"]
    assert set(await daily_statistics(hass)) == {
        f"{DOMAIN}:gas_cost_pln",
        f"{DOMAIN}:water_cost_pln",
    }


@pytest.mark.parametrize("zone", ["Asia/Kolkata", "Asia/Kathmandu", "Europe/Warsaw"])
async def test_time_zones(entry, hass, hass_ws_client, zone) -> None:
    """The cost lands on the local day, also where midnight is no full UTC hour."""
    await hass.config.async_set_time_zone(zone)
    assert (await ws(await hass_ws_client(), "save", fields=GAS_BILL))["success"]
    (row,) = (await daily_statistics(hass))[f"{DOMAIN}:gas_cost_pln"]
    start = dt_util.as_local(dt_util.utc_from_timestamp(row["start"]))
    assert f"{start:%Y-%m-%d}" == "2026-05-01"
    assert row["change"] == 100


async def test_lost_statistics_come_back(entry, hass, hass_ws_client) -> None:
    """Statistics that are gone from the database are published at the next start."""
    assert (await ws(await hass_ws_client(), "save", fields=GAS_BILL))["success"]
    before = await daily_statistics(hass)
    assert before
    get_instance(hass).async_clear_statistics(list(before))
    assert not await daily_statistics(hass)
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert await daily_statistics(hass) == before

    # Nothing is written when nothing is missing.
    target = "custom_components.utility_bills.manager.async_add_external_statistics"
    with patch(target) as publish:
        assert await hass.config_entries.async_reload(entry.entry_id)
    publish.assert_not_called()


async def test_open_page_follows_options(
    entry, hass, hass_ws_client, hass_read_only_access_token
) -> None:
    """A page that stays open gets the new options, bills and access."""
    page, other = await hass_ws_client(), await hass_ws_client()
    hass.config_entries.async_update_entry(entry, options={"admin_only": False})
    await hass.async_block_till_done()
    member = await hass_ws_client(hass, hass_read_only_access_token)
    for socket in (page, member):
        assert (await ws(socket, "subscribe"))["success"]
        assert not (await socket.receive_json())["event"]["bills"]

    options = {"admin_only": True, "keep_file": "nothing"}
    hass.config_entries.async_update_entry(entry, options=options)
    await hass.async_block_till_done()
    assert (await page.receive_json())["event"]["keep_file"] == "nothing"
    assert (await ws(other, "save", fields=GAS_BILL))["success"]
    assert len((await page.receive_json())["event"]["bills"]) == 1
    # The member may not see bills any more, so nothing came before this answer.
    assert (await ws(member, "subscribe"))["error"]["code"] == "unauthorized"


async def test_other_currency(entry, hass, hass_ws_client, freezer) -> None:
    """Sensors work when no bill is in the currency of Home Assistant."""
    socket = await hass_ws_client()
    freezer.move_to("2026-05-10T12:00:00+00:00")
    hass.config.currency = "EUR"
    fields = {**GAS_BILL, "due_date": "2026-05-20", "paid": False}
    assert (await ws(socket, "save", fields=fields))["success"]
    await hass.async_block_till_done()
    for name in ("bills_cost_this_year", "bills_unpaid_bills", "gas_cost_this_year"):
        state = hass.states.get(f"sensor.{name}")
        assert float(state.state) == 100
        assert state.attributes["unit_of_measurement"] == "PLN"

    # Once a bill is in that currency, the sums are too, but every due date counts.
    fields = {**GAS_BILL, "category": "water", "currency": "EUR", "amount": 7.0}
    fields |= {"due_date": "2026-05-25", "paid": False}
    assert (await ws(socket, "save", fields=fields))["success"]
    await hass.async_block_till_done()
    state = hass.states.get("sensor.bills_unpaid_bills")
    assert float(state.state) == 7
    assert state.attributes["unit_of_measurement"] == "EUR"
    assert hass.states.get("sensor.bills_next_payment_due").state == "2026-05-20"


async def test_unreadable_text_leaves_a_draft(entry, hass, hass_client) -> None:
    """A bill that trips the parser can still be filled in by hand."""
    client = await hass_client()
    target = "custom_components.utility_bills.parser.parse_bill"
    with patch(target, side_effect=ValueError("odd")):
        response = await upload(client, make_pdf(GAS))
    assert response.status == 200
    bill = await response.json()
    assert (bill["status"], bill["source"]) == ("draft", None)
    assert entry.runtime_data.path(bill).exists()


async def test_failed_write_leaves_nothing(entry, hass, hass_client) -> None:
    """A full disk leaves no part of a file, and the upload can be repeated."""
    client = await hass_client()
    target = "custom_components.utility_bills.documents.inspect"
    with patch(target, side_effect=OSError("disk full")):
        assert (await upload(client, make_pdf(GAS))).status == 500
    assert not list(entry.runtime_data.folder.iterdir())
    assert (await upload(client, make_pdf(GAS))).status == 200


async def test_deleted_while_saving(entry, hass, hass_client) -> None:
    """Deleting wins over a copy that is still being made."""
    manager = entry.runtime_data
    bill = await (await upload(await hass_client(), make_pdf(PERSONAL))).json()
    saving = hass.async_create_task(
        manager.async_save(bill["id"], {}, "redacted", [[[0, 0, 1, 0.5]]])
    )
    await asyncio.sleep(0)
    await manager.async_delete(bill["id"])
    with pytest.raises(HomeAssistantError):
        await saving
    assert not manager.bills
    assert not list(manager.folder.iterdir())


async def test_ai_photo_gets_areas_to_hide(
    entry, hass, hass_client, hass_ws_client
) -> None:
    """OCR after the AI finds personal details, and leaves the fields alone."""
    client, socket = await hass_client(), await hass_ws_client()
    object.__setattr__(entry, "options", {"ai_task_entity": "ai_task.test"})
    buffer = io.BytesIO()
    Image.new("RGB", (800, 1000), "white").save(buffer, "JPEG")
    result = SimpleNamespace(data={"category": "gas", "amount": 12.5})
    target = "homeassistant.components.ai_task.async_generate_data"
    with patch(target, return_value=result):
        bill = await (await upload(client, buffer.getvalue(), "photo.jpg")).json()
    assert bill["source"] == "ai"
    assert "personal" not in bill

    word = ["jan@example.com", 0, 0, 150, 10, 0.1, 0.1, 0.4, 0.12]
    answer = await ws(
        socket, "ocr", bill_id=bill["id"], pages=[[word]], keep_fields=True
    )
    bill = answer["result"]
    assert (bill["source"], bill["amount"]) == ("ai", 12.5)
    assert len(bill["personal"][0]) == 1


async def test_find_similar(entry, hass_client, hass_ws_client) -> None:
    """A bill typed in by hand is noticed when its file is uploaded."""
    client, socket = await hass_client(), await hass_ws_client()
    draft = await (await upload(client, make_pdf(ELECTRICITY))).json()
    keys = ("category", "provider", "amount", "currency", "issue_date", "due_date")
    fields = {key: draft[key] for key in keys}
    ask = {"bill_id": draft["id"], "fields": fields}
    assert (await ws(socket, "find_similar", **ask))["result"] == []
    assert (await ws(socket, "find_similar", fields={}))["result"] == []

    typed = (await ws(socket, "save", fields=fields))["result"]
    assert (await ws(socket, "find_similar", **ask))["result"] == [typed["id"]]
    # It is only a warning, so the bill can still be saved.
    answer = await ws(socket, "save", bill_id=draft["id"], fields=fields)
    assert answer["success"], answer


async def test_why_not(entry, hass, hass_client, hass_ws_client) -> None:
    """Without bills to show, the page is told what is really going on."""
    client, socket = await hass_client(), await hass_ws_client()

    async def why() -> tuple[str, str]:
        error = (await ws(socket, "subscribe"))["error"]
        response = await upload(client, make_pdf(ELECTRICITY))
        assert response.status == 503
        assert (await response.json())["message"] == error["message"]
        return error["code"], error["message"]

    entry.mock_state(hass, ConfigEntryState.SETUP_IN_PROGRESS)
    assert await why() == ("starting", "Home Bills is still starting")
    hass.set_state(CoreState.starting)
    assert await why() == ("ha_starting", "Home Assistant is still starting")
    entry.mock_state(hass, ConfigEntryState.SETUP_ERROR)
    assert (await why())[0] == "failed"
    hass.set_state(CoreState.running)

    entry.mock_state(hass, ConfigEntryState.LOADED)
    assert (await ws(socket, "subscribe"))["success"]
    await socket.receive_json()
    disable = ConfigEntryDisabler.USER
    await hass.config_entries.async_set_disabled_by(entry.entry_id, disable)
    assert (await why())[0] == "disabled"
    await hass.config_entries.async_remove(entry.entry_id)
    assert (await why())[0] == "not_set_up"


async def test_colors(entry, hass, hass_ws_client) -> None:
    """The chosen colours stay, and only the predefined ones are taken."""
    socket = await hass_ws_client()
    assert (await ws(socket, "subscribe"))["success"]
    event = (await socket.receive_json())["event"]
    assert set(event["colors"]) == set(event["categories"])
    # No two categories look the same, and every colour can be chosen.
    assert len(set(event["colors"].values())) == len(event["categories"])
    assert set(event["colors"].values()) <= set(event["palette"])

    await socket.send_json_auto_id(
        {"type": f"{DOMAIN}/set_colors", "colors": {"gas": "teal"}}
    )
    answers = [await socket.receive_json() for _ in range(2)]
    changed = next(a["event"] for a in answers if a["type"] == "event")
    assert changed["colors"] == {**event["colors"], "gas": "teal"}
    await hass.config_entries.async_reload(entry.entry_id)
    assert entry.runtime_data.colors == {"gas": "teal"}

    socket = await hass_ws_client()
    for wrong in ({"gas": "#ff0000"}, {"car": "red"}):
        assert not (await ws(socket, "set_colors", colors=wrong))["success"]


async def test_unpaid_sensor_before_the_month(
    entry, hass, hass_ws_client, freezer
) -> None:
    """A rent for next month counts as unpaid once it is due within a week."""
    socket = await hass_ws_client()
    freezer.move_to("2026-04-29T12:00:00+00:00")
    period = {"period_start": "2026-05-01", "period_end": "2026-05-31"}
    for amount, due in ((100.0, "2026-05-02"), (7.0, "2026-05-20")):
        fields = {**GAS_BILL, **period, "issue_date": None, "due_date": due}
        fields |= {"amount": amount, "paid": False}
        assert (await ws(socket, "save", fields=fields))["success"]
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.bills_unpaid_bills").state) == 100


async def test_media_source(entry, hass, hass_client) -> None:
    """The AI gets a bill by its id only, and nobody can browse the bills."""
    assert await async_setup_component(hass, "media_source", {})
    bill = await (await upload(await hass_client(), make_pdf(GAS))).json()
    url = f"media-source://{DOMAIN}"
    media = await media_source.async_resolve_media(hass, f"{url}/{bill['id']}", None)
    assert media.mime_type == "application/pdf"
    assert media.path == entry.runtime_data.path(bill)
    with pytest.raises(Unresolvable):
        await media_source.async_resolve_media(hass, f"{url}/other", None)
    with pytest.raises(BrowseError):
        await media_source.async_browse_media(hass, url)


async def test_ai_task_gets_the_file(entry, hass, hass_client) -> None:
    """Nothing of Home Assistant is replaced here, only the AI service itself."""
    for component in ("homeassistant", "media_source", "ai_task"):
        assert await async_setup_component(hass, component, {})
    data = make_pdf(ELECTRICITY)
    seen = []

    class Reader(AITaskEntity):
        _attr_supported_features = (
            AITaskEntityFeature.GENERATE_DATA | AITaskEntityFeature.SUPPORT_ATTACHMENTS
        )
        entity_id = "ai_task.reader"

        async def _async_generate_data(self, task, chat_log) -> GenDataTaskResult:
            seen.extend(item.path.read_bytes() for item in task.attachments)
            return GenDataTaskResult(
                conversation_id=chat_log.conversation_id,
                data={"category": "gas", "amount": 12.5},
            )

    await hass.data[DATA_COMPONENT].async_add_entities([Reader()])
    object.__setattr__(entry, "options", {"ai_task_entity": "ai_task.reader"})
    bill = await (await upload(await hass_client(), data)).json()
    assert "ai_error" not in bill
    assert (bill["source"], bill["amount"]) == ("ai", 12.5)
    assert seen == [data]


async def test_adding_the_integration(
    recorder_mock, hass, enable_custom_integrations
) -> None:
    """It is added after one confirmation, and only once."""
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    assert (flow["type"], flow["step_id"]) == ("form", "user")
    with patch("custom_components.utility_bills.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
        await hass.async_block_till_done()
    assert result["type"] == "create_entry"
    again = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert (again["type"], again["reason"]) == ("abort", "single_instance_allowed")

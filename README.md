<img src="custom_components/utility_bills/brand/icon.png" width="96" alt="">

# Home Bills for Home Assistant

Upload your household bills to Home Assistant, let it read them, and see what your home
costs: electricity, gas, water, internet, heating, waste, rent, phone and anything else.
Bills are read on your own devices, and no cloud service is needed.

![Overview with total cost, monthly average, unpaid bills and cost by month](docs/images/overview.png)

<sub>All screenshots show made-up bills.</sub>

**[Features](#features) · [Install](#install) · [How to use it](#how-to-use-it) ·
[Sensors](#sensors-and-automations) · [Settings](#settings) · [Privacy](#privacy) ·
[Limits](#limits)**

## Features

- **Reads bills for you.** Upload a PDF, a scan or a photo. Amount, dates, usage, provider
  and invoice number are filled in, and you check them before anything counts.
- **Hides personal details.** Names, addresses, account and meter numbers are blacked out in
  the stored copy by default.
- **Shows cost and usage.** As bars, lines or a pie: by month and category, this year against
  the last, and the price per kWh or m³. A bill for two months is spread evenly over the days it covers.
- **Shows any single month.** Each category next to the month before and the same month a year
  earlier, with the bills behind the numbers.
- **Keeps track of payments.** Every bill has a status with its own color and icon, so what is
  due soon or overdue stands out. Those bills are also at the top of the overview.
- **Finds any bill.** Sort the list, and filter it by date, category, provider and payment.
- **Warns about doubles.** You are told when a new bill looks like one you already have.
- **Repeats fixed bills.** Enter a rent or subscription once, and copy it to other months.
- **Lets you choose what counts.** Pick the amounts and usage values to include. A bill can
  count in cost, usage, both or neither.
- **Works with the rest of Home Assistant.** Sensors for dashboards and automations, and
  long-term statistics for graphs.

The page is in English and Polish, and follows your Home Assistant theme, dark mode included.

| Overview on a phone | Bills to pay on a phone |
| :---: | :---: |
| <img src="docs/images/phone-overview.png" width="280" alt="Overview on a phone in dark mode"> | <img src="docs/images/phone-bills.png" width="280" alt="Bills to pay on a phone in dark mode"> |

## Install

You need Home Assistant 2026.10 or newer and an administrator account.

1. Go to **Settings > Marketplace**, select **Add from link**, and enter
   `https://github.com/mwalasz/home-bills`. This needs Home Assistant 2026.11 or newer.
2. Install **Home Bills**, and restart Home Assistant.
3. Go to **Settings > Devices & services > Add integration**, and select **Home Bills**.

**Bills** then appears in the sidebar. The [installation guide](docs/installation.md) has
every step, and covers installing by hand on Home Assistant OS and Docker, automatic updates,
removing and common problems.

## How to use it

### 1. Upload a bill

Open **Bills** and select **Upload bills**. You can pick several files at once: PDF, JPEG,
PNG or WebP, up to 25 MB each. Keep the page open while photos are being read. To enter a
bill by hand, select **Add without a file**.

<img src="docs/images/repeat.png" width="500" alt="Entering a bill by hand and repeating it for a range of months">

A bill without a file can be repeated. Under **Repeat for other months**, choose the first
and the last month, or only one of them for a single month. The dates move along, months that
already have the bill are skipped, and a bill for two months goes into every other month.
Later months are listed as **Upcoming**, and count once they begin. A bill that is due within a
week is listed as **Due soon** and as unpaid even before that.

### 2. Check it

![A bill next to the fields read from it, with personal details blacked out](docs/images/check.png)

- Compare the fields with the bill, and correct what is wrong or missing.
- If several amounts or usage values were found, tick the ones that count. Ticked values are
  added up.
- Check the black areas. Drag across the preview to hide more, or select an area to uncover
  it. They are see-through here so that you can check them, and solid in the saved copy.
- Select **Confirm and save**. Until then, the bill is a draft and counts nowhere.

If the bill looks like one you already have, you see a warning with that bill, and can still
save it. That is the case when the category and provider match, and either the invoice number
or both the amount and the period are the same. Bills entered by hand are checked too.

The category, the provider name and your choice of what counts are remembered for the next
bill from the same seller, which is recognized by its tax number (NIP).

### 3. See what is due

![List of bills with filters, sorting and due dates](docs/images/bills.png)

The **Bills** tab lists everything. Select a column heading to sort by it, a row to open the
bill, or its status to mark it as paid or not paid. **Unpaid** on the overview opens only the bills to
pay, with the earliest due date first.

Bills that are due soon or overdue are also listed at the top of the overview, whatever period
it shows. Select the status there to mark one as paid.

| Status | Meaning |
| --- | --- |
| **To pay** | Not paid, and due in more than a week or without a due date |
| **Due soon** | Not paid, and due within a week, also for a month that has not begun |
| **Overdue** | Not paid, and the due date has passed |
| **Upcoming** | For a month that has not begun, and due in more than a week |
| **Paid** | You marked it as paid |
| **To check** | Read from a file, and waiting for you to confirm it |

### 4. Follow cost and usage

![Cost, usage and yearly comparison for electricity](docs/images/usage.png)

![Cost by month as lines and cost by category as a pie](docs/images/charts.png)

On the overview, choose a period from the last month to all bills. Switch the charts between
bars and lines, or to a pie for the categories. Each chart has its own choice, and your
browser remembers it.
Choose a category to also see its usage and price per unit.

![One month with each category next to earlier months](docs/images/month.png)

To look at one month, set the period to **Choose a month** and pick it, or step through the
months with the arrows. The bills of that month are listed below, and selecting one opens it.
A bill that covers several months shows the part that belongs to this one.

To change the colors of the categories, select **Colors** on the overview. There are twelve to
choose from, picked to be easy to tell apart. They are the same for everyone who uses the page.

<img src="docs/images/colors.png" width="560" alt="Choosing a color for each category">

## Sensors and automations

| Sensor | Overall | Per category |
| --- | :---: | :---: |
| Cost this year | ✓ | ✓ |
| Cost in the last 12 months | ✓ | ✓ |
| Unpaid bills | ✓ | |
| Next payment due | ✓ | |
| Latest bill | | ✓ |

Costs are added up in the currency of Home Assistant, or in the most common currency of your
bills if none uses that one. Bills in a further currency are left out of the sums, but not of
**Next payment due**.

The sensors of a category appear with its first confirmed bill. Cost and usage are also
long-term statistics, such as `utility_bills:electricity_cost_pln` and
`utility_bills:electricity_usage_kwh`, for the **Statistics graph** card. The integration was first
called Utility Bills, and keeps that name internally.

This automation reminds you every morning from three days before a bill is due until it is
marked as paid:

```yaml
alias: Remind me about unpaid bills
triggers:
  - trigger: time
    at: "09:00:00"
conditions:
  - condition: template
    value_template: >
      {{ states('sensor.bills_next_payment_due')
         <= (now().date() + timedelta(days=3)) | string }}
actions:
  - action: persistent_notification.create
    data:
      title: Bill to pay
      message: >
        Due {{ states('sensor.bills_next_payment_due') }}.
        Unpaid in total: {{ states('sensor.bills_unpaid_bills', with_unit=True) }}.
```

If your Home Assistant is not in English, the entity names can differ. You find yours in
**Settings > Devices & services > Home Bills**.

## Settings

Go to **Settings > Devices & services > Home Bills**, and select the gear icon.

<img src="docs/images/options.png" width="700" alt="Settings of the integration">

- **Only administrators can see bills** is on by default. The sensors are visible to everyone
  either way.
- **What to keep of an uploaded file** is the choice preselected when you check a bill: a copy
  with personal details hidden (the default), the original, or no file.
- **AI Task entity that reads bills** is empty by default. If you pick one, every uploaded file
  is sent to that AI service as it is, before you can hide anything in it. If it fails, the bill
  is read locally instead.

## Privacy

**Reading.** PDFs with text are read by Home Assistant. Photos and scans are read by Tesseract
OCR in your browser. Files leave your devices only if you choose an AI Task entity.

**Hiding.** Names, addresses, bank account, customer, contract and meter numbers, PESEL and
e-mail addresses are marked for you. The marks are a proposal and can miss something.
**Barcodes and QR codes are never found**, so cover them yourself. If nothing is marked, you are
asked before the original is kept.

**The saved copy** is made of page images with the black areas drawn into them. It has no text
layer, no original file name and no metadata, such as where a photo was taken. It holds the
first ten pages. The original is deleted when you save, but can still be in backups made
before that.

**Storage.** Files are in `utility_bills/` and fields in `.storage/utility_bills`, both in the
configuration folder and in Home Assistant backups. They are not encrypted there, so turn on
encryption for the backups. Removing the integration leaves them in place.

## Limits

- Fields are found on Polish and English bills. For other languages, type them in.
- Reading was tested with made-up bills only, so a real layout can need corrections.
- Regular bills are not predicted: only bills you add are listed as due.

## Development

```bash
pip install -r tests/requirements.txt
ruff check . && ruff format --check .
pytest
node --test tests/frontend/*.mjs
```

To release a version, raise it in `manifest.json` and `const.py`, and describe it in
[`CHANGELOG.md`](CHANGELOG.md). When that reaches `main`, the tag and the release are created
automatically.

The sample bills in the tests use the DejaVu fonts from `/usr/share/fonts/truetype/dejavu`.
`frontend/ocr` contains [tesseract.js](https://github.com/naptha/tesseract.js) and its Polish
and English language data, under the Apache 2.0 license.

## License

[MIT](LICENSE)

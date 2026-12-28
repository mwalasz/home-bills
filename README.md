# Utility Bills for Home Assistant

Adds a **Bills** page to the Home Assistant sidebar. Upload household bills (PDF or
photo), check what was read from them, and follow cost and usage over time.

- **Reading.** PDFs that contain text are read by Home Assistant. Photos and scans go
  through OCR (Tesseract) in the browser you upload from. No cloud service is involved.
- **Checking.** A bill counts only after you confirm its fields. Corrections to the
  category and provider are remembered for the seller's next bill (by its NIP).
- **Choosing what counts.** The amounts and usage values found on a bill are listed. Tick
  the ones that count, and they are added up. Each bill can count in cost, usage, both or
  neither, and the next bill from the same seller starts with the same choice.
- **Personal details.** For each bill you keep the original, a copy with details blacked
  out, or no file at all. See [Personal details](#personal-details).
- **Finding bills.** Sort the list, filter it by date, category, provider and payment, and see
  when each bill is due. The unpaid figure on the overview opens the bills to pay.
- **Statistics.** Cost by month and category, this year against the last, usage, price
  per unit, unpaid and overdue bills. A bill is spread evenly over the days it covers.
- **In the rest of Home Assistant.** Sensors for dashboards and automations, and long-term
  statistics named `utility_bills:...` for the Statistics graph card.

The reader knows Polish and English bills. Other languages need the fields typed in.

## Install

Follow the [installation guide](docs/installation.md). In short, for Home Assistant 2026.10
or newer: copy `custom_components/utility_bills` into the `custom_components` folder next
to your `configuration.yaml`, restart, and add **Utility Bills** in **Settings > Devices &
services**. The guide also covers updating, removing and common problems.

## Options

In **Settings > Devices & services > Utility Bills > Configure**:

- **Only administrators can see bills** (on by default). Sensors are visible to everyone.
- **What to keep of an uploaded file** (a copy with personal details
  hidden by default). This is the choice
  preselected when you check a bill.
- **AI Task entity that reads bills** (empty by default). If you pick one, every uploaded
  file is sent to that AI service as it is, before you can hide anything in it. If it fails, the bill is read locally instead.

## Personal details

When you choose to keep a copy with details hidden, names, addresses, bank account,
customer, contract and meter numbers, PESEL and e-mail addresses are marked for you. Check
the marks: they are a proposal and can miss something. Barcodes and QR codes are never
found, so drag across them yourself.

The copy is made of page images with black areas drawn into them. It has no text layer and
no metadata of the original, such as where a photo was taken, and its name is replaced. The
original is deleted. Pages after the tenth are not in the copy.

If nothing is marked, you are asked before the original is kept.

Until you confirm a bill, its original and the values found on it are stored. A deleted
original can still be in backups made while it existed.

## Where the data is

Files are in `utility_bills/` and fields in `.storage/utility_bills`, both in the
configuration folder, so they are part of Home Assistant backups. They are not encrypted
there, so turn on encryption for the backups. Removing the
integration leaves them in place.

## Tests

`pip install pytest-homeassistant-custom-component pypdfium2 reportlab && pytest`
(the sample bills use the DejaVu fonts from `/usr/share/fonts/truetype/dejavu`).

# Changelog

## 0.4.0

- Choose between bars and lines for cost by month, the comparison with last year and usage, and between bars and a pie for cost by category. Your browser remembers the choice.
- Repeat a bill without a file for one month or a range of months, such as a fixed rent. Months that already have the bill are skipped.
- Bills for months that have not begun are shown as **Upcoming**. They do not count in the overview, the unpaid total or the latest bill until their month begins.

## 0.3.1

The integration is now called **Home Bills**. Your bills, settings and sensors stay as they are, because the internal name `utility_bills` does not change. It still appears in the folder name and in the names of the long-term statistics.

## 0.3.0

The first release. It needs Home Assistant 2026.10 or newer.

- Upload PDFs, scans and photos of bills. They are read on your own devices, and you check the fields before a bill counts.
- See cost and usage by month and category, this year against the last, and the price per unit.
- Choose which amounts and usage values count.
- Keep a copy with personal details blacked out (the default), the original, or no file. Barcodes and QR codes have to be covered by hand.
- Sort and filter bills by date, category, provider and payment. The unpaid figure opens the bills to pay.
- Use sensors and long-term statistics in dashboards and automations.

Reading was tested with made-up Polish and English bills only.

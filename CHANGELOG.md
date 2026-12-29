# Changelog

## 0.6.0

- Choose the color of each category from twelve predefined ones: select **Colors** on the overview.
- The usual colors are easier to tell apart, in light and dark mode. Gas and phone, for example, looked almost the same. The colors of **Due soon** and **Upcoming** also stand out more.
- While Home Assistant starts, the page says so and shows your bills as soon as they are ready. Before, it said that Bills is not set up, and stayed like that until you reloaded it.
- A page that was open during a restart keeps following changes afterwards.

Fixed problems that were already in 0.5.0:

- Reading bills with an AI Task entity works. Before, the AI never got the file, so every bill was read locally instead.
- A bill for next month that is due within a week, such as a rent due on the 2nd, is now shown as **Due soon** and counts as unpaid. Before, it stayed **Upcoming** until its month began, and was missing from the unpaid total even when it was overdue.
- You are told when a bill could not be marked as paid.

## 0.5.0

- Look at any single month: choose **Choose a month** as the period of the overview. It shows each category next to the month before and the same month a year earlier, and lists the bills of that month.
- Get a warning when a new bill looks like one you already have, such as a PDF of a bill you typed in before. You can still save it.
- Every bill status has its own color and icon: to pay, overdue, upcoming, paid, and to check. **Due soon** is new, for bills due within a week.
- Bills that are due soon or overdue are listed at the top of the overview, where you can mark them as paid.
- The usage charts no longer switch between bars and lines together. Each chart keeps its own choice. Usage charts start as bars after this update.

## 0.4.0

- Choose between bars and lines for cost by month, the comparison with last year and usage, and between bars and a pie for cost by category. Your browser remembers the choice.
- Repeat a bill without a file for one month or a range of months, such as a fixed rent. Months that already have the bill are skipped.
- Bills for months that have not begun are shown as **Upcoming**. They do not count in the overview, the unpaid total or the latest bill until their month begins.

Fixed problems that were already in 0.3.1:

- A mistyped year, such as 0026, no longer stops every later bill from being saved until a restart. You are asked to check the year instead.
- Bills can be saved in time zones that are not a whole number of hours from UTC, such as India.
- The sensors use the currency of your bills if none of them is in the currency of Home Assistant. **Next payment due** looks at bills in every currency.
- Open pages follow a change of the settings without being reloaded.
- Long-term statistics come back after the Home Assistant database was reset.
- A bill that cannot be read stays in the list for you to fill in, and a bill deleted while it is being saved stays deleted.
- With an AI Task entity, photos and scans also get suggested areas to hide.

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

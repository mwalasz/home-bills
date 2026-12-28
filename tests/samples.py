"""Made-up bills in the style of common Polish and English ones."""

from __future__ import annotations

import io
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

FONTS = Path("/usr/share/fonts/truetype/dejavu")

# Each item: x, y from the top, text, size (points on A4).
ELECTRICITY = [
    (40, 50, "Prąd Domowy Sprzedaż Sp. z o.o.", 13),
    (40, 68, "ul. Przykładowa 1, 00-001 Warszawa", 9),
    (40, 82, "NIP: 123-456-32-18", 9),
    (330, 50, "Faktura VAT nr E/0012345/06/2026", 11),
    (330, 68, "Data wystawienia: 08.06.2026", 9),
    (40, 130, "Nabywca: Jan Przykład", 9),
    (40, 144, "Numer klienta 90012345", 9),
    (40, 190, "Rozliczenie za energię elektryczną, taryfa G11", 11),
    (40, 210, "Okres rozliczeniowy: 01.04.2026 - 31.05.2026", 10),
    (40, 250, "Opis", 9),
    (180, 250, "Wskazanie poprz.", 9),
    (280, 250, "Wskazanie bież.", 9),
    (380, 250, "Zużycie [kWh]", 9),
    (480, 250, "Brutto zł", 9),
    (40, 268, "Energia czynna", 9),
    (180, 268, "12 340", 9),
    (280, 268, "12 752", 9),
    (380, 268, "412", 9),
    (480, 268, "254,36", 9),
    (40, 286, "Opłata sieciowa stała", 9),
    (480, 286, "168,81", 9),
    (40, 330, "Średnie dobowe zużycie: 6,75 kWh", 9),
    (40, 370, "Termin płatności", 10),
    (220, 370, "Do zapłaty", 10),
    (40, 388, "22.06.2026", 12),
    (220, 388, "423,17 zł", 12),
    (40, 430, "Nr rachunku bankowego: 12 3456 7890 1234 5678 9012 3456", 9),
]
GAS = [
    (40, 50, "myORLEN S.A.", 13),
    (40, 68, "NIP 525-000-00-00", 9),
    (300, 50, "FAKTURA nr P/20123456/0003/26", 11),
    (300, 68, "Data wystawienia  15 marca 2026", 9),
    (40, 130, "Sprzedaż i dystrybucja paliwa gazowego", 11),
    (40, 150, "Okres rozliczeniowy od 10.01.2026 do 09.03.2026", 10),
    (40, 180, "Zużycie gazu: 186 m³", 10),
    (40, 196, "Współczynnik konwersji 11,312", 10),
    (40, 212, "Zużycie w kWh: 2 104 kWh", 10),
    (40, 250, "Wartość netto", 10),
    (300, 250, "612,20 zł", 10),
    (40, 266, "VAT 23%", 10),
    (300, 266, "140,81 zł", 10),
    (40, 300, "Razem do zapłaty", 12),
    (300, 300, "753,01 zł", 12),
    (40, 320, "Termin płatności", 10),
    (300, 320, "29.03.2026", 10),
]
WATER = [
    (40, 50, "Miejskie Wodociągi i Kanalizacja Sp. z o.o.", 12),
    (40, 80, "Faktura nr 4432/W/2026 z dnia 2026-05-04", 11),
    (40, 100, "Okres: 2026-01-31 do 2026-04-30", 10),
    (40, 140, "Usługa", 9),
    (200, 140, "Ilość", 9),
    (260, 140, "J.m.", 9),
    (320, 140, "Cena", 9),
    (400, 140, "Wartość brutto", 9),
    (40, 158, "Dostawa wody", 9),
    (200, 158, "21,00 m3", 9),
    (320, 158, "5,24", 9),
    (400, 158, "118,84", 9),
    (40, 176, "Odprowadzanie ścieków", 9),
    (200, 176, "21,00 m3", 9),
    (320, 176, "8,11", 9),
    (400, 176, "183,93", 9),
    (40, 200, "RAZEM", 9),
    (400, 200, "302,77", 9),
    (40, 230, "Do zapłaty: 302,77 PLN", 12),
    (40, 250, "Zapłać do: 2026-05-18", 10),
]
INTERNET = [
    (40, 50, "Szybki Net S.A.", 13),
    (40, 80, "Faktura VAT FV/2026/05/77812", 11),
    (40, 100, "Nr faktury: FV/2026/05/77812", 9),
    (40, 116, "Data wystawienia: 2.05.2026", 9),
    (40, 132, "Okres abonamentowy: 01-31.05.2026", 9),
    (40, 170, "Internet światłowód 600 Mb/s", 10),
    (400, 170, "79,99", 10),
    (40, 210, "Kwota do zapłaty", 11),
    (400, 210, "79,99 zł", 11),
    (40, 230, "Termin płatności: 16.05.2026", 10),
]
ENGLISH = [
    (40, 50, "Example Power Ltd", 13),
    (330, 50, "Invoice number: 88-120394", 10),
    (330, 66, "Bill date: 3 June 2026", 10),
    (40, 110, "Your electricity bill", 12),
    (40, 130, "Billing period: 1 May 2026 to 31 May 2026", 10),
    (40, 170, "Total electricity used", 10),
    (300, 170, "1,204.5 kWh", 10),
    (40, 190, "Last year you used 1,310 kWh", 10),
    (40, 230, "Total amount due", 12),
    (300, 230, "£1,312.44", 12),
    (40, 250, "Payment due date", 10),
    (300, 250, "17 June 2026", 10),
]

# Everything about the customer in here is invented.
PERSONAL = [
    (40, 50, "Prąd Domowy Sprzedaż Sp. z o.o.", 13),
    (40, 68, "ul. Handlowa 1, 00-001 Warszawa", 9),
    (40, 82, "NIP: 123-456-32-18", 9),
    (330, 50, "Faktura VAT nr E/0012345/06/2026", 11),
    (330, 68, "Data wystawienia: 08.06.2026", 9),
    (40, 120, "Nabywca:", 9),
    (40, 134, "Janina Zmyślona", 10),
    (40, 148, "ul. Wymyślna 12 m. 3", 10),
    (40, 162, "30-002 Kraków", 10),
    (330, 134, "Janina Zmyślona", 10),
    (330, 148, "ul. Wymyślna 12/3", 10),
    (330, 162, "30-002 Kraków", 10),
    (40, 200, "Numer klienta: 90012345", 9),
    (240, 200, "Nr licznika", 9),
    (240, 214, "56001234", 9),
    (40, 228, "Adres punktu poboru: ul. Wymyślna 12 m. 3", 9),
    (40, 242, "Kod PPE: 590310600000123456", 9),
    (40, 270, "Zużycie energii elektrycznej: 412 kWh", 10),
    (40, 300, "Razem do zapłaty", 12),
    (240, 300, "423,17 zł", 12),
    (40, 320, "Termin płatności: 22.06.2026", 10),
    (40, 350, "Rachunek do wpłat: 12 3456 7890 1234 5678 9012 3456", 9),
    (40, 370, "Pani Janina Zmyślona korzysta z faktury elektronicznej.", 9),
]
PERSONAL_WORDS = {
    "Janina", "Zmyślona", "Wymyślna", "12/3", "30-002", "Kraków", "90012345",
    "56001234", "590310600000123456", "3456", "7890", "9012",
}  # fmt: skip
PUBLIC_WORDS = {
    "Prąd", "Handlowa", "00-001", "Warszawa", "123-456-32-18", "E/0012345/06/2026",
    "08.06.2026", "412", "423,17", "22.06.2026", "Razem", "faktury", "Termin",
}  # fmt: skip

EXPECTED = {
    "electricity": (
        ELECTRICITY,
        {
            "category": "electricity",
            "provider": "Prąd Domowy Sprzedaż Sp. z o.o.",
            "tax_id": "1234563218",
            "invoice_number": "E/0012345/06/2026",
            "issue_date": "2026-06-08",
            "due_date": "2026-06-22",
            "period_start": "2026-04-01",
            "period_end": "2026-05-31",
            "amount": 423.17,
            "currency": "PLN",
            "usage": 412.0,
            "unit": "kWh",
        },
    ),
    "gas": (
        GAS,
        {
            "category": "gas",
            "provider": "myORLEN",
            "invoice_number": "P/20123456/0003/26",
            "issue_date": "2026-03-15",
            "due_date": "2026-03-29",
            "period_start": "2026-01-10",
            "period_end": "2026-03-09",
            "amount": 753.01,
            "currency": "PLN",
            "usage": 186.0,
            "unit": "m³",
        },
    ),
    "water": (
        WATER,
        {
            "category": "water",
            "provider": "Miejskie Wodociągi i Kanalizacja Sp. z o.o.",
            "invoice_number": "4432/W/2026",
            "issue_date": "2026-05-04",
            "due_date": "2026-05-18",
            "period_start": "2026-01-31",
            "period_end": "2026-04-30",
            "amount": 302.77,
            "currency": "PLN",
            "usage": 21.0,
            "unit": "m³",
        },
    ),
    "internet": (
        INTERNET,
        {
            "category": "internet",
            "provider": "Szybki Net S.A.",
            "invoice_number": "FV/2026/05/77812",
            "issue_date": "2026-05-02",
            "due_date": "2026-05-16",
            "period_start": "2026-05-01",
            "period_end": "2026-05-31",
            "amount": 79.99,
            "currency": "PLN",
            "usage": None,
            "unit": None,
        },
    ),
    "english": (
        ENGLISH,
        {
            "category": "electricity",
            "provider": "Example Power Ltd",
            "invoice_number": "88-120394",
            "issue_date": "2026-06-03",
            "due_date": "2026-06-17",
            "period_start": "2026-05-01",
            "period_end": "2026-05-31",
            "amount": 1312.44,
            "currency": "GBP",
            "usage": 1204.5,
            "unit": "kWh",
        },
    ),
}


def make_pdf(items: list[tuple[int, int, str, int]]) -> bytes:
    """Draw a bill as a PDF with real text in it."""
    if "Sample" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("Sample", str(FONTS / "DejaVuSans.ttf")))
    buffer = io.BytesIO()
    page = canvas.Canvas(buffer, pagesize=A4, invariant=True)
    for x, y, text, size in items:
        page.setFont("Sample", size)
        page.drawString(x, A4[1] - y, text)
    page.save()
    return buffer.getvalue()

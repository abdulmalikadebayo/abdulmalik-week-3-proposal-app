import logging
import unicodedata
from datetime import date
from functools import cache
from pathlib import Path

from fontTools.ttLib import TTFont
from fpdf import FPDF

# fpdf2 logs a warning for every character the font lacks, such as an emoji.
logging.getLogger("fpdf").setLevel(logging.ERROR)
logging.getLogger("fontTools").setLevel(logging.ERROR)

FONTS = Path(__file__).resolve().parent.parent / "fonts"
INK, MUTED, ACCENT = (28, 35, 43), (95, 106, 117), (15, 92, 82)
MARGIN = 22


@cache
def _known_characters() -> frozenset[int]:
    with TTFont(FONTS / "NotoSans-Regular.ttf") as font:
        return frozenset(font.getBestCmap())


def unsupported_characters(text: str) -> list[str]:
    """Characters the PDF would silently leave out, such as an emoji."""
    return [
        character
        for character in dict.fromkeys(text)
        # Line breaks and invisible joiners never show, so they cannot go missing.
        if unicodedata.category(character) not in ("Cc", "Cf")
        and ord(character) not in _known_characters()
    ]


def long_date(iso: str) -> str:
    value = date.fromisoformat(iso)
    return f"{value.day} {value:%B %Y}"


class ProposalPdf(FPDF):
    def __init__(self, company: str):
        super().__init__(format="A4")
        self.company = company
        self.add_font("Noto", "", FONTS / "NotoSans-Regular.ttf")
        self.add_font("Noto", "B", FONTS / "NotoSans-Bold.ttf")
        self.set_margins(MARGIN, MARGIN, MARGIN)
        self.set_auto_page_break(True, margin=24)
        self.set_title(f"Proposal for {company}")
        self.set_author("Koya Talent")

    def footer(self):
        self.set_y(-16)
        self.set_font("Noto", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 6, "Koya Talent")
        self.cell(0, 6, f"Page {self.page_no()} of {{nb}}", align="R")

    def write_text(self, text: str, size=10.5, style="", color=INK, height=6.0):
        self.set_font("Noto", style, size)
        self.set_text_color(*color)
        self.multi_cell(0, height, text, align="L", new_x="LMARGIN", new_y="NEXT")

    def write_body(self, body: str):
        for line in body.splitlines():
            line = line.strip()
            if not line:
                self.ln(2.5)
            elif line.startswith("- "):
                self.set_font("Noto", "", 10.5)
                self.set_text_color(*ACCENT)
                self.cell(5, 6, "•")
                self.set_text_color(*INK)
                self.set_left_margin(MARGIN + 5)
                self.write_text(line[2:])
                self.set_left_margin(MARGIN)
                self.set_x(MARGIN)
            else:
                self.write_text(line)


def build_pdf(snapshot: dict) -> bytes:
    pdf = ProposalPdf(snapshot["company_name"])
    pdf.add_page()
    pdf.write_text("KOYA TALENT", size=9, style="B", color=ACCENT)
    pdf.ln(8)
    pdf.write_text(
        f"Proposal for {snapshot['company_name']}", size=22, style="B", height=10
    )
    pdf.ln(2)
    pdf.write_text(
        f"Prepared for {snapshot['client_name']} by {snapshot['salesperson_name']}\n"
        f"{long_date(snapshot['date_of_call'])}",
        color=MUTED,
    )
    for number, section in enumerate(snapshot["sections"], start=1):
        pdf.ln(7)
        # Keep a heading with at least a few lines of its text.
        if pdf.will_page_break(30):
            pdf.add_page()
        pdf.write_text(
            f"{number}. {section['title']}", size=14, style="B", color=ACCENT, height=8
        )
        pdf.ln(1)
        pdf.write_body(section["body"])
        if section.get("note"):
            pdf.ln(2)
            pdf.write_text(section["note"], size=9.5, color=MUTED, height=5.5)
    pdf.ln(8)
    pdf.write_text("Looking forward to working together.")
    pdf.ln(3)
    pdf.write_text(f"Warm regards,\n{snapshot['salesperson_name']}\nKoya Talent")
    return bytes(pdf.output())

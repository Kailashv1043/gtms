"""Buyer-facing quotation PDF (fpdf2).

Built only from buyer-facing fields of a frozen revision. Costs, margins,
supplier names and offer data are never read here, so they can't leak into
the document (tests check the extracted text).
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos
from fpdf.fonts import FontFace

from gtms.modules.buyers.models import Buyer, BuyerContact
from gtms.modules.quotations.models import Quotation, QuotationItem
from gtms.modules.settings.models import CompanySettings
from gtms.web.templating import fmt_number

FONT_DIR = Path(__file__).parent / "fonts"
INK = (30, 42, 74)
SLATE = (90, 98, 117)
LINE = (223, 225, 217)
TURMERIC = (227, 160, 8)
TBC = "[TBC]"


@dataclass
class QuotationDocument:
    quotation: Quotation
    label: str  # "QT-2627-0001 rev 2"
    items: list[QuotationItem]
    buyer: Buyer
    contact: BuyerContact | None
    company: CompanySettings | None
    delivery_point: str | None  # from the enquiry, used when there is no Incoterm
    draft_reason: str | None  # set when the document must carry a draft mark


def _money(value: Decimal) -> str:
    return fmt_number(value, 2)


def _date(value: date | None) -> str:
    return value.strftime("%d %b %Y") if value else TBC


class _Pdf(FPDF):
    footer_text = ""

    def footer(self):
        self.set_y(-14)
        self.set_font("PublicSans", size=8)
        self.set_text_color(*SLATE)
        self.cell(0, 5, self.footer_text, align="L")
        self.set_x(self.l_margin)
        self.cell(0, 5, f"Page {self.page_no()} of {{nb}}", align="R")


def build_pdf(doc: QuotationDocument) -> bytes:
    q, company = doc.quotation, doc.company
    pdf = _Pdf(format="A4", unit="mm")
    pdf.set_title(f"Quotation {doc.label}")
    pdf.set_author(company.display_name if company else "Laxman & Co")
    # A fixed date (when sent) so the same revision always renders the same bytes.
    pdf.set_creation_date(q.sent_at or datetime(2000, 1, 1, tzinfo=UTC))
    pdf.add_font("PublicSans", "", FONT_DIR / "PublicSans-Regular.ttf")
    pdf.add_font("PublicSans", "B", FONT_DIR / "PublicSans-SemiBold.ttf")
    pdf.set_margins(18, 18, 18)
    pdf.set_auto_page_break(True, margin=22)
    pdf.footer_text = f"Quotation {doc.label}"
    pdf.add_page()
    width = pdf.epw

    if doc.draft_reason:
        _watermark(pdf)
        pdf.set_fill_color(253, 243, 214)
        pdf.set_text_color(*INK)
        pdf.set_font("PublicSans", "B", 9)
        pdf.multi_cell(
            width,
            6,
            f"DRAFT: {doc.draft_reason}",
            fill=True,
            padding=(1.5, 3),
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        pdf.set_fill_color(255, 255, 255)
        pdf.ln(4)

    # Seller block (left) and document facts (right).
    top = pdf.get_y()
    pdf.set_text_color(*INK)
    pdf.set_font("PublicSans", "B", 15)
    seller = (company.legal_name if company and company.legal_name else None) or (
        company.display_name if company else "Laxman & Co"
    )
    pdf.multi_cell(width * 0.55, 7, seller, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("PublicSans", size=9)
    pdf.set_text_color(*SLATE)
    for line in _seller_lines(company):
        pdf.multi_cell(width * 0.55, 4.6, line, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    left_bottom = pdf.get_y()

    pdf.set_xy(pdf.l_margin + width * 0.6, top)
    pdf.set_font("PublicSans", "B", 18)
    pdf.set_text_color(*INK)
    pdf.cell(width * 0.4, 8, "Quotation", align="R", new_x=XPos.LEFT, new_y=YPos.NEXT)
    pdf.set_font("PublicSans", size=9)
    for key, value in (
        ("Number", doc.label),
        ("Date", _date(q.issue_date) if q.issue_date else "Not yet issued"),
        ("Valid until", _date(q.valid_until)),
        ("Currency", q.currency),
    ):
        pdf.set_x(pdf.l_margin + width * 0.6)
        pdf.set_text_color(*SLATE)
        pdf.cell(width * 0.16, 5, key)
        pdf.set_text_color(*INK)
        pdf.cell(width * 0.24, 5, value, align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_y(max(left_bottom, pdf.get_y()) + 6)

    # Buyer.
    _rule(pdf)
    pdf.set_font("PublicSans", "B", 9)
    pdf.set_text_color(*SLATE)
    pdf.cell(0, 6, "Prepared for", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(*INK)
    pdf.set_font("PublicSans", "B", 11)
    pdf.multi_cell(width, 5.5, doc.buyer.company_name, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("PublicSans", size=9)
    for line in _buyer_lines(doc):
        pdf.multi_cell(width, 4.6, line, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(5)

    _items_table(pdf, doc)
    _totals(pdf, doc)
    _terms(pdf, doc)
    return bytes(pdf.output())


def _seller_lines(company: CompanySettings | None) -> list[str]:
    if company is None:
        return [f"Address {TBC}"]
    address = ", ".join(
        p
        for p in (
            company.address_line1,
            company.address_line2,
            company.city,
            company.state,
            company.postal_code,
            company.country,
        )
        if p
    )
    lines = [address or f"Address {TBC}"]
    contact = " · ".join(p for p in (company.phone, company.email) if p)
    lines.append(contact or f"Phone and email {TBC}")
    if company.website:
        lines.append(company.website)
    if company.gstin:
        lines.append(f"GSTIN {company.gstin}")
    if company.iec:
        lines.append(f"IEC {company.iec}")
    return lines


def _buyer_lines(doc: QuotationDocument) -> list[str]:
    buyer, contact = doc.buyer, doc.contact
    lines = []
    if buyer.billing_address:
        lines.extend(buyer.billing_address.splitlines())
    lines.append(buyer.country)
    if contact:
        lines.append(
            " · ".join(p for p in (f"Attn. {contact.name}", contact.email, contact.phone) if p)
        )
    if buyer.tax_registration:
        lines.append(f"Tax registration {buyer.tax_registration}")
    return lines


def _rule(pdf: FPDF) -> None:
    pdf.set_draw_color(*LINE)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.l_margin + pdf.epw, pdf.get_y())
    pdf.ln(2)


def _items_table(pdf: FPDF, doc: QuotationDocument) -> None:
    q = doc.quotation
    pdf.set_font("PublicSans", size=9)
    pdf.set_draw_color(*LINE)
    with pdf.table(
        col_widths=(8, 74, 22, 14, 30, 32),
        text_align=("LEFT", "LEFT", "RIGHT", "LEFT", "RIGHT", "RIGHT"),
        line_height=5.5,
        padding=(1.6, 1.4),
        borders_layout="HORIZONTAL_LINES",
        headings_style=_heading_style(),
        first_row_as_headings=True,
        cell_fill_mode="NONE",
    ) as table:
        table.row(
            [
                "#",
                "Description",
                "Quantity",
                "Unit",
                f"Unit price ({q.currency})",
                f"Amount ({q.currency})",
            ]
        )
        for i, item in enumerate(doc.items, start=1):
            table.row(
                [
                    str(i),
                    item.description,
                    fmt_number(item.quantity),
                    item.unit,
                    _money(item.unit_price),
                    _money(item.line_total),
                ]
            )
    pdf.ln(3)


def _heading_style():
    return FontFace(family="PublicSans", emphasis="BOLD", color=SLATE, size_pt=8)


def _totals(pdf: FPDF, doc: QuotationDocument) -> None:
    q = doc.quotation
    rows = [("Subtotal", _money(q.subtotal))]
    if q.charges:
        rows.append(("Charges", _money(q.charges)))
    if q.discount:
        rows.append(("Discount", f"-{_money(q.discount)}"))
    label_w, value_w = 40, 32
    x = pdf.l_margin + pdf.epw - label_w - value_w
    pdf.set_font("PublicSans", size=9)
    for key, value in rows:
        pdf.set_x(x)
        pdf.set_text_color(*SLATE)
        pdf.cell(label_w, 5.5, key)
        pdf.set_text_color(*INK)
        pdf.cell(value_w, 5.5, value, align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_x(x)
    pdf.set_draw_color(*INK)
    pdf.line(x, pdf.get_y() + 0.5, x + label_w + value_w, pdf.get_y() + 0.5)
    pdf.ln(1.5)
    pdf.set_x(x)
    pdf.set_font("PublicSans", "B", 11)
    pdf.cell(label_w, 7, f"Total {q.currency}")
    pdf.cell(value_w, 7, _money(q.total), align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(6)


def _terms(pdf: FPDF, doc: QuotationDocument) -> None:
    q = doc.quotation
    if q.incoterm:
        delivery = f"{q.incoterm} {q.named_place} (Incoterms 2020)"
    elif doc.delivery_point:
        delivery = f"Delivered to {doc.delivery_point}"
    else:
        delivery = TBC
    rows = [
        ("Delivery terms", delivery),
        ("Payment terms", q.payment_terms or TBC),
        ("Lead time", q.lead_time or TBC),
        ("Validity", f"Prices valid until {_date(q.valid_until)}"),
    ]
    _rule(pdf)
    pdf.set_font("PublicSans", "B", 9)
    pdf.set_text_color(*SLATE)
    pdf.cell(0, 6, "Terms", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    for key, value in rows:
        pdf.set_font("PublicSans", size=9)
        pdf.set_text_color(*SLATE)
        pdf.cell(34, 5, key)
        pdf.set_text_color(*INK)
        pdf.multi_cell(pdf.epw - 34, 5, value, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    if q.terms:
        pdf.ln(2)
        pdf.set_text_color(*INK)
        pdf.multi_cell(pdf.epw, 4.8, q.terms, new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def _watermark(pdf: FPDF) -> None:
    pdf.set_font("PublicSans", "B", 80)
    pdf.set_text_color(238, 232, 214)
    x, y = pdf.w / 2, pdf.h / 2
    with pdf.rotation(45, x, y):
        pdf.text(x - 55, y + 12, "DRAFT")
    pdf.set_text_color(*INK)

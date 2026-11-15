from dataclasses import dataclass


@dataclass(frozen=True)
class Section:
    slug: str
    label: str
    week: int  # blueprint §8 roadmap week in which the screen is built
    summary: str
    group: str  # "work", "records", "later" or "settings": the rail's grouping
    built: bool = True

    @property
    def path(self) -> str:
        return "/admin" if self.slug == "dashboard" else f"/admin/{self.slug}"


# Rail order: the daily work first, the records it draws on, then modules that
# arrive in later roadmap weeks (shown dimmed), and settings last.
SECTIONS = [
    Section(
        "dashboard", "Overview", 7, "Balance, follow-ups due and quotes awaiting an answer.", "work"
    ),
    Section("enquiries", "Enquiries", 3, "Quote requests, follow-ups and sourcing.", "work"),
    Section("quotations", "Quotations", 4, "Costing, margin, revisions and the buyer PDF.", "work"),
    Section(
        "sales-orders", "Sales orders", 4, "Accepted quotations and their agreed lines.", "work"
    ),
    Section("buyers", "Buyers", 3, "Buyer companies, contacts and history.", "records"),
    Section("suppliers", "Suppliers", 3, "Suppliers, their product terms and offers.", "records"),
    Section("products", "Products", 3, "Catalogue, specifications and supplier links.", "records"),
    Section(
        "procurement",
        "Procurement",
        5,
        "Supplier purchase orders, confirmations and quality checks.",
        "later",
        built=False,
    ),
    Section(
        "finance", "Finance", 5, "Receivables, payables, expenses, cash and profit.", "later", False
    ),
    Section(
        "shipments",
        "Shipments",
        6,
        "Dispatches and export shipments with shipped quantities.",
        "later",
        False,
    ),
    Section("documents", "Documents", 6, "Private files linked to their records.", "later", False),
    Section(
        "reports",
        "Reports",
        7,
        "Profitability, conversion, countries, categories and aging.",
        "later",
        False,
    ),
    Section("settings", "Settings", 1, "Company profile and reference data.", "settings"),
]

GROUPS = [("work", None), ("records", "Records"), ("later", "Coming later")]

BY_SLUG = {s.slug: s for s in SECTIONS}

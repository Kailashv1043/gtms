from dataclasses import dataclass


@dataclass(frozen=True)
class Section:
    slug: str
    label: str
    week: int  # blueprint §8 roadmap week in which the screen is built
    summary: str

    @property
    def path(self) -> str:
        return "/admin" if self.slug == "dashboard" else f"/admin/{self.slug}"


# Blueprint §7, in sidebar order.
SECTIONS = [
    Section("dashboard", "Overview", 7, "Deadlines, risk flags and the action queue."),
    Section("enquiries", "Enquiries", 3, "RFQ pipeline, follow-ups and imported website requests."),
    Section(
        "buyers", "Buyers", 3, "Buyer companies, contacts and their enquiry and order history."
    ),
    Section("suppliers", "Suppliers", 3, "Supplier profiles, offers and side-by-side comparisons."),
    Section("products", "Products", 3, "Catalogue, specifications, images and supplier links."),
    Section(
        "quotations", "Quotations", 4, "Costing sheet, margin preview, revisions and buyer PDF."
    ),
    Section(
        "sales-orders", "Sales orders", 4, "Accepted terms, line items and fulfillment timeline."
    ),
    Section(
        "procurement",
        "Procurement",
        5,
        "Supplier purchase orders, confirmations and quality checks.",
    ),
    Section(
        "shipments", "Shipments", 6, "Dispatches and export shipments with shipped quantities."
    ),
    Section("finance", "Finance", 5, "Receivables, payables, expenses, cash and profit."),
    Section("documents", "Documents", 6, "Private files linked to the records they belong to."),
    Section("reports", "Reports", 7, "Profitability, conversion, countries, categories and aging."),
    Section("settings", "Settings", 1, "Company profile and reference data."),
]

BY_SLUG = {s.slug: s for s in SECTIONS}

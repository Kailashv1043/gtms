from pathlib import Path
from typing import Annotated

import typer
from sqlalchemy import select

from gtms.auth.service import AuthError, create_owner
from gtms.db import get_session
from gtms.modules.catalogue.importer import import_products
from gtms.modules.enquiries.rfq_import import RfqImportError, import_rfqs, website_client
from gtms.modules.finance.models import ExpenseCategory
from gtms.modules.settings.models import CompanySettings, Incoterm

app = typer.Typer(help="GTMS administration commands.", no_args_is_help=True)

# Incoterms 2020 (ICC). Reference data, not business facts.
INCOTERMS_2020 = [
    ("EXW", "Ex Works"),
    ("FCA", "Free Carrier"),
    ("CPT", "Carriage Paid To"),
    ("CIP", "Carriage and Insurance Paid To"),
    ("DAP", "Delivered at Place"),
    ("DPU", "Delivered at Place Unloaded"),
    ("DDP", "Delivered Duty Paid"),
    ("FAS", "Free Alongside Ship"),
    ("FOB", "Free on Board"),
    ("CFR", "Cost and Freight"),
    ("CIF", "Cost, Insurance and Freight"),
]

# Cost components from blueprint §3.5 and §10.
EXPENSE_CATEGORIES = [
    ("purchase", "Goods purchase"),
    ("packaging", "Packaging"),
    ("inland_transport", "Inland transport"),
    ("inspection", "Inspection and quality checks"),
    ("lab_testing", "Lab testing"),
    ("handling", "Handling and loading"),
    ("freight", "Freight"),
    ("insurance", "Insurance"),
    ("customs_clearance", "Customs clearance"),
    ("documentation", "Documentation and certificates"),
    ("bank_charges", "Bank charges"),
    ("samples", "Samples and courier"),
    ("other", "Other"),
]


@app.command("create-owner")
def create_owner_cmd(
    email: Annotated[str, typer.Option(prompt=True)],
    name: Annotated[str, typer.Option(prompt=True)],
    password: Annotated[str, typer.Option(prompt=True, hide_input=True, confirmation_prompt=True)],
) -> None:
    """Create the owner account. There is no sign-up page; this is the only way in."""
    with get_session() as db:
        try:
            user = create_owner(db, email=email, name=name, password=password)
        except AuthError as exc:
            typer.secho(str(exc), fg=typer.colors.RED, err=True)
            raise typer.Exit(1) from exc
        db.commit()
        typer.secho(f"Owner {user.email} created.", fg=typer.colors.GREEN)


@app.command()
def seed() -> None:
    """Load reference data. Safe to run more than once; never adds business data."""
    with get_session() as db:
        if db.scalar(select(CompanySettings).limit(1)) is None:
            # Only the display name is a known fact. Everything else stays [TBC].
            db.add(CompanySettings(display_name="Laxman & Co", base_currency="INR"))
            typer.echo("Company profile created (display name only).")

        existing = set(db.scalars(select(Incoterm.code)))
        for code, name in INCOTERMS_2020:
            if code not in existing:
                db.add(Incoterm(code=code, name=name, edition="2020"))

        existing = set(db.scalars(select(ExpenseCategory.code)))
        for code, label in EXPENSE_CATEGORIES:
            if code not in existing:
                db.add(ExpenseCategory(code=code, label=label))

        db.commit()
    typer.secho("Reference data is up to date.", fg=typer.colors.GREEN)


@app.command("import-products")
def import_products_cmd(
    folder: Annotated[
        Path,
        typer.Argument(
            help="The website's web/content/products folder.", exists=True, file_okay=False
        ),
    ],
) -> None:
    """Add products from the website's catalogue files. Existing products are left as they are."""
    with get_session() as db:
        result = import_products(db, folder)
        db.commit()
    for slug in result.created:
        typer.echo(f"Created {slug}")
    for slug in result.skipped:
        typer.echo(f"Skipped {slug} (already in GTMS)")
    for error in result.errors:
        typer.secho(f"Could not read {error}", fg=typer.colors.RED, err=True)
    typer.secho(
        f"{len(result.created)} created, {len(result.skipped)} skipped.", fg=typer.colors.GREEN
    )
    if result.errors:
        raise typer.Exit(1)


@app.command("import-rfqs")
def import_rfqs_cmd() -> None:
    """Pull new quote requests from the website and add them as enquiries."""
    try:
        with get_session() as db, website_client() as client:
            result = import_rfqs(db, client)
            db.commit()
    except RfqImportError as exc:
        typer.secho(str(exc), fg=typer.colors.RED, err=True)
        raise typer.Exit(1) from exc
    for number in result.created:
        typer.echo(f"Created {number}")
    for failure in result.failed:
        typer.secho(f"Skipped {failure}", fg=typer.colors.YELLOW, err=True)
    typer.secho(
        f"{len(result.created)} new ({result.new_buyers} new buyers), "
        f"{result.already_imported} already imported.",
        fg=typer.colors.GREEN,
    )

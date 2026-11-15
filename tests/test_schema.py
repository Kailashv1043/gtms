"""Checks the data-integrity rules in blueprint §5 against the real schema."""

from datetime import date

import pytest
from sqlalchemy import CHAR, Float, Numeric, inspect, text
from sqlalchemy.exc import IntegrityError

from alembic import command
from gtms.db import get_engine
from gtms.models import Base, Buyer, CompanySettings
from gtms.numbering import ReferenceKind, financial_year, next_reference
from tests.conftest import alembic_config

MONEY_WORDS = ("amount", "total", "price", "cost", "charges", "discount", "margin")

# Line items whose prices are in their parent document's currency.
LINE_ITEM_PARENTS = {
    "quotation_items": "quotations",
    "sales_order_items": "sales_orders",
    "purchase_order_items": "purchase_orders",
    "supplier_quotation_items": "supplier_quotations",
}


NOT_MONEY = {"margin_percent", "cost_breakdown"}  # a percentage; a JSON snapshot


def is_money(column) -> bool:
    return (
        any(word in column.name for word in MONEY_WORDS)
        and not column.name.endswith("_id")
        and column.name not in NOT_MONEY
    )


def has_currency(table) -> bool:
    return any(c.name.endswith("currency") for c in table.columns)


def test_no_float_columns():
    for table in Base.metadata.tables.values():
        for column in table.columns:
            assert not isinstance(column.type, Float), f"{table.name}.{column.name} is a float"


def test_money_columns_are_decimal():
    for table in Base.metadata.tables.values():
        for column in table.columns:
            if is_money(column):
                assert isinstance(column.type, Numeric), f"{table.name}.{column.name}"
                assert column.type.scale == 4, f"{table.name}.{column.name}"


def test_money_tables_carry_a_currency():
    for table in Base.metadata.tables.values():
        if not any(is_money(c) for c in table.columns):
            continue
        owner = Base.metadata.tables[LINE_ITEM_PARENTS.get(table.name, table.name)]
        assert has_currency(owner), f"{table.name} has money but no currency"


def test_currency_columns_are_iso_codes_checked_in_the_database():
    for table in Base.metadata.tables.values():
        for column in table.columns:
            if column.name.endswith("currency"):
                assert isinstance(column.type, CHAR) and column.type.length == 3
                checks = {c.name for c in table.constraints if "iso4217" in str(c.name)}
                assert any(column.name in n for n in checks), f"{table.name}.{column.name}"


def test_every_foreign_key_has_an_explicit_delete_rule():
    for table in Base.metadata.tables.values():
        for fk in table.foreign_keys:
            assert fk.ondelete, f"{table.name}.{fk.parent.name} has no ondelete"


def test_primary_keys_are_uuids():
    for table in Base.metadata.tables.values():
        for column in table.primary_key.columns:
            assert column.type.python_type.__name__ == "UUID", f"{table.name}.{column.name}"


def test_lowercase_currency_is_rejected(db):
    db.add(CompanySettings(display_name="x", base_currency="inr"))
    with pytest.raises(IntegrityError):
        db.commit()


def test_unknown_status_is_rejected(db):
    with pytest.raises(IntegrityError, match="ck_buyers_buyer_status"):
        db.execute(
            text(
                "INSERT INTO buyers"
                " (id, company_name, buyer_type, country, preferred_currency, status)"
                " VALUES (gen_random_uuid(), 'x', 'domestic_exporter', 'India', 'INR', 'bogus')"
            )
        )


def test_buyer_defaults(db):
    buyer = Buyer(company_name="Test Exports", buyer_type="domestic_exporter", country="India")
    db.add(buyer)
    db.commit()
    assert buyer.preferred_currency == "INR"
    assert buyer.status == "prospect"


def test_financial_year():
    assert financial_year(date(2026, 4, 1)) == "2627"
    assert financial_year(date(2027, 3, 31)) == "2627"
    assert financial_year(date(2026, 3, 31)) == "2526"


def test_reference_numbers_are_sequential_per_year(db):
    on = date(2026, 11, 15)
    first = next_reference(db, ReferenceKind.ENQUIRY, on)
    second = next_reference(db, ReferenceKind.ENQUIRY, on)
    other = next_reference(db, ReferenceKind.QUOTATION, on)
    next_year = next_reference(db, ReferenceKind.ENQUIRY, date(2027, 4, 1))
    db.commit()
    assert (first, second, other, next_year) == (
        "ENQ-2627-0001",
        "ENQ-2627-0002",
        "QT-2627-0001",
        "ENQ-2728-0001",
    )


def test_migration_matches_models():
    """The migration creates exactly the tables the models define."""
    tables = set(inspect(get_engine()).get_table_names()) - {"alembic_version"}
    assert tables == set(Base.metadata.tables)


def test_migrations_downgrade_and_upgrade_cleanly():
    cfg = alembic_config()
    command.downgrade(cfg, "base")
    assert inspect(get_engine()).get_table_names() in ([], ["alembic_version"])
    command.upgrade(cfg, "head")
    assert "payments" in inspect(get_engine()).get_table_names()

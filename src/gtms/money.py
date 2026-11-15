"""Column types for money, rates and quantities (blueprint §5, rules 2-3).

Money is always DECIMAL, never float. Every amount lives next to an ISO 4217
currency code; amounts converted to the base currency carry the rate used.
"""

from sqlalchemy import CHAR, CheckConstraint, Numeric, event
from sqlalchemy.orm import mapped_column

MONEY = Numeric(18, 4)
RATE = Numeric(18, 8)
QUANTITY = Numeric(18, 3)
PERCENT = Numeric(9, 4)


def currency(**kwargs):
    """A CHAR(3) ISO 4217 code, checked in the database.

    The CHECK is added to the table (not the column) once the column is attached,
    because Alembic autogenerate only picks up table-level check constraints."""
    column = mapped_column(CHAR(3), **kwargs)
    event.listen(column.column, "after_parent_attach", _add_iso4217_check)
    return column


def _add_iso4217_check(column, table) -> None:
    table.append_constraint(
        CheckConstraint(f"{column.name} ~ '^[A-Z]{{3}}$'", name=f"{column.name}_iso4217")
    )

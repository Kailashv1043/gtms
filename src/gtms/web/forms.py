"""Form parsing for server-rendered pages.

`parse_form` validates submitted fields with a Pydantic schema and returns
either the model or a {field: message} dict the template shows next to each
input. Empty strings become None, and a missing checkbox means False.
"""

import re
import types
import typing
import unicodedata
from typing import Any

from pydantic import BaseModel, ValidationError
from starlette.datastructures import FormData


class FormError(ValueError):
    """A business-rule failure tied to one form field (or "" for the whole form)."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field
        self.message = message


def _is_bool(annotation: Any) -> bool:
    if annotation is bool:
        return True
    if isinstance(annotation, types.UnionType) or typing.get_origin(annotation) is typing.Union:
        return bool in typing.get_args(annotation)
    return False


def form_values(form: FormData, schema: type[BaseModel]) -> dict[str, Any]:
    data: dict[str, Any] = {}
    for name, field in schema.model_fields.items():
        if _is_bool(field.annotation):
            data[name] = name in form
            continue
        if name not in form:
            continue
        value = form.get(name)
        if isinstance(value, str):
            value = value.strip()
        data[name] = value if value != "" else None
    return data


def validate(schema: type[BaseModel], data: dict[str, Any]):
    try:
        return schema.model_validate(data), {}
    except ValidationError as exc:
        return None, errors_from(exc)


def errors_from(exc: ValidationError, prefix: str = "") -> dict[str, str]:
    errors: dict[str, str] = {}
    for err in exc.errors():
        field = prefix + ".".join(str(p) for p in err["loc"]) if err["loc"] else ""
        message = err["msg"].removeprefix("Value error, ")
        if err["type"] == "missing" or (err["type"] == "string_type" and err.get("input") is None):
            message = "Required."
        errors.setdefault(field, message)
    return errors


async def parse_form(request, schema: type[BaseModel]):
    """Returns (model, {}, raw) on success or (None, errors, raw) on failure.
    `raw` is the submitted values, for re-filling the form."""
    form = await request.form()
    data = form_values(form, schema)
    model, errors = validate(schema, data)
    return model, errors, data


def rows(form: FormData, prefix: str, fields: list[str]) -> list[dict[str, Any]]:
    """Repeated line-item inputs named `<prefix>_<field>`, one value per row.
    Rows where every field is blank are dropped."""
    columns = {f: form.getlist(f"{prefix}_{f}") for f in fields}
    count = max((len(v) for v in columns.values()), default=0)
    result = []
    for i in range(count):
        row = {}
        for f in fields:
            values = columns[f]
            value = values[i].strip() if i < len(values) and isinstance(values[i], str) else ""
            row[f] = value or None
        if any(v is not None for v in row.values()):
            result.append(row)
    return result


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")

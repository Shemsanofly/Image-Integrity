"""Generate the Mermaid ER diagram directly from the SQLAlchemy models, so it cannot drift from the schema.

Usage (from the repository root):
    backend/.venv/bin/python scripts/generate_er_diagram.py > docs/report/diagrams/er-diagram.mmd
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Text  # noqa: E402

import app.models  # noqa: E402,F401  (registers the tables)
from app.database.session import SCHEMA_VERSION, Base  # noqa: E402

TYPE_NAMES = [(Boolean, "bool"), (Integer, "int"), (Float, "float"), (JSON, "json"), (Text, "text"),
              (DateTime, "datetime"), (String, "string")]


def type_name(column) -> str:
    impl = getattr(column.type, "impl", column.type)
    for cls, name in TYPE_NAMES:
        if isinstance(impl, cls):
            return name
    return "string"


def main() -> None:
    lines = [f"%% Generated from the SQLAlchemy models (schema version {SCHEMA_VERSION}) by scripts/generate_er_diagram.py",
             "erDiagram"]
    relations = []
    for table in Base.metadata.sorted_tables:
        lines.append(f"  {table.name} {{")
        for col in table.columns:
            keys = []
            if col.primary_key:
                keys.append("PK")
            if col.foreign_keys:
                keys.append("FK")
            if col.unique and not col.primary_key:
                keys.append("UK")
            comment = "nullable" if col.nullable and not col.primary_key else ""
            line = f"    {type_name(col)} {col.name}"
            if keys:
                line += " " + ", ".join(keys)
            if comment:
                line += f' "{comment}"'
            lines.append(line)
        lines.append("  }")
        for col in table.columns:
            for fk in col.foreign_keys:
                parent = fk.column.table.name
                if col.unique and col.nullable:
                    card = "|o--o|"
                elif col.unique:
                    card = "||--o|"
                elif col.nullable:
                    card = "|o--o{"
                else:
                    card = "||--o{"
                relations.append(f'  {parent} {card} {table.name} : "{col.name}"')
    print("\n".join(lines + relations))


if __name__ == "__main__":
    main()

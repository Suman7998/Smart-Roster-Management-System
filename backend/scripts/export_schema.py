"""Regenerate database/schema.sql from the SQLAlchemy PostgreSQL metadata."""
from pathlib import Path

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import AddConstraint, CreateIndex, CreateTable

from app.core.database import Base
from app import models  # noqa: F401 - register metadata


def export() -> Path:
    dialect = postgresql.dialect()
    statements = [
        "-- Generated from backend/app/models/entities.py. Apply through Alembic in deployed environments.",
        "BEGIN;",
    ]
    for table in Base.metadata.sorted_tables:
        statements.append(str(CreateTable(table, if_not_exists=True).compile(dialect=dialect)).strip() + ";")
    for table in Base.metadata.sorted_tables:
        for constraint in table.foreign_key_constraints:
            if constraint.use_alter:
                statements.append(str(AddConstraint(constraint)).strip() + ";")
        for index in table.indexes:
            statements.append(str(CreateIndex(index, if_not_exists=True).compile(dialect=dialect)).strip() + ";")
    statements += ["COMMIT;", ""]
    output = Path(__file__).resolve().parents[2] / "database" / "schema.sql"
    output.write_text("\n\n".join(statements), encoding="utf-8")
    return output


if __name__ == "__main__":
    print(export())

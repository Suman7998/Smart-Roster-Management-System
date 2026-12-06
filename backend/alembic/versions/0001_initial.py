"""Create the initial roster schema."""
from alembic import op
from sqlalchemy import inspect

from app.core.database import Base
from app import models  # noqa: F401

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    existing_tables = set(inspect(bind).get_table_names())

    # Supabase was bootstrapped from database/schema.sql before the API host
    # was connected. Adopt that complete schema instead of trying to recreate
    # existing tables when the first Render deploy runs Alembic.
    if "organizations" in existing_tables:
        # This migration predates later additions such as scheduling_jobs. A
        # schema bootstrapped from schema.sql may be complete for this revision
        # while a subsequent migration owns those newer tables.
        expected_tables = set(Base.metadata.tables) - {"scheduling_jobs"}
        missing_tables = expected_tables - existing_tables
        if missing_tables:
            raise RuntimeError(
                "Existing roster schema is incomplete; missing tables: "
                + ", ".join(sorted(missing_tables))
            )
        return

    Base.metadata.create_all(bind=bind)


def downgrade():
    Base.metadata.drop_all(bind=op.get_bind())

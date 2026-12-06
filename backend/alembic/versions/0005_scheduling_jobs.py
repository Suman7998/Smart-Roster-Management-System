"""Add persistent scheduling job records."""

from alembic import op
from sqlalchemy import DateTime, ForeignKey, JSON, String, Text, Uuid, inspect

revision = "0005_scheduling_jobs"
down_revision = "0004_align_demo_weekly_offs"
branch_labels = None
depends_on = None


def upgrade():
    # Production Supabase schema changes are applied by its owner through SQL
    # Editor. Keep this migration idempotent so Render can record the revision
    # after that prerequisite has been applied.
    inspector = inspect(op.get_bind())
    if "scheduling_jobs" not in inspector.get_table_names():
        op.create_table(
            "scheduling_jobs",
            op.Column("id", Uuid(as_uuid=False), primary_key=True),
            op.Column("organization_id", Uuid(as_uuid=False), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
            op.Column("requested_by", Uuid(as_uuid=False), ForeignKey("user_profiles.id", ondelete="SET NULL")),
            op.Column("kind", String(32), nullable=False),
            op.Column("status", String(24), nullable=False, server_default="queued"),
            op.Column("stage", String(32), nullable=False, server_default="queued"),
            op.Column("payload", JSON, nullable=False, server_default="{}"),
            op.Column("result", JSON),
            op.Column("error", Text),
            op.Column("created_at", DateTime(timezone=True), nullable=False, server_default="now()"),
            op.Column("started_at", DateTime(timezone=True)),
            op.Column("finished_at", DateTime(timezone=True)),
        )

    existing_indexes = {index["name"] for index in inspect(op.get_bind()).get_indexes("scheduling_jobs")}
    indexes = {
        "ix_scheduling_jobs_organization_id": ["organization_id"],
        "ix_scheduling_jobs_requested_by": ["requested_by"],
        "ix_scheduling_jobs_status": ["status"],
        "ix_scheduling_jobs_status_created": ["status", "created_at"],
    }
    for index_name, columns in indexes.items():
        if index_name not in existing_indexes:
            op.create_index(index_name, "scheduling_jobs", columns)


def downgrade():
    op.drop_table("scheduling_jobs")

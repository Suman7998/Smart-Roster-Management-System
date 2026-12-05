"""Index operational foreign keys used in joins and deletes."""
from alembic import op

revision = "0002_fk_indexes"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


INDEXES = {
    "audit_logs": ("actor_id",),
    "brand_processes": ("default_shift_id",),
    "comp_off_requests": ("approver_id",),
    "coverage_requirement_exceptions": ("shift_id",),
    "coverage_requirements": ("shift_id",),
    "leave_requests": ("approver_id",),
    "operating_calendar_rules": ("shift_id",),
    "pods": ("lead_employee_id",),
    "roster_approvals": ("decided_by", "requested_by"),
    "rosters": ("created_by",),
    "user_profiles": ("employee_id",),
}


def upgrade():
    for table, columns in INDEXES.items():
        for column in columns:
            op.execute(f"CREATE INDEX IF NOT EXISTS ix_{table}_{column} ON {table} ({column})")


def downgrade():
    for table, columns in INDEXES.items():
        for column in columns:
            op.execute(f"DROP INDEX IF EXISTS ix_{table}_{column}")

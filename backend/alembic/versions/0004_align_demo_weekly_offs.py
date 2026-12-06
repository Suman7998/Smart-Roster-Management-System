"""Align legacy SQL-seeded demo weekly offs with the application seed."""

from alembic import op

revision = "0004_align_demo_weekly_offs"
down_revision = "0003_repair_demo_roster_seed"
branch_labels = None
depends_on = None


def upgrade():
    # The old SQL seed gave every employee weekend offs. These three shared
    # workers require staggered rotations to cover Northwind and Lumen CS.
    op.execute("""
        UPDATE employees AS e
        SET weekly_off_days = CASE e.employee_code
            WHEN 'DS-003' THEN '[0,1]'::json
            WHEN 'DS-004' THEN '[2,3]'::json
            WHEN 'DS-006' THEN '[0,1]'::json
        END
        FROM organizations AS o
        WHERE e.organization_id = o.id
          AND o.name = 'DataStraw Demo Operations'
          AND e.employee_code IN ('DS-003', 'DS-004', 'DS-006')
    """)


def downgrade():
    # Do not restore the legacy data defect on a code rollback.
    pass

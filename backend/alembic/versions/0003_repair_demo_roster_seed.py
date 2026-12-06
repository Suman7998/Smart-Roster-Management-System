"""Repair legacy demo records that made the default monthly roster infeasible."""

from alembic import op

revision = "0003_repair_demo_roster_seed"
down_revision = "0002_fk_indexes"
branch_labels = None
depends_on = None


def upgrade():
    # A prior demo seed approved leave for DS-010, the sole Mint & Main
    # assignee. Keep the sample available for review without blocking solves.
    op.execute("""
        UPDATE leave_requests AS l
        SET reason = 'Sample planned leave request',
            status = 'pending',
            approver_id = NULL,
            decided_at = NULL
        FROM employees AS e
        JOIN organizations AS o ON o.id = e.organization_id
        WHERE l.employee_id = e.id
          AND o.name = 'DataStraw Demo Operations'
          AND e.employee_code = 'DS-010'
          AND l.reason = 'Sample approved leave scenario'
    """)

    # Lumen NDR is a two-hour process; keep its default coverage rule on the
    # same shift so the roster model does not ask for an eight-hour day.
    op.execute("""
        UPDATE brand_processes AS bp
        SET default_shift_id = s.id
        FROM brands AS b
        JOIN organizations AS o ON o.id = b.organization_id,
             processes AS p,
             shifts AS s
        WHERE bp.brand_id = b.id
          AND bp.process_id = p.id
          AND o.name = 'DataStraw Demo Operations'
          AND b.code = 'LUMEN'
          AND p.organization_id = o.id
          AND p.code = 'NDR'
          AND s.organization_id = o.id
          AND s.code = 'NDR-LITE'
    """)
    op.execute("""
        UPDATE coverage_requirements AS cr
        SET shift_id = bp.default_shift_id
        FROM brand_processes AS bp
        JOIN brands AS b ON b.id = bp.brand_id
        JOIN organizations AS o ON o.id = b.organization_id
        JOIN processes AS p ON p.id = bp.process_id
        WHERE cr.brand_process_id = bp.id
          AND o.name = 'DataStraw Demo Operations'
          AND b.code = 'LUMEN'
          AND p.code = 'NDR'
          AND cr.date IS NULL
          AND cr.weekday IS NULL
          AND cr.shift_id IS DISTINCT FROM bp.default_shift_id
    """)


def downgrade():
    # Keep corrected operational demo records intact on code rollback.
    pass

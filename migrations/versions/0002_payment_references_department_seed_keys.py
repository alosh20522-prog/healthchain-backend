"""Add wallet transaction references and stable department seed keys."""
from alembic import op
import sqlalchemy as sa


revision = "0002_payment_references"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    payment_columns = {column["name"] for column in sa.inspect(bind).get_columns("payments")}
    if "transaction_reference" not in payment_columns:
        op.add_column("payments", sa.Column("transaction_reference", sa.String(length=120), nullable=True))
    payment_constraints = {item["name"] for item in sa.inspect(bind).get_unique_constraints("payments")}
    if "uq_payments_method_transaction_reference" not in payment_constraints:
        op.create_unique_constraint(
            "uq_payments_method_transaction_reference", "payments", ["method", "transaction_reference"]
        )

    # Repoint references before deduplicating rows so their department links survive.
    canonical_departments = """
        SELECT DISTINCT ON (facility_id, name) facility_id, name, id AS keep_id
        FROM departments
        ORDER BY facility_id, name, id
    """
    op.execute(sa.text(f"""
        UPDATE staff_assignments AS assignment
        SET department_id = canonical.keep_id
        FROM departments AS duplicate
        JOIN ({canonical_departments}) AS canonical
          ON canonical.facility_id = duplicate.facility_id AND canonical.name = duplicate.name
        WHERE assignment.department_id = duplicate.id AND duplicate.id <> canonical.keep_id
    """))
    op.execute(sa.text(f"""
        UPDATE facility_services AS service
        SET department_id = canonical.keep_id
        FROM departments AS duplicate
        JOIN ({canonical_departments}) AS canonical
          ON canonical.facility_id = duplicate.facility_id AND canonical.name = duplicate.name
        WHERE service.department_id = duplicate.id AND duplicate.id <> canonical.keep_id
    """))

    # Keep the oldest matching department row before adding the upsert key.
    op.execute(sa.text("""
        DELETE FROM departments AS duplicate
        USING (
            SELECT DISTINCT ON (facility_id, name) facility_id, name, id AS keep_id
            FROM departments
            ORDER BY facility_id, name, id
        ) AS canonical
        WHERE duplicate.facility_id = canonical.facility_id
          AND duplicate.name = canonical.name
          AND duplicate.id <> canonical.keep_id
    """))
    department_constraints = {item["name"] for item in sa.inspect(bind).get_unique_constraints("departments")}
    if "uq_departments_facility_name" not in department_constraints:
        op.create_unique_constraint(
            "uq_departments_facility_name", "departments", ["facility_id", "name"]
        )


def downgrade() -> None:
    bind = op.get_bind()
    if "uq_departments_facility_name" in {item["name"] for item in sa.inspect(bind).get_unique_constraints("departments")}:
        op.drop_constraint("uq_departments_facility_name", "departments", type_="unique")
    if "uq_payments_method_transaction_reference" in {item["name"] for item in sa.inspect(bind).get_unique_constraints("payments")}:
        op.drop_constraint("uq_payments_method_transaction_reference", "payments", type_="unique")
    if "transaction_reference" in {column["name"] for column in sa.inspect(bind).get_columns("payments")}:
        op.drop_column("payments", "transaction_reference")

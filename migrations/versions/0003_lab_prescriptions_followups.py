"""Add laboratory, prescription, and follow-up tables."""
from alembic import op
from app.core.database import Base
from app import models  # noqa: F401

revision = "0003_clinical_workflows"
down_revision = "0002_payment_references"
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind(), tables=[
        models.LabOrder.__table__, models.LabResult.__table__,
        models.Prescription.__table__, models.FollowUp.__table__,
    ])


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind(), tables=[
        models.FollowUp.__table__, models.Prescription.__table__,
        models.LabResult.__table__, models.LabOrder.__table__,
    ])

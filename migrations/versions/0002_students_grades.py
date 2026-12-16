"""students and grades

Revision ID: 0002_students_grades
Revises: 0001_initial
Create Date: 2026-12-16
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_students_grades"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "students",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("class_name", sa.String(length=120), nullable=True),
        sa.Column("is_favorite", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_id", "email", name="uq_students_owner_email"),
    )
    op.create_index("ix_students_owner_id", "students", ["owner_id"])
    op.create_index("ix_students_email", "students", ["email"])

    op.create_table(
        "grades",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("exam_id", sa.String(length=36), nullable=False),
        sa.Column("student_id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("scores", sa.JSON(), nullable=True),
        sa.Column("total_score", sa.Float(), nullable=False),
        sa.Column("max_score", sa.Float(), nullable=False),
        sa.Column("percentage", sa.Float(), nullable=False),
        sa.Column("is_published", sa.Boolean(), nullable=False),
        sa.Column("published_at", sa.DateTime(), nullable=True),
        sa.Column("email_sent_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["exam_id"], ["exams.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["students.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("exam_id", "student_id", name="uq_grades_exam_student"),
    )
    op.create_index("ix_grades_exam_id", "grades", ["exam_id"])
    op.create_index("ix_grades_student_id", "grades", ["student_id"])
    op.create_index("ix_grades_owner_id", "grades", ["owner_id"])
    op.create_index("ix_grades_exam_published", "grades", ["exam_id", "is_published"])


def downgrade() -> None:
    op.drop_index("ix_grades_exam_published", table_name="grades")
    op.drop_index("ix_grades_owner_id", table_name="grades")
    op.drop_index("ix_grades_student_id", table_name="grades")
    op.drop_index("ix_grades_exam_id", table_name="grades")
    op.drop_table("grades")
    op.drop_index("ix_students_email", table_name="students")
    op.drop_index("ix_students_owner_id", table_name="students")
    op.drop_table("students")

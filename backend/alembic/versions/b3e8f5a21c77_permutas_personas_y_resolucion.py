"""Permutas: personas involucradas y quién la resolvió

Revision ID: b3e8f5a21c77
Revises: a7d2c91e4b10
Create Date: 2026-12-16

La tabla permuta todavía no tenía filas, por eso se pueden agregar columnas obligatorias.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "b3e8f5a21c77"
down_revision: Union[str, None] = "a7d2c91e4b10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("permuta", sa.Column("personal_origen_id", sa.Integer(), nullable=False))
    op.add_column("permuta", sa.Column("personal_destino_id", sa.Integer(), nullable=False))
    op.add_column("permuta", sa.Column("resuelta_por_usuario_id", sa.Integer(), nullable=True))
    op.add_column("permuta", sa.Column("motivo_resolucion", sa.String(), nullable=True))
    op.create_index(op.f("ix_permuta_personal_origen_id"), "permuta", ["personal_origen_id"], unique=False)
    op.create_index(op.f("ix_permuta_personal_destino_id"), "permuta", ["personal_destino_id"], unique=False)
    op.create_foreign_key("fk_permuta_personal_origen", "permuta", "personal", ["personal_origen_id"], ["id"])
    op.create_foreign_key("fk_permuta_personal_destino", "permuta", "personal", ["personal_destino_id"], ["id"])
    op.create_foreign_key("fk_permuta_resuelta_por", "permuta", "usuario", ["resuelta_por_usuario_id"], ["id"])


def downgrade() -> None:
    op.drop_constraint("fk_permuta_resuelta_por", "permuta", type_="foreignkey")
    op.drop_constraint("fk_permuta_personal_destino", "permuta", type_="foreignkey")
    op.drop_constraint("fk_permuta_personal_origen", "permuta", type_="foreignkey")
    op.drop_index(op.f("ix_permuta_personal_destino_id"), table_name="permuta")
    op.drop_index(op.f("ix_permuta_personal_origen_id"), table_name="permuta")
    op.drop_column("permuta", "motivo_resolucion")
    op.drop_column("permuta", "resuelta_por_usuario_id")
    op.drop_column("permuta", "personal_destino_id")
    op.drop_column("permuta", "personal_origen_id")

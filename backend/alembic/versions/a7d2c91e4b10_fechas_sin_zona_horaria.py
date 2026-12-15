"""Las fechas con hora se guardan sin zona horaria (hora local de Argentina)

Revision ID: a7d2c91e4b10
Revises: fe5c6b269167
Create Date: 2026-12-14

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "a7d2c91e4b10"
down_revision: Union[str, None] = "fe5c6b269167"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ZONA = "America/Argentina/Buenos_Aires"
COLUMNAS = [
    ("asignacion", "inicio"),
    ("asignacion", "fin"),
    ("indisponibilidad", "desde"),
    ("indisponibilidad", "hasta"),
    ("permuta", "creada_en"),
    ("permuta", "actualizada_en"),
    ("auditoria", "creado_en"),
]


def upgrade() -> None:
    for tabla, columna in COLUMNAS:
        op.alter_column(
            tabla,
            columna,
            existing_type=sa.DateTime(timezone=True),
            type_=sa.DateTime(),
            existing_nullable=False,
            postgresql_using=f"{columna} AT TIME ZONE '{ZONA}'",
        )


def downgrade() -> None:
    for tabla, columna in COLUMNAS:
        op.alter_column(
            tabla,
            columna,
            existing_type=sa.DateTime(),
            type_=sa.DateTime(timezone=True),
            existing_nullable=False,
            postgresql_using=f"{columna} AT TIME ZONE '{ZONA}'",
        )

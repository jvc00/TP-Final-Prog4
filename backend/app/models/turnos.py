from datetime import time

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class TipoTurno(SQLModel, table=True):
    """Si hora_fin <= hora_inicio, el turno termina al día siguiente."""

    id: int | None = Field(default=None, primary_key=True)
    servicio_id: int = Field(foreign_key="servicio.id", index=True)
    nombre: str
    hora_inicio: time
    hora_fin: time
    color: str = "#3b82f6"
    activo: bool = True


class CoberturaMinima(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("tipo_turno_id", "puesto_id"),)

    id: int | None = Field(default=None, primary_key=True)
    tipo_turno_id: int = Field(foreign_key="tipoturno.id", index=True)
    puesto_id: int = Field(foreign_key="puesto.id")
    cantidad: int = 1

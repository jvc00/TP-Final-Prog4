from pydantic import NaiveDatetime
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from .enums import EstadoRol


class RolMensual(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("servicio_id", "anio", "mes"),)

    id: int | None = Field(default=None, primary_key=True)
    servicio_id: int = Field(foreign_key="servicio.id", index=True)
    anio: int
    mes: int
    estado: str = EstadoRol.borrador.value


class Asignacion(SQLModel, table=True):
    """inicio y fin se guardan en cada asignación: editar un tipo de turno no cambia el historial."""

    __table_args__ = (UniqueConstraint("personal_id", "inicio"),)

    id: int | None = Field(default=None, primary_key=True)
    rol_id: int = Field(foreign_key="rolmensual.id", index=True)
    personal_id: int = Field(foreign_key="personal.id", index=True)
    tipo_turno_id: int = Field(foreign_key="tipoturno.id")
    inicio: NaiveDatetime = Field(index=True)
    fin: NaiveDatetime
    forzada: bool = False
    motivo_forzado: str | None = None
    version: int = 1

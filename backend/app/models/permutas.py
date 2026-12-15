from datetime import datetime

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from .enums import EstadoPermuta


class Permuta(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    asignacion_origen_id: int = Field(foreign_key="asignacion.id", index=True)
    asignacion_destino_id: int = Field(foreign_key="asignacion.id", index=True)
    estado: str = EstadoPermuta.propuesta.value
    creada_en: NaiveDatetime = Field(default_factory=datetime.now)
    actualizada_en: NaiveDatetime = Field(default_factory=datetime.now)

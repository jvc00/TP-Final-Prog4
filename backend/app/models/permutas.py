from datetime import datetime

from pydantic import NaiveDatetime
from sqlmodel import Field, SQLModel

from .enums import EstadoPermuta


class Permuta(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    asignacion_origen_id: int = Field(foreign_key="asignacion.id", index=True)
    asignacion_destino_id: int = Field(foreign_key="asignacion.id", index=True)
    # Las personas al momento de proponer (después de ejecutarse, las guardias cambian de dueño).
    personal_origen_id: int = Field(foreign_key="personal.id", index=True)
    personal_destino_id: int = Field(foreign_key="personal.id", index=True)
    estado: str = EstadoPermuta.propuesta.value
    resuelta_por_usuario_id: int | None = Field(default=None, foreign_key="usuario.id")
    motivo_resolucion: str | None = None
    creada_en: NaiveDatetime = Field(default_factory=datetime.now)
    actualizada_en: NaiveDatetime = Field(default_factory=datetime.now)

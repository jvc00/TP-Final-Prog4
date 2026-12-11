from datetime import datetime

from sqlmodel import Field, SQLModel


class Auditoria(SQLModel, table=True):
    """Solo se agregan filas; nunca se editan ni se borran."""

    id: int | None = Field(default=None, primary_key=True)
    usuario_id: int | None = Field(default=None, foreign_key="usuario.id")
    servicio_id: int | None = Field(default=None, foreign_key="servicio.id")
    accion: str
    entidad: str
    entidad_id: int | None = None
    motivo: str | None = None
    creado_en: datetime = Field(default_factory=datetime.now)

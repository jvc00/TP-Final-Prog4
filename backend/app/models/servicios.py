from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel

from .enums import RolPersonal


class Servicio(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    nombre: str
    activo: bool = True


class Puesto(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("servicio_id", "nombre"),)

    id: int | None = Field(default=None, primary_key=True)
    servicio_id: int = Field(foreign_key="servicio.id", index=True)
    nombre: str


class Personal(SQLModel, table=True):
    __table_args__ = (UniqueConstraint("usuario_id", "servicio_id"),)

    id: int | None = Field(default=None, primary_key=True)
    usuario_id: int = Field(foreign_key="usuario.id", index=True)
    servicio_id: int = Field(foreign_key="servicio.id", index=True)
    puesto_id: int | None = Field(default=None, foreign_key="puesto.id")
    rol: str = RolPersonal.personal.value  # "jefe" | "personal"
    activo: bool = True

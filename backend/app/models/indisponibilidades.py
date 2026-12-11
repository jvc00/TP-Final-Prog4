from datetime import datetime

from sqlmodel import Field, SQLModel


class Indisponibilidad(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    personal_id: int = Field(foreign_key="personal.id", index=True)
    desde: datetime
    hasta: datetime
    motivo: str

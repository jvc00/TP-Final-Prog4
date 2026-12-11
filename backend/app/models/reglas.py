from datetime import date, time

from sqlmodel import Field, SQLModel


class ReglaServicio(SQLModel, table=True):
    """Una fila por servicio."""

    servicio_id: int = Field(foreign_key="servicio.id", primary_key=True)
    descanso_minimo_horas: int = 12
    tope_horas_mensuales: int = 192
    max_guardias_consecutivas: int = 3


class ParametroGeneral(SQLModel, table=True):
    """Una sola fila: franja nocturna."""

    id: int | None = Field(default=None, primary_key=True)
    nocturna_inicio: time = time(21, 0)
    nocturna_fin: time = time(6, 0)


class Feriado(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    fecha: date = Field(unique=True, index=True)
    descripcion: str

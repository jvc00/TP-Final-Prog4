from datetime import time

from pydantic import BaseModel


class HorasPersonaOut(BaseModel):
    personal_id: int
    nombre: str
    puesto_nombre: str | None
    guardias: int
    horas_totales: float
    horas_diurnas: float
    horas_nocturnas: float
    horas_feriado: float


class HorasTotalesOut(BaseModel):
    guardias: int
    horas_totales: float
    horas_diurnas: float
    horas_nocturnas: float
    horas_feriado: float


class HorasOut(BaseModel):
    servicio_id: int
    anio: int
    mes: int
    franja_nocturna_inicio: time
    franja_nocturna_fin: time
    personas: list[HorasPersonaOut]
    totales: HorasTotalesOut

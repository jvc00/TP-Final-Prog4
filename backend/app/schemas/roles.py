from datetime import date, datetime

from pydantic import BaseModel, Field


class RolIn(BaseModel):
    anio: int = Field(ge=2000, le=2100)
    mes: int = Field(ge=1, le=12)


class RolOut(BaseModel):
    id: int
    servicio_id: int
    anio: int
    mes: int
    estado: str


class AsignacionIn(BaseModel):
    personal_id: int
    tipo_turno_id: int
    fecha: date
    forzar: bool = False
    motivo: str | None = Field(default=None, max_length=500)


class AsignacionOut(BaseModel):
    id: int
    rol_id: int
    personal_id: int
    personal_nombre: str
    tipo_turno_id: int
    tipo_turno_nombre: str
    color: str
    inicio: datetime
    fin: datetime
    forzada: bool
    motivo_forzado: str | None
    version: int


class RolDetalleOut(RolOut):
    asignaciones: list[AsignacionOut]


class CeldaCobertura(BaseModel):
    fecha: date
    tipo_turno_id: int
    tipo_turno_nombre: str
    puesto_id: int
    puesto_nombre: str
    requeridos: int
    asignados: int
    faltan: int
    semaforo: str  # "verde" cubierto, "amarillo" parcial, "rojo" sin nadie


class CoberturaOut(BaseModel):
    rol_id: int
    completa: bool
    celdas_incompletas: int
    celdas: list[CeldaCobertura]


class PublicarIn(BaseModel):
    forzar: bool = False
    motivo: str | None = Field(default=None, max_length=500)


class MiGuardiaOut(BaseModel):
    id: int
    servicio_id: int
    servicio_nombre: str
    rol_estado: str
    tipo_turno_nombre: str
    color: str
    inicio: datetime
    fin: datetime

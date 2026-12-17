from datetime import datetime

from pydantic import BaseModel, Field


class PermutaIn(BaseModel):
    asignacion_origen_id: int  # la guardia propia que se entrega
    asignacion_destino_id: int  # la guardia de la otra persona que se recibe


class RechazoIn(BaseModel):
    motivo: str | None = Field(default=None, max_length=300)


class GuardiaPermutaOut(BaseModel):
    asignacion_id: int
    personal_id: int
    personal_nombre: str
    tipo_turno_nombre: str
    color: str
    inicio: datetime
    fin: datetime


class PermutaOut(BaseModel):
    id: int
    estado: str
    servicio_id: int
    servicio_nombre: str
    creada_en: datetime
    actualizada_en: datetime
    origen: GuardiaPermutaOut
    destino: GuardiaPermutaOut
    resuelta_por_nombre: str | None
    motivo_resolucion: str | None
    acciones: list[str]  # lo que puede hacer quien consulta: aceptar, aprobar, rechazar, cancelar


class IntercambiableOut(BaseModel):
    asignacion_id: int
    personal_id: int
    personal_nombre: str
    tipo_turno_nombre: str
    color: str
    inicio: datetime
    fin: datetime
    compatible: bool | None  # solo si se pide validar=true
    motivos: list[str]


class CandidatoOut(BaseModel):
    personal_id: int
    nombre: str
    puesto_nombre: str | None
    horas_mes: float
    guardias_mes: int
    apto: bool
    motivos: list[str]

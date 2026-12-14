from datetime import time

from pydantic import BaseModel, Field

COLOR = r"^#[0-9a-fA-F]{6}$"


class CoberturaIn(BaseModel):
    puesto_id: int
    cantidad: int = Field(ge=1, le=100)


class CoberturaOut(BaseModel):
    puesto_id: int
    cantidad: int


class TipoTurnoIn(BaseModel):
    nombre: str = Field(min_length=1, max_length=80)
    hora_inicio: time
    hora_fin: time
    color: str = Field(default="#3b82f6", pattern=COLOR)
    cobertura: list[CoberturaIn] = []


class TipoTurnoPatch(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=80)
    hora_inicio: time | None = None
    hora_fin: time | None = None
    color: str | None = Field(default=None, pattern=COLOR)
    activo: bool | None = None
    cobertura: list[CoberturaIn] | None = None  # si viene, reemplaza la cobertura completa


class TipoTurnoOut(BaseModel):
    id: int
    servicio_id: int
    nombre: str
    hora_inicio: time
    hora_fin: time
    color: str
    activo: bool
    cobertura: list[CoberturaOut]

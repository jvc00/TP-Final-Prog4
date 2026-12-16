from datetime import date, time

from pydantic import BaseModel, Field, model_validator


class ReglaIn(BaseModel):
    descanso_minimo_horas: int = Field(ge=0, le=72)
    tope_horas_mensuales: int = Field(ge=1, le=744)
    max_guardias_consecutivas: int = Field(ge=1, le=31)


class ReglaOut(ReglaIn):
    servicio_id: int


class ParametrosIn(BaseModel):
    nocturna_inicio: time
    nocturna_fin: time

    @model_validator(mode="after")
    def _distintas(self):
        if self.nocturna_inicio == self.nocturna_fin:
            raise ValueError("El inicio y el fin de la franja nocturna no pueden ser iguales")
        return self


class ParametrosOut(BaseModel):
    nocturna_inicio: time
    nocturna_fin: time


class FeriadoIn(BaseModel):
    fecha: date
    descripcion: str = Field(min_length=1, max_length=120)


class FeriadoOut(BaseModel):
    id: int
    fecha: date
    descripcion: str

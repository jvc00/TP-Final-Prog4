from datetime import datetime

from pydantic import BaseModel, Field, NaiveDatetime, model_validator


class IndisponibilidadIn(BaseModel):
    personal_id: int
    desde: NaiveDatetime
    hasta: NaiveDatetime
    motivo: str = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def _desde_antes_de_hasta(self):
        if self.hasta <= self.desde:
            raise ValueError("'hasta' debe ser posterior a 'desde'")
        return self


class IndisponibilidadOut(BaseModel):
    id: int
    personal_id: int
    personal_nombre: str
    servicio_id: int
    desde: datetime
    hasta: datetime
    motivo: str


class IndisponibilidadCreadaOut(IndisponibilidadOut):
    # Guardias ya asignadas que caen dentro de la indisponibilidad (no se bloquea la carga).
    guardias_afectadas: list[int]

from pydantic import BaseModel, Field


class ServicioIn(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)


class ServicioPatch(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=120)
    activo: bool | None = None


class ServicioOut(BaseModel):
    id: int
    nombre: str
    activo: bool


class PuestoIn(BaseModel):
    nombre: str = Field(min_length=1, max_length=80)


class PuestoOut(BaseModel):
    id: int
    servicio_id: int
    nombre: str

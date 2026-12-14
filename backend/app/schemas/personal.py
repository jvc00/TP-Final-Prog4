from typing import Literal

from pydantic import BaseModel, field_validator, model_validator

from .usuarios import _validar_email


class PersonalIn(BaseModel):
    """Se indica la persona por usuario_id o por email (uno solo)."""

    usuario_id: int | None = None
    email: str | None = None
    puesto_id: int | None = None
    rol: Literal["jefe", "personal"] = "personal"

    _email = field_validator("email")(lambda valor: None if valor is None else _validar_email(valor))

    @model_validator(mode="after")
    def _una_sola_referencia(self):
        if (self.usuario_id is None) == (self.email is None):
            raise ValueError("Indicá usuario_id o email, pero no los dos")
        return self


class PersonalPatch(BaseModel):
    puesto_id: int | None = None
    rol: Literal["jefe", "personal"] | None = None
    activo: bool | None = None


class PersonalOut(BaseModel):
    id: int
    usuario_id: int
    nombre: str
    email: str
    servicio_id: int
    puesto_id: int | None
    puesto_nombre: str | None
    rol: str
    activo: bool

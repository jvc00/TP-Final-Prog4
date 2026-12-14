from pydantic import BaseModel, Field, field_validator

from ..utiles import normalizar_email


def _validar_email(valor: str) -> str:
    valor = normalizar_email(valor)
    local, _, dominio = valor.partition("@")
    if not local or not dominio or "@" in dominio or " " in valor:
        raise ValueError("El email no es válido")
    return valor


class UsuarioIn(BaseModel):
    email: str = Field(max_length=200)
    nombre: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=72)
    es_admin: bool = False

    _email = field_validator("email")(_validar_email)


class UsuarioPatch(BaseModel):
    nombre: str | None = Field(default=None, min_length=1, max_length=120)
    password: str | None = Field(default=None, min_length=8, max_length=72)
    es_admin: bool | None = None
    activo: bool | None = None


class UsuarioOut(BaseModel):
    id: int
    email: str
    nombre: str
    es_admin: bool
    activo: bool

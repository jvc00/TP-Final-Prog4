from pydantic import BaseModel


class LoginIn(BaseModel):
    email: str
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MembresiaOut(BaseModel):
    personal_id: int
    servicio_id: int
    servicio_nombre: str
    rol: str
    puesto_id: int | None


class MeOut(BaseModel):
    id: int
    email: str
    nombre: str
    es_admin: bool
    servicios: list[MembresiaOut]

from sqlmodel import Field, SQLModel


class Usuario(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True)
    nombre: str
    password_hash: str
    es_admin: bool = False
    activo: bool = True

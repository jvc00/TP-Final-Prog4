import os

# Antes de importar la app: las pruebas usan una base en memoria.
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["SECRET_KEY"] = "clave-solo-para-pruebas"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlmodel import Session, SQLModel  # noqa: E402

from app import models as _models  # noqa: E402,F401
from app.database import engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Personal, Servicio, Usuario  # noqa: E402
from app.security import hashear_password  # noqa: E402

PASSWORD = "clave123"


@pytest.fixture(autouse=True)
def base_limpia():
    SQLModel.metadata.create_all(engine)
    yield
    SQLModel.metadata.drop_all(engine)


@pytest.fixture
def session():
    with Session(engine) as s:
        yield s


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def crear_usuario(session):
    def _crear(email: str, nombre: str = "Persona de Prueba", es_admin: bool = False, activo=True):
        usuario = Usuario(
            email=email, nombre=nombre, password_hash=hashear_password(PASSWORD),
            es_admin=es_admin, activo=activo,
        )
        session.add(usuario)
        session.commit()
        session.refresh(usuario)
        return usuario

    return _crear


@pytest.fixture
def crear_servicio(session):
    def _crear(nombre: str = "Guardia Central"):
        servicio = Servicio(nombre=nombre)
        session.add(servicio)
        session.commit()
        session.refresh(servicio)
        return servicio

    return _crear


@pytest.fixture
def asignar_personal(session):
    def _asignar(usuario, servicio, rol="personal"):
        personal = Personal(usuario_id=usuario.id, servicio_id=servicio.id, rol=rol)
        session.add(personal)
        session.commit()
        session.refresh(personal)
        return personal

    return _asignar


@pytest.fixture
def token_de(client):
    def _token(email: str) -> str:
        r = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD})
        assert r.status_code == 200, r.text
        return r.json()["access_token"]

    return _token

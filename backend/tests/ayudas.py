"""Datos y funciones comunes para las pruebas de los ABM."""

from types import SimpleNamespace

import pytest

from app.config import settings
from app.models import Puesto

API = "/api/v1"

# Contraseñas más rápidas de calcular: solo para las pruebas.
settings.bcrypt_rounds = 4


def cabecera(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def escenario(session, crear_usuario, crear_servicio, asignar_personal, token_de):
    """Dos servicios, cada uno con su jefe, más un administrador y un usuario sin servicio."""
    admin = crear_usuario("admin@relevo.test", "Administración Relevo", es_admin=True)
    maria = crear_usuario("maria.gomez@relevo.test", "María Gómez")
    sofia = crear_usuario("sofia.luna@relevo.test", "Sofía Luna")
    juan = crear_usuario("juan.perez@relevo.test", "Juan Pérez")

    central = crear_servicio("Guardia Central")
    pediatria = crear_servicio("Pediatría")
    asignar_personal(maria, central, rol="jefe")
    asignar_personal(sofia, pediatria, rol="jefe")

    medico = Puesto(servicio_id=central.id, nombre="Médico")
    enfermeria = Puesto(servicio_id=central.id, nombre="Enfermería")
    pediatra = Puesto(servicio_id=pediatria.id, nombre="Pediatra")
    session.add_all([medico, enfermeria, pediatra])
    session.commit()
    for puesto in (medico, enfermeria, pediatra):
        session.refresh(puesto)

    return SimpleNamespace(
        admin=cabecera(token_de(admin.email)),
        jefa_central=cabecera(token_de(maria.email)),
        jefa_pediatria=cabecera(token_de(sofia.email)),
        admin_usuario=admin,
        maria=maria,
        juan=juan,
        central=central,
        pediatria=pediatria,
        medico=medico,
        enfermeria=enfermeria,
        pediatra=pediatra,
    )

"""Escenario con personal, turnos y un rol de enero de 2027 para probar asignaciones."""

from datetime import time

import pytest

from app.models import Personal, RolMensual, TipoTurno

from .ayudas import API, cabecera, escenario  # noqa: F401


@pytest.fixture
def guardias(session, escenario, crear_usuario):  # noqa: F811
    e = escenario
    lucia = crear_usuario("lucia.fernandez@relevo.test", "Lucía Fernández")
    carlos = crear_usuario("carlos.diaz@relevo.test", "Carlos Díaz")
    e.lucia = lucia
    e.carlos = carlos

    e.juan_c = Personal(usuario_id=e.juan.id, servicio_id=e.central.id, puesto_id=e.medico.id)
    e.lucia_c = Personal(usuario_id=lucia.id, servicio_id=e.central.id, puesto_id=e.medico.id)
    e.carlos_c = Personal(usuario_id=carlos.id, servicio_id=e.central.id, puesto_id=e.enfermeria.id)
    e.dia = TipoTurno(
        servicio_id=e.central.id, nombre="Día", hora_inicio=time(8), hora_fin=time(20), color="#f59e0b"
    )
    e.noche = TipoTurno(
        servicio_id=e.central.id, nombre="Noche", hora_inicio=time(20), hora_fin=time(8), color="#6366f1"
    )
    e.rol = RolMensual(servicio_id=e.central.id, anio=2027, mes=1)
    for objeto in (e.juan_c, e.lucia_c, e.carlos_c, e.dia, e.noche, e.rol):
        session.add(objeto)
    session.commit()
    for objeto in (e.juan_c, e.lucia_c, e.carlos_c, e.dia, e.noche, e.rol):
        session.refresh(objeto)
    return e


def enero(dia: int) -> str:
    return f"2027-01-{dia:02d}"


def asignar(client, e, personal, turno, fecha, rol=None, cabeceras=None, **extra):
    """`fecha` puede ser un número (día de enero) o un texto AAAA-MM-DD."""
    if isinstance(fecha, int):
        fecha = enero(fecha)
    return client.post(
        f"{API}/roles/{(rol or e.rol).id}/asignaciones",
        json={"personal_id": personal.id, "tipo_turno_id": turno.id, "fecha": fecha, **extra},
        headers=cabeceras or e.jefa_central,
    )


__all__ = ["API", "asignar", "cabecera", "enero", "guardias"]

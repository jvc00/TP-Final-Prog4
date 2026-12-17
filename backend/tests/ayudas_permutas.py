"""Escenario para probar permutas: rol de enero de 2027 publicado y 'hoy' fijado en diciembre de 2026."""

from datetime import datetime

import pytest

from app.services import reloj

from .ayudas import API, cabecera, escenario  # noqa: F401
from .ayudas_guardias import asignar, guardias  # noqa: F401


@pytest.fixture
def reloj_fijo(monkeypatch):
    monkeypatch.setattr(reloj, "ahora", lambda: datetime(2026, 12, 20, 12, 0))


def fijar_hoy(monkeypatch, momento: datetime):
    monkeypatch.setattr(reloj, "ahora", lambda: momento)


@pytest.fixture
def permutas(guardias, client, reloj_fijo, token_de):  # noqa: F811
    """Juan tiene el Día del 10 y Lucía el Día del 12 (los dos médicos); el rol queda publicado."""
    e = guardias
    e.juan_h = cabecera(token_de(e.juan.email))
    e.lucia_h = cabecera(token_de(e.lucia.email))
    e.carlos_h = cabecera(token_de(e.carlos.email))
    e.g_juan = asignar(client, e, e.juan_c, e.dia, 10).json()
    e.g_lucia = asignar(client, e, e.lucia_c, e.dia, 12).json()
    publicado = client.post(f"{API}/roles/{e.rol.id}/publicar", json={}, headers=e.jefa_central)
    assert publicado.status_code == 200
    return e


def proponer(client, origen_id, destino_id, cabeceras):
    return client.post(
        f"{API}/permutas",
        json={"asignacion_origen_id": origen_id, "asignacion_destino_id": destino_id},
        headers=cabeceras,
    )


def accion(client, permuta_id, nombre, cabeceras, **cuerpo):
    return client.post(f"{API}/permutas/{permuta_id}/{nombre}", json=cuerpo or None, headers=cabeceras)


def proponer_juan_a_lucia(client, e):
    r = proponer(client, e.g_juan["id"], e.g_lucia["id"], e.juan_h)
    assert r.status_code == 201, r.text
    return r.json()


def guardias_del_rol(client, e):
    cuerpo = client.get(f"{API}/roles/{e.rol.id}", headers=e.jefa_central).json()
    return {a["id"]: a for a in cuerpo["asignaciones"]}

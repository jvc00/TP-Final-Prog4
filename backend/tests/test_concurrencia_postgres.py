"""Solo corre contra PostgreSQL (SQLite no bloquea filas).

Para probarlo: en tests/conftest.py cambiar
    os.environ["DATABASE_URL"] = "sqlite://"
por
    os.environ.setdefault("DATABASE_URL", "sqlite://")
y correr con la variable DATABASE_URL apuntando a una base de pruebas vacía:
    DATABASE_URL=postgresql+psycopg://usuario:clave@localhost:5432/relevo_test python -m pytest
"""

from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app

from .ayudas import API, escenario  # noqa: F401
from .ayudas_guardias import asignar, guardias  # noqa: F401
from .ayudas_permutas import accion, guardias_del_rol, permutas, proponer_juan_a_lucia, reloj_fijo  # noqa: F401

pytestmark = pytest.mark.skipif(
    settings.database_url.startswith("sqlite"), reason="necesita PostgreSQL (bloqueo de filas)"
)


def test_dos_aprobaciones_simultaneas_intercambian_una_sola_vez(client, permutas):
    permuta = proponer_juan_a_lucia(client, permutas)
    accion(client, permuta["id"], "aceptar", permutas.lucia_h)

    def aprobar(cabeceras):
        with TestClient(app) as otro_cliente:
            return accion(otro_cliente, permuta["id"], "aprobar", cabeceras)

    with ThreadPoolExecutor(max_workers=2) as pool:
        resultados = list(pool.map(aprobar, [permutas.jefa_central, permutas.admin]))

    assert sorted(r.status_code for r in resultados) == [200, 409]
    perdedora = next(r for r in resultados if r.status_code == 409)
    assert perdedora.json()["codigo"] == "ESTADO_INVALIDO"

    guardias = guardias_del_rol(client, permutas)
    assert guardias[permutas.g_juan["id"]]["personal_nombre"] == "Lucía Fernández"
    assert guardias[permutas.g_juan["id"]]["version"] == 2  # una sola vez
    assert guardias[permutas.g_lucia["id"]]["personal_nombre"] == "Juan Pérez"

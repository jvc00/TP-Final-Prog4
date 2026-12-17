from datetime import datetime

from app.models import Indisponibilidad, RolMensual

from .ayudas import API, escenario  # noqa: F401
from .ayudas_guardias import asignar, guardias  # noqa: F401
from .ayudas_permutas import (  # noqa: F401
    fijar_hoy,
    permutas,
    proponer,
    proponer_juan_a_lucia,
    reloj_fijo,
)


# --- guardias intercambiables ------------------------------------------------


def opciones(client, guardia_id, cabeceras, consulta=""):
    return client.get(f"{API}/asignaciones/{guardia_id}/intercambiables{consulta}", headers=cabeceras)


def dias(respuesta):
    return [o["inicio"][:10] for o in respuesta.json()]


def test_ofrece_guardias_del_mismo_puesto_ordenadas_por_fecha(client, permutas):
    asignar(client, permutas, permutas.lucia_c, permutas.dia, 15)
    asignar(client, permutas, permutas.carlos_c, permutas.dia, 13)  # enfermería: no es del mismo puesto
    r = opciones(client, permutas.g_juan["id"], permutas.juan_h)
    assert r.status_code == 200
    assert dias(r) == ["2027-01-12", "2027-01-15"]
    primera = r.json()[0]
    assert primera["personal_nombre"] == "Lucía Fernández" and primera["tipo_turno_nombre"] == "Día"
    assert primera["compatible"] is None and primera["motivos"] == []


def test_con_validar_marca_las_que_no_cumplen_las_reglas(client, permutas):
    asignar(client, permutas, permutas.juan_c, permutas.noche, 11)  # choca con el Día del 12
    asignar(client, permutas, permutas.lucia_c, permutas.dia, 15)
    r = opciones(client, permutas.g_juan["id"], permutas.juan_h, "?validar=true")
    por_dia = {o["inicio"][:10]: o for o in r.json()}
    assert por_dia["2027-01-12"]["compatible"] is False
    assert "Juan Pérez" in por_dia["2027-01-12"]["motivos"][0]
    assert por_dia["2027-01-15"]["compatible"] is True and por_dia["2027-01-15"]["motivos"] == []


def test_no_ofrece_guardias_que_ya_tienen_una_permuta_en_curso(client, permutas):
    otra_de_juan = asignar(client, permutas, permutas.juan_c, permutas.noche, 18).json()
    asignar(client, permutas, permutas.lucia_c, permutas.dia, 15)
    proponer_juan_a_lucia(client, permutas)  # usa el Día 10 de Juan y el Día 12 de Lucía
    r = opciones(client, otra_de_juan["id"], permutas.juan_h)
    assert dias(r) == ["2027-01-15"]


def test_solo_el_dueño_o_el_jefe_ven_las_opciones(client, permutas):
    assert opciones(client, permutas.g_juan["id"], permutas.lucia_h).status_code == 403
    assert opciones(client, permutas.g_juan["id"], permutas.jefa_central).status_code == 200
    assert opciones(client, permutas.g_juan["id"], permutas.jefa_pediatria).status_code == 403
    assert opciones(client, 9999, permutas.admin).status_code == 404


def test_no_hay_opciones_en_roles_no_publicados_ni_para_guardias_pasadas(
    client, guardias, session, token_de, monkeypatch
):
    from .ayudas import cabecera

    fijar_hoy(monkeypatch, datetime(2026, 12, 20))
    borrador = asignar(client, guardias, guardias.juan_c, guardias.dia, 10).json()
    r = opciones(client, borrador["id"], cabecera(token_de(guardias.juan.email)))
    assert r.status_code == 409 and r.json()["codigo"] == "ROL_NO_PUBLICADO"

    client.post(f"{API}/roles/{guardias.rol.id}/publicar", json={}, headers=guardias.jefa_central)
    fijar_hoy(monkeypatch, datetime(2027, 1, 11))
    r = opciones(client, borrador["id"], cabecera(token_de(guardias.juan.email)))
    assert r.status_code == 409 and r.json()["codigo"] == "GUARDIA_PASADA"


# --- candidatos --------------------------------------------------------------


def candidatos(client, e, fecha="2027-01-10", turno=None, cabeceras=None, **extra):
    turno = turno or e.dia
    consulta = f"?fecha={fecha}&tipo_turno_id={turno.id}"
    for clave, valor in extra.items():
        consulta += f"&{clave}={str(valor).lower()}"
    return client.get(f"{API}/roles/{e.rol.id}/candidatos{consulta}", headers=cabeceras or e.jefa_central)


def nombres(respuesta):
    return [c["nombre"] for c in respuesta.json()]


def test_ordena_por_equidad_de_horas(client, guardias):
    asignar(client, guardias, guardias.juan_c, guardias.dia, 5)
    asignar(client, guardias, guardias.juan_c, guardias.dia, 7)
    r = candidatos(client, guardias, puesto_id=guardias.medico.id)
    assert r.status_code == 200
    assert nombres(r) == ["Lucía Fernández", "Juan Pérez"]
    assert [(c["horas_mes"], c["guardias_mes"]) for c in r.json()] == [(0, 0), (24, 2)]
    assert all(c["apto"] for c in r.json())


def test_el_puesto_filtra_a_los_candidatos(client, guardias):
    assert nombres(candidatos(client, guardias, puesto_id=guardias.enfermeria.id)) == ["Carlos Díaz"]
    assert "Carlos Díaz" in nombres(candidatos(client, guardias))  # sin puesto: todos los que pueden


def test_no_incluye_a_quien_ya_tiene_esa_guardia_ni_a_los_inactivos(client, guardias, session):
    asignar(client, guardias, guardias.juan_c, guardias.dia, 10)
    guardias.carlos_c.activo = False
    session.add(guardias.carlos_c)
    session.commit()
    r = candidatos(client, guardias)
    assert "Juan Pérez" not in nombres(r) and "Carlos Díaz" not in nombres(r)
    assert "Lucía Fernández" in nombres(r)


def test_quien_violaria_una_regla_queda_afuera_salvo_que_se_pida(client, guardias, session):
    asignar(client, guardias, guardias.juan_c, guardias.noche, 9)  # termina el 10 a las 08:00
    session.add(Indisponibilidad(personal_id=guardias.lucia_c.id, desde=datetime(2027, 1, 10),
                                 hasta=datetime(2027, 1, 11), motivo="Licencia"))
    session.commit()
    assert nombres(candidatos(client, guardias, puesto_id=guardias.medico.id)) == []

    r = candidatos(client, guardias, puesto_id=guardias.medico.id, incluir_no_aptos=True)
    por_nombre = {c["nombre"]: c for c in r.json()}
    assert por_nombre["Juan Pérez"]["apto"] is False and "descanso" in por_nombre["Juan Pérez"]["motivos"][0]
    assert por_nombre["Lucía Fernández"]["apto"] is False
    assert "indisponibilidad" in por_nombre["Lucía Fernández"]["motivos"][0]


def test_los_aptos_van_antes_que_los_no_aptos(client, guardias):
    asignar(client, guardias, guardias.lucia_c, guardias.noche, 9)  # Lucía queda no apta (0 h antes)
    asignar(client, guardias, guardias.juan_c, guardias.dia, 5)
    r = candidatos(client, guardias, puesto_id=guardias.medico.id, incluir_no_aptos=True)
    assert [(c["nombre"], c["apto"]) for c in r.json()] == [("Juan Pérez", True), ("Lucía Fernández", False)]


def test_datos_invalidos_y_permisos(client, guardias):
    assert candidatos(client, guardias, fecha="2027-02-10").status_code == 422
    assert candidatos(client, guardias, puesto_id=guardias.pediatra.id).status_code == 422
    assert candidatos(client, guardias, cabeceras=guardias.jefa_pediatria).status_code == 403
    assert candidatos(client, guardias, cabeceras=guardias.admin).status_code == 200
    r = client.get(f"{API}/roles/{guardias.rol.id}/candidatos?fecha=2027-01-10&tipo_turno_id=9999",
                   headers=guardias.jefa_central)
    assert r.status_code == 422
    assert client.get(f"{API}/roles/{guardias.rol.id}/candidatos").status_code == 401

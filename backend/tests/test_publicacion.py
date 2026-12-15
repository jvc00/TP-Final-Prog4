from datetime import datetime

from sqlmodel import select

from app.models import Asignacion, Auditoria, CoberturaMinima

from .ayudas import API, cabecera, escenario  # noqa: F401
from .ayudas_guardias import asignar, guardias  # noqa: F401


def exigir(session, guardias, turno, puesto, cantidad):
    session.add(CoberturaMinima(tipo_turno_id=turno.id, puesto_id=puesto.id, cantidad=cantidad))
    session.commit()


def cobertura(client, e):
    return client.get(f"{API}/roles/{e.rol.id}/cobertura", headers=e.jefa_central).json()


def publicar(client, e, cabeceras=None, **datos):
    return client.post(f"{API}/roles/{e.rol.id}/publicar", json=datos, headers=cabeceras or e.jefa_central)


def cubrir_todo_el_mes(session, e, personal, turno):
    """Inserta una guardia por día sin pasar por la validación (solo para preparar el escenario)."""
    for dia in range(1, 32):
        session.add(Asignacion(
            rol_id=e.rol.id, personal_id=personal.id, tipo_turno_id=turno.id,
            inicio=datetime(2027, 1, dia, 8), fin=datetime(2027, 1, dia, 20),
        ))
    session.commit()


# --- cobertura ---------------------------------------------------------------


def test_sin_requisitos_de_cobertura_no_hay_celdas(client, guardias):
    cuerpo = cobertura(client, guardias)
    assert cuerpo["celdas"] == [] and cuerpo["completa"] is True


def test_semaforo_rojo_amarillo_y_verde(client, guardias, session):
    exigir(session, guardias, guardias.dia, guardias.medico, 2)
    inicial = cobertura(client, guardias)
    assert len(inicial["celdas"]) == 31
    assert {c["semaforo"] for c in inicial["celdas"]} == {"rojo"}
    assert inicial["completa"] is False and inicial["celdas_incompletas"] == 31

    asignar(client, guardias, guardias.juan_c, guardias.dia, 1)
    dia_1 = cobertura(client, guardias)["celdas"][0]
    assert (dia_1["fecha"], dia_1["semaforo"], dia_1["asignados"], dia_1["faltan"]) == ("2027-01-01", "amarillo", 1, 1)

    asignar(client, guardias, guardias.lucia_c, guardias.dia, 1)
    cuerpo = cobertura(client, guardias)
    assert cuerpo["celdas"][0]["semaforo"] == "verde"
    assert cuerpo["celdas_incompletas"] == 30


def test_solo_cuenta_el_personal_del_puesto_pedido(client, guardias, session):
    exigir(session, guardias, guardias.dia, guardias.medico, 1)
    asignar(client, guardias, guardias.carlos_c, guardias.dia, 1)  # enfermería, no médico
    assert cobertura(client, guardias)["celdas"][0]["semaforo"] == "rojo"


def test_los_turnos_inactivos_no_exigen_cobertura(client, guardias, session):
    exigir(session, guardias, guardias.dia, guardias.medico, 1)
    guardias.dia.activo = False
    session.add(guardias.dia)
    session.commit()
    assert cobertura(client, guardias)["celdas"] == []


def test_la_cobertura_solo_la_ve_el_jefe_del_servicio(client, guardias):
    r = client.get(f"{API}/roles/{guardias.rol.id}/cobertura", headers=guardias.jefa_pediatria)
    assert r.status_code == 403


# --- publicar ----------------------------------------------------------------


def test_publicar_sin_requisitos_de_cobertura(client, guardias):
    r = publicar(client, guardias)
    assert r.status_code == 200 and r.json()["estado"] == "publicado"


def test_publicar_con_cobertura_incompleta_da_422_con_el_detalle(client, guardias, session):
    exigir(session, guardias, guardias.dia, guardias.medico, 1)
    r = publicar(client, guardias)
    assert r.status_code == 422
    cuerpo = r.json()
    assert cuerpo["codigo"] == "COBERTURA_INCOMPLETA"
    assert len(cuerpo["infracciones"]) == 31
    assert cuerpo["infracciones"][0]["mensaje"] == "El 01/01 en Día faltan 1 de Médico"


def test_publicar_forzando_con_motivo_deja_auditoria(client, guardias, session):
    exigir(session, guardias, guardias.dia, guardias.medico, 1)
    r = publicar(client, guardias, forzar=True, motivo="Se completa durante la semana")
    assert r.status_code == 200 and r.json()["estado"] == "publicado"
    fila = session.exec(select(Auditoria).where(Auditoria.accion == "publicar_forzado")).one()
    assert fila.usuario_id == guardias.maria.id and fila.entidad_id == guardias.rol.id
    assert fila.motivo == "Se completa durante la semana"


def test_publicar_forzando_sin_motivo_da_422(client, guardias, session):
    exigir(session, guardias, guardias.dia, guardias.medico, 1)
    r = publicar(client, guardias, forzar=True)
    assert r.status_code == 422 and r.json()["codigo"] == "MOTIVO_OBLIGATORIO"
    assert client.get(f"{API}/roles/{guardias.rol.id}", headers=guardias.jefa_central).json()["estado"] == "borrador"


def test_publicar_con_la_cobertura_completa_no_necesita_forzar(client, guardias, session):
    exigir(session, guardias, guardias.dia, guardias.medico, 1)
    cubrir_todo_el_mes(session, guardias, guardias.juan_c, guardias.dia)
    assert cobertura(client, guardias)["completa"] is True
    assert publicar(client, guardias).status_code == 200


def test_no_se_publica_dos_veces(client, guardias):
    publicar(client, guardias)
    r = publicar(client, guardias)
    assert r.status_code == 409 and r.json()["codigo"] == "ESTADO_INVALIDO"


def test_el_administrador_puede_publicar(client, guardias):
    assert publicar(client, guardias, cabeceras=guardias.admin).status_code == 200


def test_el_personal_comun_y_otros_jefes_no_publican(client, guardias, token_de):
    suyas = cabecera(token_de(guardias.lucia.email))
    assert publicar(client, guardias, cabeceras=suyas).status_code == 403
    assert publicar(client, guardias, cabeceras=guardias.jefa_pediatria).status_code == 403


# --- cerrar ------------------------------------------------------------------


def test_un_borrador_no_se_cierra(client, guardias):
    r = client.post(f"{API}/roles/{guardias.rol.id}/cerrar", headers=guardias.jefa_central)
    assert r.status_code == 409 and r.json()["codigo"] == "ESTADO_INVALIDO"


def test_publicar_y_cerrar_vuelve_el_rol_inmutable(client, guardias):
    publicar(client, guardias)
    r = client.post(f"{API}/roles/{guardias.rol.id}/cerrar", headers=guardias.jefa_central)
    assert r.status_code == 200 and r.json()["estado"] == "cerrado"
    nueva = asignar(client, guardias, guardias.juan_c, guardias.dia, 10)
    assert nueva.status_code == 409 and nueva.json()["codigo"] == "ROL_CERRADO"
    assert publicar(client, guardias).status_code == 409


# --- mis guardias ------------------------------------------------------------


def mis_guardias(client, correo, token_de, consulta=""):
    return client.get(f"{API}/mis-guardias{consulta}", headers=cabecera(token_de(correo)))


def test_mis_guardias_no_muestra_un_borrador(client, guardias, token_de):
    asignar(client, guardias, guardias.juan_c, guardias.dia, 10)
    assert mis_guardias(client, guardias.juan.email, token_de).json() == []


def test_mis_guardias_muestra_solo_las_propias_del_rol_publicado(client, guardias, token_de):
    asignar(client, guardias, guardias.juan_c, guardias.noche, 12)
    asignar(client, guardias, guardias.juan_c, guardias.dia, 10)
    asignar(client, guardias, guardias.lucia_c, guardias.dia, 11)
    publicar(client, guardias)

    r = mis_guardias(client, guardias.juan.email, token_de)
    assert r.status_code == 200
    cuerpo = r.json()
    assert [g["inicio"] for g in cuerpo] == ["2027-01-10T08:00:00", "2027-01-12T20:00:00"]
    assert cuerpo[0]["servicio_nombre"] == "Guardia Central"
    assert cuerpo[0]["tipo_turno_nombre"] == "Día" and cuerpo[0]["rol_estado"] == "publicado"
    assert len(mis_guardias(client, guardias.lucia.email, token_de).json()) == 1


def test_mis_guardias_filtra_por_fechas(client, guardias, token_de):
    for dia in (5, 10, 20):
        asignar(client, guardias, guardias.juan_c, guardias.dia, dia)
    publicar(client, guardias)
    r = mis_guardias(client, guardias.juan.email, token_de, "?desde=2027-01-10&hasta=2027-01-20")
    assert [g["inicio"][:10] for g in r.json()] == ["2027-01-10", "2027-01-20"]


def test_mis_guardias_sin_token_da_401(client):
    assert client.get(f"{API}/mis-guardias").status_code == 401

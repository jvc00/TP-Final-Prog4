from datetime import datetime

from sqlmodel import select

from app.models import Auditoria, Indisponibilidad, Permuta, Personal, RolMensual

from .ayudas import API, cabecera, escenario  # noqa: F401
from .ayudas_guardias import asignar, guardias  # noqa: F401
from .ayudas_permutas import (  # noqa: F401
    accion,
    fijar_hoy,
    guardias_del_rol,
    permutas,
    proponer,
    proponer_juan_a_lucia,
    reloj_fijo,
)


def codigos(respuesta):
    return respuesta.json()["codigo"]


# --- proponer ----------------------------------------------------------------


def test_proponer_una_permuta(client, permutas):
    r = proponer(client, permutas.g_juan["id"], permutas.g_lucia["id"], permutas.juan_h)
    assert r.status_code == 201
    cuerpo = r.json()
    assert cuerpo["estado"] == "propuesta" and cuerpo["servicio_nombre"] == "Guardia Central"
    assert cuerpo["origen"]["personal_nombre"] == "Juan Pérez"
    assert cuerpo["destino"]["personal_nombre"] == "Lucía Fernández"
    assert cuerpo["origen"]["inicio"] == "2027-01-10T08:00:00"
    assert cuerpo["acciones"] == ["cancelar"]


def test_solo_se_propone_con_guardias_propias(client, permutas):
    r = proponer(client, permutas.g_juan["id"], permutas.g_lucia["id"], permutas.lucia_h)
    assert r.status_code == 403


def test_guardias_inexistentes_dan_404(client, permutas):
    assert proponer(client, 9999, permutas.g_lucia["id"], permutas.juan_h).status_code == 404


def test_debe_ser_el_mismo_puesto(client, permutas):
    de_carlos = asignar(client, permutas, permutas.carlos_c, permutas.dia, 13).json()
    r = proponer(client, permutas.g_juan["id"], de_carlos["id"], permutas.juan_h)
    assert r.status_code == 422 and "mismo puesto" in r.json()["mensaje"]


def test_debe_ser_el_mismo_servicio(client, permutas, session):
    from datetime import time

    from app.models import TipoTurno

    ajena = Personal(usuario_id=permutas.carlos.id, servicio_id=permutas.pediatria.id,
                     puesto_id=permutas.pediatra.id)
    turno = TipoTurno(servicio_id=permutas.pediatria.id, nombre="Día", hora_inicio=time(8), hora_fin=time(20))
    rol = RolMensual(servicio_id=permutas.pediatria.id, anio=2027, mes=1, estado="publicado")
    session.add_all([ajena, turno, rol])
    session.commit()
    for objeto in (ajena, turno, rol):
        session.refresh(objeto)
    de_pediatria = asignar(client, permutas, ajena, turno, 13, rol=rol, cabeceras=permutas.jefa_pediatria).json()
    r = proponer(client, permutas.g_juan["id"], de_pediatria["id"], permutas.juan_h)
    assert r.status_code == 422


def test_las_dos_guardias_no_pueden_ser_de_la_misma_persona(client, permutas):
    otra = asignar(client, permutas, permutas.juan_c, permutas.dia, 20).json()
    assert proponer(client, permutas.g_juan["id"], otra["id"], permutas.juan_h).status_code == 422


def test_no_se_permutan_guardias_que_empiezan_a_la_vez(client, permutas):
    lucia_mismo_dia = asignar(client, permutas, permutas.lucia_c, permutas.dia, 10).json()
    r = proponer(client, permutas.g_juan["id"], lucia_mismo_dia["id"], permutas.juan_h)
    assert r.status_code == 422


def test_el_rol_debe_estar_publicado(client, permutas, session):
    febrero = RolMensual(servicio_id=permutas.central.id, anio=2027, mes=2)
    session.add(febrero)
    session.commit()
    session.refresh(febrero)
    borrador = asignar(client, permutas, permutas.lucia_c, permutas.dia, "2027-02-10", rol=febrero).json()
    r = proponer(client, permutas.g_juan["id"], borrador["id"], permutas.juan_h)
    assert r.status_code == 409 and codigos(r) == "ROL_NO_PUBLICADO"


def test_un_rol_cerrado_no_admite_permutas(client, permutas):
    client.post(f"{API}/roles/{permutas.rol.id}/cerrar", headers=permutas.jefa_central)
    r = proponer(client, permutas.g_juan["id"], permutas.g_lucia["id"], permutas.juan_h)
    assert r.status_code == 409 and codigos(r) == "ROL_CERRADO"


def test_no_se_permutan_guardias_pasadas(client, permutas, monkeypatch):
    fijar_hoy(monkeypatch, datetime(2027, 1, 11))
    r = proponer(client, permutas.g_juan["id"], permutas.g_lucia["id"], permutas.juan_h)
    assert r.status_code == 409 and codigos(r) == "GUARDIA_PASADA"


def test_no_se_repite_una_permuta_en_curso(client, permutas):
    proponer_juan_a_lucia(client, permutas)
    r = proponer(client, permutas.g_lucia["id"], permutas.g_juan["id"], permutas.lucia_h)
    assert r.status_code == 409 and codigos(r) == "PERMUTA_EN_CURSO"


def test_si_el_resultado_viola_reglas_no_se_crea(client, permutas, session):
    asignar(client, permutas, permutas.juan_c, permutas.noche, 11)  # termina el 12 a las 08:00
    r = proponer(client, permutas.g_juan["id"], permutas.g_lucia["id"], permutas.juan_h)
    assert r.status_code == 422 and codigos(r) == "REGLAS"
    infraccion = r.json()["infracciones"][0]
    assert infraccion["regla"] == "DESCANSO_MINIMO" and "Juan Pérez" in infraccion["mensaje"]
    assert session.exec(select(Permuta)).all() == []


def test_se_validan_las_dos_personas_y_la_indisponibilidad_da_409(client, permutas, session):
    session.add(Indisponibilidad(personal_id=permutas.lucia_c.id, desde=datetime(2027, 1, 10),
                                 hasta=datetime(2027, 1, 11), motivo="Licencia"))
    session.commit()
    r = proponer(client, permutas.g_juan["id"], permutas.g_lucia["id"], permutas.juan_h)
    assert r.status_code == 409 and codigos(r) == "INDISPONIBLE"
    assert "Lucía Fernández" in r.json()["infracciones"][0]["mensaje"]


# --- aceptar -----------------------------------------------------------------


def test_el_destinatario_acepta(client, permutas):
    permuta = proponer_juan_a_lucia(client, permutas)
    r = accion(client, permuta["id"], "aceptar", permutas.lucia_h)
    assert r.status_code == 200 and r.json()["estado"] == "aceptada"
    assert r.json()["acciones"] == []  # a Lucía ya no le queda nada por hacer


def test_solo_el_destinatario_acepta(client, permutas):
    permuta = proponer_juan_a_lucia(client, permutas)
    for cabeceras in (permutas.juan_h, permutas.jefa_central, permutas.carlos_h):
        assert accion(client, permuta["id"], "aceptar", cabeceras).status_code == 403


def test_no_se_acepta_dos_veces(client, permutas):
    permuta = proponer_juan_a_lucia(client, permutas)
    accion(client, permuta["id"], "aceptar", permutas.lucia_h)
    r = accion(client, permuta["id"], "aceptar", permutas.lucia_h)
    assert r.status_code == 409 and codigos(r) == "ESTADO_INVALIDO"


def test_al_aceptar_se_vuelve_a_validar(client, permutas):
    permuta = proponer_juan_a_lucia(client, permutas)
    # mientras tanto, Lucía recibe una guardia que termina justo cuando empezaría la de Juan
    asignar(client, permutas, permutas.lucia_c, permutas.noche, 9)
    r = accion(client, permuta["id"], "aceptar", permutas.lucia_h)
    assert r.status_code == 422 and codigos(r) == "REGLAS"
    assert "Lucía Fernández" in r.json()["infracciones"][0]["mensaje"]
    pendiente = client.get(f"{API}/permutas", headers=permutas.juan_h).json()[0]
    assert pendiente["estado"] == "propuesta"


# --- aprobar -----------------------------------------------------------------


def aceptada(client, e):
    permuta = proponer_juan_a_lucia(client, e)
    accion(client, permuta["id"], "aceptar", e.lucia_h)
    return permuta


def test_el_jefe_aprueba_y_se_intercambian_las_guardias(client, permutas, session):
    permuta = aceptada(client, permutas)
    r = accion(client, permuta["id"], "aprobar", permutas.jefa_central)
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["estado"] == "ejecutada" and cuerpo["resuelta_por_nombre"] == "María Gómez"
    # el origen sigue figurando como la guardia que entregó Juan, aunque ahora sea de Lucía
    assert cuerpo["origen"]["personal_nombre"] == "Juan Pérez"

    guardias = guardias_del_rol(client, permutas)
    assert guardias[permutas.g_juan["id"]]["personal_nombre"] == "Lucía Fernández"
    assert guardias[permutas.g_lucia["id"]]["personal_nombre"] == "Juan Pérez"
    assert guardias[permutas.g_juan["id"]]["version"] == 2

    fila = session.exec(select(Auditoria).where(Auditoria.accion == "aprobar_permuta")).one()
    assert fila.usuario_id == permutas.maria.id and fila.entidad_id == permuta["id"]


def test_despues_de_ejecutada_las_guardias_nuevas_se_ven_en_mis_guardias(client, permutas):
    permuta = aceptada(client, permutas)
    accion(client, permuta["id"], "aprobar", permutas.jefa_central)
    fechas = [g["inicio"][:10] for g in client.get(f"{API}/mis-guardias", headers=permutas.juan_h).json()]
    assert fechas == ["2027-01-12"]


def test_no_se_aprueba_lo_que_no_fue_aceptado(client, permutas):
    permuta = proponer_juan_a_lucia(client, permutas)
    r = accion(client, permuta["id"], "aprobar", permutas.jefa_central)
    assert r.status_code == 409 and codigos(r) == "ESTADO_INVALIDO"


def test_solo_aprueba_el_jefe_del_servicio_o_el_admin(client, permutas):
    permuta = aceptada(client, permutas)
    for cabeceras in (permutas.juan_h, permutas.lucia_h, permutas.jefa_pediatria):
        assert accion(client, permuta["id"], "aprobar", cabeceras).status_code == 403
    assert accion(client, permuta["id"], "aprobar", permutas.admin).status_code == 200


def test_nadie_aprueba_su_propia_permuta(client, permutas, session):
    maria_c = session.exec(select(Personal).where(Personal.usuario_id == permutas.maria.id)).one()
    maria_c.puesto_id = permutas.medico.id  # la jefa también hace guardias de médica
    session.add(maria_c)
    session.commit()
    de_maria = asignar(client, permutas, maria_c, permutas.dia, 14).json()
    r = proponer(client, de_maria["id"], permutas.g_lucia["id"], permutas.jefa_central)
    assert r.status_code == 201
    accion(client, r.json()["id"], "aceptar", permutas.lucia_h)

    assert accion(client, r.json()["id"], "aprobar", permutas.jefa_central).status_code == 403
    assert accion(client, r.json()["id"], "aprobar", permutas.admin).status_code == 200


def test_al_aprobar_se_vuelve_a_validar_y_no_se_intercambia_nada(client, permutas):
    permuta = aceptada(client, permutas)
    asignar(client, permutas, permutas.lucia_c, permutas.noche, 9)
    r = accion(client, permuta["id"], "aprobar", permutas.jefa_central)
    assert r.status_code == 422 and codigos(r) == "REGLAS"
    guardias = guardias_del_rol(client, permutas)
    assert guardias[permutas.g_juan["id"]]["personal_nombre"] == "Juan Pérez"
    assert client.get(f"{API}/permutas?estado=aceptada", headers=permutas.admin).json()[0]["id"] == permuta["id"]


def test_si_el_rol_se_cierra_no_se_puede_aprobar(client, permutas):
    permuta = aceptada(client, permutas)
    client.post(f"{API}/roles/{permutas.rol.id}/cerrar", headers=permutas.jefa_central)
    r = accion(client, permuta["id"], "aprobar", permutas.jefa_central)
    assert r.status_code == 409 and codigos(r) == "ROL_CERRADO"


# --- rechazar y cancelar -----------------------------------------------------


def test_el_destinatario_rechaza_con_motivo(client, permutas):
    permuta = proponer_juan_a_lucia(client, permutas)
    r = accion(client, permuta["id"], "rechazar", permutas.lucia_h, motivo="  No puedo ese día ")
    assert r.status_code == 200
    assert r.json()["estado"] == "rechazada" and r.json()["motivo_resolucion"] == "No puedo ese día"
    assert r.json()["resuelta_por_nombre"] == "Lucía Fernández"


def test_el_jefe_rechaza_una_permuta_aceptada_y_queda_auditado(client, permutas, session):
    permuta = aceptada(client, permutas)
    r = accion(client, permuta["id"], "rechazar", permutas.jefa_central, motivo="Falta cobertura")
    assert r.status_code == 200 and r.json()["estado"] == "rechazada"
    fila = session.exec(select(Auditoria).where(Auditoria.accion == "rechazar_permuta")).one()
    assert fila.motivo == "Falta cobertura"
    guardias = guardias_del_rol(client, permutas)
    assert guardias[permutas.g_juan["id"]]["personal_nombre"] == "Juan Pérez"


def test_quien_propuso_no_rechaza_la_suya_y_los_ajenos_tampoco(client, permutas):
    permuta = proponer_juan_a_lucia(client, permutas)
    for cabeceras in (permutas.juan_h, permutas.carlos_h, permutas.jefa_pediatria):
        assert accion(client, permuta["id"], "rechazar", cabeceras).status_code == 403


def test_el_destinatario_no_rechaza_una_ya_aceptada(client, permutas):
    permuta = aceptada(client, permutas)
    assert accion(client, permuta["id"], "rechazar", permutas.lucia_h).status_code == 403


def test_quien_propuso_cancela_y_puede_volver_a_proponer(client, permutas):
    permuta = proponer_juan_a_lucia(client, permutas)
    r = accion(client, permuta["id"], "cancelar", permutas.juan_h)
    assert r.status_code == 200 and r.json()["estado"] == "cancelada"
    assert proponer(client, permutas.g_juan["id"], permutas.g_lucia["id"], permutas.juan_h).status_code == 201


def test_se_puede_cancelar_una_ya_aceptada(client, permutas):
    permuta = aceptada(client, permutas)
    assert accion(client, permuta["id"], "cancelar", permutas.juan_h).json()["estado"] == "cancelada"


def test_solo_quien_propuso_cancela(client, permutas):
    permuta = proponer_juan_a_lucia(client, permutas)
    for cabeceras in (permutas.lucia_h, permutas.jefa_central):
        assert accion(client, permuta["id"], "cancelar", cabeceras).status_code == 403


def test_una_permuta_resuelta_no_admite_mas_acciones(client, permutas):
    permuta = aceptada(client, permutas)
    accion(client, permuta["id"], "aprobar", permutas.jefa_central)
    assert accion(client, permuta["id"], "cancelar", permutas.juan_h).status_code == 409
    assert accion(client, permuta["id"], "rechazar", permutas.jefa_central).status_code == 409


def test_permuta_inexistente_da_404(client, permutas):
    assert accion(client, 9999, "aceptar", permutas.lucia_h).status_code == 404


# --- bandeja -----------------------------------------------------------------


def test_cada_uno_ve_sus_permutas_con_las_acciones_que_le_tocan(client, permutas):
    proponer_juan_a_lucia(client, permutas)

    def ver(cabeceras):
        return client.get(f"{API}/permutas", headers=cabeceras).json()

    assert [p["acciones"] for p in ver(permutas.juan_h)] == [["cancelar"]]
    assert [p["acciones"] for p in ver(permutas.lucia_h)] == [["aceptar", "rechazar"]]
    assert [p["acciones"] for p in ver(permutas.jefa_central)] == [["rechazar"]]
    assert ver(permutas.carlos_h) == []
    assert ver(permutas.jefa_pediatria) == []
    assert len(ver(permutas.admin)) == 1


def test_el_jefe_ve_que_puede_aprobar_una_aceptada(client, permutas):
    aceptada(client, permutas)
    de_la_jefa = client.get(f"{API}/permutas", headers=permutas.jefa_central).json()[0]
    assert de_la_jefa["acciones"] == ["aprobar", "rechazar"]


def test_filtrar_la_bandeja_por_estado(client, permutas):
    permuta = proponer_juan_a_lucia(client, permutas)
    accion(client, permuta["id"], "cancelar", permutas.juan_h)
    assert client.get(f"{API}/permutas?estado=propuesta", headers=permutas.admin).json() == []
    assert len(client.get(f"{API}/permutas?estado=cancelada", headers=permutas.admin).json()) == 1


def test_sin_token_da_401(client):
    assert client.get(f"{API}/permutas").status_code == 401
    assert client.post(f"{API}/permutas", json={}).status_code == 401

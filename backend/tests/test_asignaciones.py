from datetime import datetime, time

from sqlmodel import select

from app.models import (
    Asignacion,
    Auditoria,
    Indisponibilidad,
    Permuta,
    Personal,
    ReglaServicio,
    RolMensual,
    TipoTurno,
)

from .ayudas import API, cabecera, escenario  # noqa: F401
from .ayudas_guardias import asignar, guardias  # noqa: F401


def regla_infractora(respuesta):
    return [i["regla"] for i in respuesta.json()["infracciones"]]


# --- datos básicos -----------------------------------------------------------


def test_asignar_una_guardia_nocturna_calcula_inicio_y_fin(client, guardias):
    r = asignar(client, guardias, guardias.juan_c, guardias.noche, 15)
    assert r.status_code == 201
    cuerpo = r.json()
    assert cuerpo["inicio"] == "2027-01-15T20:00:00"
    assert cuerpo["fin"] == "2027-01-16T08:00:00"
    assert cuerpo["personal_nombre"] == "Juan Pérez"
    assert cuerpo["forzada"] is False and cuerpo["version"] == 1


def test_la_fecha_debe_ser_del_mes_del_rol(client, guardias):
    r = asignar(client, guardias, guardias.juan_c, guardias.dia, "2027-02-01")
    assert r.status_code == 422
    assert r.json()["codigo"] == "DATOS_INVALIDOS"


def test_la_persona_debe_ser_del_servicio(client, guardias, session):
    ajena = Personal(usuario_id=guardias.juan.id, servicio_id=guardias.pediatria.id,
                     puesto_id=guardias.pediatra.id)
    session.add(ajena)
    session.commit()
    session.refresh(ajena)
    assert asignar(client, guardias, ajena, guardias.dia, 10).status_code == 422


def test_el_turno_debe_ser_del_servicio(client, guardias, session):
    ajeno = TipoTurno(servicio_id=guardias.pediatria.id, nombre="Guardia", hora_inicio=time(8),
                      hora_fin=time(20))
    session.add(ajeno)
    session.commit()
    session.refresh(ajeno)
    assert asignar(client, guardias, guardias.juan_c, ajeno, 10).status_code == 422


def test_persona_o_turno_inactivos_dan_409(client, guardias, session):
    guardias.dia.activo = False
    session.add(guardias.dia)
    session.commit()
    r = asignar(client, guardias, guardias.juan_c, guardias.dia, 10)
    assert r.status_code == 409 and r.json()["codigo"] == "TURNO_INACTIVO"

    guardias.juan_c.activo = False
    session.add(guardias.juan_c)
    session.commit()
    r = asignar(client, guardias, guardias.juan_c, guardias.noche, 10)
    assert r.status_code == 409 and r.json()["codigo"] == "PERSONAL_INACTIVO"


def test_no_se_repite_la_misma_guardia(client, guardias):
    asignar(client, guardias, guardias.juan_c, guardias.dia, 10)
    r = asignar(client, guardias, guardias.juan_c, guardias.dia, 10)
    assert r.status_code == 409
    assert r.json()["codigo"] == "DUPLICADO"


# --- reglas ------------------------------------------------------------------


def test_descanso_insuficiente_da_422_con_el_detalle(client, guardias):
    primera = asignar(client, guardias, guardias.juan_c, guardias.noche, 15).json()
    r = asignar(client, guardias, guardias.juan_c, guardias.dia, 16)  # sale 08:00 y entra 08:00
    assert r.status_code == 422
    cuerpo = r.json()
    assert cuerpo["codigo"] == "REGLAS"
    infraccion = cuerpo["infracciones"][0]
    assert infraccion["regla"] == "DESCANSO_MINIMO"
    assert infraccion["asignacion_conflicto_id"] == primera["id"]
    assert "Juan Pérez" in infraccion["mensaje"]
    # no se creó nada
    assert len(session_asignaciones(client, guardias)) == 1


def session_asignaciones(client, e):
    return client.get(f"{API}/roles/{e.rol.id}", headers=e.jefa_central).json()["asignaciones"]


def test_descanso_justo_es_valido(client, guardias):
    asignar(client, guardias, guardias.juan_c, guardias.noche, 15)  # termina 16 a las 08:00
    r = asignar(client, guardias, guardias.juan_c, guardias.noche, 16)  # empieza 20:00: 12 h
    assert r.status_code == 201


def test_descanso_entre_el_fin_de_un_mes_y_el_inicio_del_siguiente(client, guardias, session):
    febrero = RolMensual(servicio_id=guardias.central.id, anio=2027, mes=2)
    session.add(febrero)
    session.commit()
    session.refresh(febrero)

    assert asignar(client, guardias, guardias.juan_c, guardias.noche, 31).status_code == 201
    r = asignar(client, guardias, guardias.juan_c, guardias.dia, "2027-02-01", rol=febrero)
    assert r.status_code == 422 and regla_infractora(r) == ["DESCANSO_MINIMO"]
    r = asignar(client, guardias, guardias.juan_c, guardias.noche, "2027-02-01", rol=febrero)
    assert r.status_code == 201


def test_tope_mensual(client, guardias, session):
    session.add(ReglaServicio(servicio_id=guardias.central.id, tope_horas_mensuales=20))
    session.commit()
    assert asignar(client, guardias, guardias.juan_c, guardias.dia, 1).status_code == 201
    r = asignar(client, guardias, guardias.juan_c, guardias.dia, 3)  # 12 + 12 = 24 h
    assert r.status_code == 422 and regla_infractora(r) == ["TOPE_MENSUAL"]


def test_maximo_de_guardias_consecutivas(client, guardias):
    for dia in (1, 2, 3):
        assert asignar(client, guardias, guardias.juan_c, guardias.dia, dia).status_code == 201
    r = asignar(client, guardias, guardias.juan_c, guardias.dia, 4)
    assert r.status_code == 422 and regla_infractora(r) == ["MAX_CONSECUTIVAS"]
    assert asignar(client, guardias, guardias.juan_c, guardias.dia, 5).status_code == 201


def test_indisponibilidad_da_409_y_no_se_puede_forzar(client, guardias, session):
    session.add(Indisponibilidad(personal_id=guardias.juan_c.id, desde=datetime(2027, 1, 10),
                                 hasta=datetime(2027, 1, 20), motivo="Licencia por vacaciones"))
    session.commit()
    r = asignar(client, guardias, guardias.juan_c, guardias.dia, 15)
    assert r.status_code == 409
    assert r.json()["codigo"] == "INDISPONIBLE"
    assert "Licencia por vacaciones" in r.json()["infracciones"][0]["mensaje"]
    forzado = asignar(client, guardias, guardias.juan_c, guardias.dia, 15, forzar=True,
                      motivo="Necesidad del servicio")
    assert forzado.status_code == 409


def test_una_persona_en_dos_servicios_se_valida_con_todas_sus_guardias(
    client, guardias, session
):
    juan_ped = Personal(usuario_id=guardias.juan.id, servicio_id=guardias.pediatria.id,
                        puesto_id=guardias.pediatra.id)
    turno_ped = TipoTurno(servicio_id=guardias.pediatria.id, nombre="Noche", hora_inicio=time(20),
                          hora_fin=time(8))
    rol_ped = RolMensual(servicio_id=guardias.pediatria.id, anio=2027, mes=1)
    session.add_all([juan_ped, turno_ped, rol_ped])
    session.commit()
    for objeto in (juan_ped, turno_ped, rol_ped):
        session.refresh(objeto)

    ok = asignar(client, guardias, juan_ped, turno_ped, 15, rol=rol_ped,
                 cabeceras=guardias.jefa_pediatria)
    assert ok.status_code == 201
    r = asignar(client, guardias, guardias.juan_c, guardias.dia, 16)
    assert r.status_code == 422 and regla_infractora(r) == ["DESCANSO_MINIMO"]


def test_la_indisponibilidad_cargada_en_otro_servicio_tambien_cuenta(client, guardias, session):
    juan_ped = Personal(usuario_id=guardias.juan.id, servicio_id=guardias.pediatria.id,
                        puesto_id=guardias.pediatra.id)
    session.add(juan_ped)
    session.commit()
    session.refresh(juan_ped)
    session.add(Indisponibilidad(personal_id=juan_ped.id, desde=datetime(2027, 1, 1),
                                 hasta=datetime(2027, 1, 31), motivo="Licencia"))
    session.commit()
    assert asignar(client, guardias, guardias.juan_c, guardias.dia, 15).status_code == 409


# --- forzar ------------------------------------------------------------------


def preparar_conflicto(client, guardias):
    return asignar(client, guardias, guardias.juan_c, guardias.noche, 15).json()


def test_forzar_con_motivo_crea_la_guardia_y_deja_auditoria(client, guardias, session):
    preparar_conflicto(client, guardias)
    r = asignar(client, guardias, guardias.juan_c, guardias.dia, 16, forzar=True,
                motivo="  Falta de personal por gripe  ")
    assert r.status_code == 201
    assert r.json()["forzada"] is True
    assert r.json()["motivo_forzado"] == "Falta de personal por gripe"

    filas = session.exec(select(Auditoria).where(Auditoria.accion == "forzar_asignacion")).all()
    assert len(filas) == 1
    assert filas[0].usuario_id == guardias.maria.id
    assert filas[0].servicio_id == guardias.central.id
    assert filas[0].entidad_id == r.json()["id"]
    assert filas[0].motivo == "Falta de personal por gripe"


def test_forzar_sin_motivo_da_422_y_no_crea_nada(client, guardias):
    preparar_conflicto(client, guardias)
    for motivo in (None, "   "):
        r = asignar(client, guardias, guardias.juan_c, guardias.dia, 16, forzar=True, motivo=motivo)
        assert r.status_code == 422
        assert r.json()["codigo"] == "MOTIVO_OBLIGATORIO"
    assert len(session_asignaciones(client, guardias)) == 1


def test_forzar_cuando_no_hay_infracciones_no_marca_la_guardia(client, guardias, session):
    r = asignar(client, guardias, guardias.juan_c, guardias.dia, 10, forzar=True, motivo="Por las dudas")
    assert r.status_code == 201
    assert r.json()["forzada"] is False and r.json()["motivo_forzado"] is None
    assert session.exec(select(Auditoria)).all() == []


def test_una_guardia_forzada_no_bloquea_las_siguientes_validas(client, guardias):
    preparar_conflicto(client, guardias)
    asignar(client, guardias, guardias.juan_c, guardias.dia, 16, forzar=True, motivo="Urgencia")
    assert asignar(client, guardias, guardias.juan_c, guardias.dia, 25).status_code == 201


# --- estados del rol y auditoría ---------------------------------------------


def test_un_rol_cerrado_no_se_modifica(client, guardias, session):
    guardias.rol.estado = "cerrado"
    session.add(guardias.rol)
    session.commit()
    r = asignar(client, guardias, guardias.juan_c, guardias.dia, 10)
    assert r.status_code == 409 and r.json()["codigo"] == "ROL_CERRADO"


def test_modificar_un_rol_publicado_queda_auditado(client, guardias, session):
    guardias.rol.estado = "publicado"
    session.add(guardias.rol)
    session.commit()
    creada = asignar(client, guardias, guardias.juan_c, guardias.dia, 10).json()
    quitar = client.delete(f"{API}/asignaciones/{creada['id']}", headers=guardias.jefa_central)
    assert quitar.status_code == 204
    acciones = [a.accion for a in session.exec(select(Auditoria).order_by(Auditoria.id)).all()]
    assert acciones == ["modificar_post_publicacion", "modificar_post_publicacion"]


def test_modificar_un_borrador_no_deja_auditoria(client, guardias, session):
    creada = asignar(client, guardias, guardias.juan_c, guardias.dia, 10).json()
    client.delete(f"{API}/asignaciones/{creada['id']}", headers=guardias.jefa_central)
    assert session.exec(select(Auditoria)).all() == []


# --- permisos y quitar -------------------------------------------------------


def test_el_personal_comun_no_asigna(client, guardias, token_de):
    suyas = cabecera(token_de(guardias.lucia.email))
    r = asignar(client, guardias, guardias.juan_c, guardias.dia, 10, cabeceras=suyas)
    assert r.status_code == 403


def test_otro_jefe_no_asigna_ni_quita(client, guardias):
    r = asignar(client, guardias, guardias.juan_c, guardias.dia, 10, cabeceras=guardias.jefa_pediatria)
    assert r.status_code == 403
    creada = asignar(client, guardias, guardias.juan_c, guardias.dia, 10).json()
    quitar = client.delete(f"{API}/asignaciones/{creada['id']}", headers=guardias.jefa_pediatria)
    assert quitar.status_code == 403


def test_sin_token_da_401(client, guardias):
    r = client.post(f"{API}/roles/{guardias.rol.id}/asignaciones", json={})
    assert r.status_code == 401


def test_el_administrador_tambien_puede_asignar(client, guardias):
    r = asignar(client, guardias, guardias.juan_c, guardias.dia, 10, cabeceras=guardias.admin)
    assert r.status_code == 201


def test_rol_inexistente_da_404(client, guardias):
    r = client.post(f"{API}/roles/9999/asignaciones", json={"personal_id": 1, "tipo_turno_id": 1,
                    "fecha": "2027-01-01"}, headers=guardias.admin)
    assert r.status_code == 404


def test_quitar_una_guardia(client, guardias):
    creada = asignar(client, guardias, guardias.juan_c, guardias.dia, 10).json()
    assert client.delete(f"{API}/asignaciones/{creada['id']}", headers=guardias.jefa_central).status_code == 204
    assert session_asignaciones(client, guardias) == []
    assert client.delete(f"{API}/asignaciones/{creada['id']}", headers=guardias.jefa_central).status_code == 404


def test_quitar_en_un_rol_cerrado_da_409(client, guardias, session):
    creada = asignar(client, guardias, guardias.juan_c, guardias.dia, 10).json()
    guardias.rol.estado = "cerrado"
    session.add(guardias.rol)
    session.commit()
    r = client.delete(f"{API}/asignaciones/{creada['id']}", headers=guardias.jefa_central)
    assert r.status_code == 409 and r.json()["codigo"] == "ROL_CERRADO"


def test_no_se_quita_una_guardia_con_permutas(client, guardias, session):
    a = asignar(client, guardias, guardias.juan_c, guardias.dia, 10).json()
    b = asignar(client, guardias, guardias.lucia_c, guardias.dia, 10).json()
    session.add(Permuta(asignacion_origen_id=a["id"], asignacion_destino_id=b["id"],
                        personal_origen_id=guardias.juan_c.id, personal_destino_id=guardias.lucia_c.id))
    session.commit()
    r = client.delete(f"{API}/asignaciones/{a['id']}", headers=guardias.jefa_central)
    assert r.status_code == 409 and r.json()["codigo"] == "CON_PERMUTA"
    assert session.exec(select(Asignacion).where(Asignacion.id == a["id"])).first() is not None

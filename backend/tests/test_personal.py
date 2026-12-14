from .ayudas import API, cabecera, escenario  # noqa: F401


def agregar(client, escenario, cabeceras=None, servicio=None, **datos):
    servicio = servicio or escenario.central
    return client.post(
        f"{API}/servicios/{servicio.id}/personal",
        json=datos,
        headers=cabeceras or escenario.jefa_central,
    )


def test_jefe_agrega_personal_por_email(client, escenario):
    r = agregar(client, escenario, email=" Juan.Perez@Relevo.test ", puesto_id=escenario.medico.id)
    assert r.status_code == 201
    cuerpo = r.json()
    assert cuerpo["nombre"] == "Juan Pérez"
    assert cuerpo["email"] == "juan.perez@relevo.test"
    assert cuerpo["puesto_nombre"] == "Médico"
    assert cuerpo["rol"] == "personal" and cuerpo["activo"] is True


def test_jefe_agrega_personal_por_usuario_id(client, escenario):
    r = agregar(client, escenario, usuario_id=escenario.juan.id, puesto_id=escenario.enfermeria.id)
    assert r.status_code == 201


def test_hay_que_indicar_usuario_id_o_email_pero_no_ambos(client, escenario):
    ninguno = agregar(client, escenario, puesto_id=escenario.medico.id)
    ambos = agregar(
        client, escenario, usuario_id=escenario.juan.id, email="juan.perez@relevo.test",
        puesto_id=escenario.medico.id,
    )
    for r in (ninguno, ambos):
        assert r.status_code == 422
        assert r.json()["codigo"] == "DATOS_INVALIDOS"


def test_usuario_inexistente_da_404(client, escenario):
    r = agregar(client, escenario, email="nadie@relevo.test", puesto_id=escenario.medico.id)
    assert r.status_code == 404


def test_usuario_inactivo_da_409(client, escenario):
    client.patch(
        f"{API}/usuarios/{escenario.juan.id}", json={"activo": False}, headers=escenario.admin
    )
    r = agregar(client, escenario, usuario_id=escenario.juan.id, puesto_id=escenario.medico.id)
    assert r.status_code == 409
    assert r.json()["codigo"] == "USUARIO_INACTIVO"


def test_el_puesto_debe_ser_del_servicio(client, escenario):
    r = agregar(client, escenario, usuario_id=escenario.juan.id, puesto_id=escenario.pediatra.id)
    assert r.status_code == 422


def test_el_personal_necesita_puesto_pero_el_jefe_no(client, escenario):
    sin_puesto = agregar(client, escenario, usuario_id=escenario.juan.id)
    assert sin_puesto.status_code == 422
    jefe = agregar(client, escenario, usuario_id=escenario.juan.id, rol="jefe")
    assert jefe.status_code == 201
    assert jefe.json()["puesto_id"] is None


def test_no_se_puede_cargar_dos_veces_a_la_misma_persona(client, escenario):
    agregar(client, escenario, usuario_id=escenario.juan.id, puesto_id=escenario.medico.id)
    r = agregar(client, escenario, usuario_id=escenario.juan.id, puesto_id=escenario.enfermeria.id)
    assert r.status_code == 409
    assert r.json()["codigo"] == "DUPLICADO"


def test_la_misma_persona_puede_estar_en_dos_servicios(client, escenario):
    agregar(client, escenario, usuario_id=escenario.juan.id, puesto_id=escenario.medico.id)
    r = agregar(
        client, escenario, cabeceras=escenario.jefa_pediatria, servicio=escenario.pediatria,
        usuario_id=escenario.juan.id, puesto_id=escenario.pediatra.id,
    )
    assert r.status_code == 201


def test_un_jefe_no_agrega_personal_a_otro_servicio(client, escenario):
    r = agregar(
        client, escenario, servicio=escenario.pediatria,
        usuario_id=escenario.juan.id, puesto_id=escenario.pediatra.id,
    )
    assert r.status_code == 403


def test_el_personal_comun_no_puede_gestionar_ni_listar(
    client, escenario, crear_usuario, asignar_personal, token_de
):
    lucia = crear_usuario("lucia.fernandez@relevo.test", "Lucía Fernández")
    asignar_personal(lucia, escenario.central, rol="personal")
    suyas = cabecera(token_de(lucia.email))
    url = f"{API}/servicios/{escenario.central.id}/personal"
    assert client.get(url, headers=suyas).status_code == 403
    r = client.post(url, json={"usuario_id": escenario.juan.id, "puesto_id": escenario.medico.id}, headers=suyas)
    assert r.status_code == 403


def test_listar_con_filtros(client, escenario):
    agregar(client, escenario, usuario_id=escenario.juan.id, puesto_id=escenario.medico.id)
    url = f"{API}/servicios/{escenario.central.id}/personal"
    todos = client.get(url, headers=escenario.jefa_central).json()
    assert {p["nombre"] for p in todos} == {"María Gómez", "Juan Pérez"}
    jefes = client.get(f"{url}?rol=jefe", headers=escenario.jefa_central).json()
    assert [p["nombre"] for p in jefes] == ["María Gómez"]
    medicos = client.get(f"{url}?puesto_id={escenario.medico.id}", headers=escenario.jefa_central).json()
    assert [p["nombre"] for p in medicos] == ["Juan Pérez"]


def test_modificar_puesto_y_desactivar(client, escenario):
    creado = agregar(
        client, escenario, usuario_id=escenario.juan.id, puesto_id=escenario.medico.id
    ).json()
    r = client.patch(
        f"{API}/personal/{creado['id']}",
        json={"puesto_id": escenario.enfermeria.id},
        headers=escenario.jefa_central,
    )
    assert r.status_code == 200 and r.json()["puesto_nombre"] == "Enfermería"
    r = client.patch(
        f"{API}/personal/{creado['id']}", json={"activo": False}, headers=escenario.jefa_central
    )
    assert r.json()["activo"] is False
    activos = client.get(
        f"{API}/servicios/{escenario.central.id}/personal?activo=true", headers=escenario.jefa_central
    ).json()
    assert [p["nombre"] for p in activos] == ["María Gómez"]


def test_no_se_le_puede_sacar_el_puesto_al_personal(client, escenario):
    creado = agregar(
        client, escenario, usuario_id=escenario.juan.id, puesto_id=escenario.medico.id
    ).json()
    r = client.patch(
        f"{API}/personal/{creado['id']}", json={"puesto_id": None}, headers=escenario.jefa_central
    )
    assert r.status_code == 422


def test_otro_jefe_no_modifica_personal_ajeno(client, escenario):
    creado = agregar(
        client, escenario, usuario_id=escenario.juan.id, puesto_id=escenario.medico.id
    ).json()
    r = client.patch(
        f"{API}/personal/{creado['id']}", json={"activo": False}, headers=escenario.jefa_pediatria
    )
    assert r.status_code == 403


def test_modificar_personal_inexistente_da_404(client, escenario):
    r = client.patch(f"{API}/personal/9999", json={"activo": False}, headers=escenario.admin)
    assert r.status_code == 404

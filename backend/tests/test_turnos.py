from .ayudas import API, escenario  # noqa: F401


def noche(escenario, **extra):
    datos = {
        "nombre": "Noche",
        "hora_inicio": "20:00",
        "hora_fin": "08:00",
        "color": "#6366f1",
        "cobertura": [
            {"puesto_id": escenario.medico.id, "cantidad": 1},
            {"puesto_id": escenario.enfermeria.id, "cantidad": 2},
        ],
    }
    datos.update(extra)
    return datos


def crear(client, escenario, datos, cabeceras=None, servicio=None):
    servicio = servicio or escenario.central
    return client.post(
        f"{API}/servicios/{servicio.id}/tipos-turno",
        json=datos,
        headers=cabeceras or escenario.jefa_central,
    )


def test_crear_turno_nocturno_con_cobertura(client, escenario):
    r = crear(client, escenario, noche(escenario))
    assert r.status_code == 201
    cuerpo = r.json()
    assert cuerpo["hora_inicio"] == "20:00:00" and cuerpo["hora_fin"] == "08:00:00"
    cobertura = {c["puesto_id"]: c["cantidad"] for c in cuerpo["cobertura"]}
    assert cobertura == {escenario.medico.id: 1, escenario.enfermeria.id: 2}


def test_el_color_es_opcional(client, escenario):
    datos = noche(escenario)
    del datos["color"]
    r = crear(client, escenario, datos)
    assert r.status_code == 201 and r.json()["color"] == "#3b82f6"


def test_cobertura_con_puesto_de_otro_servicio_da_422(client, escenario):
    datos = noche(escenario, cobertura=[{"puesto_id": escenario.pediatra.id, "cantidad": 1}])
    assert crear(client, escenario, datos).status_code == 422


def test_cobertura_con_puesto_repetido_da_422(client, escenario):
    repetido = [{"puesto_id": escenario.medico.id, "cantidad": 1}] * 2
    assert crear(client, escenario, noche(escenario, cobertura=repetido)).status_code == 422


def test_datos_invalidos_dan_422(client, escenario):
    cero = [{"puesto_id": escenario.medico.id, "cantidad": 0}]
    for datos in (
        noche(escenario, cobertura=cero),
        noche(escenario, color="rojo"),
        noche(escenario, hora_inicio="25:00"),
        noche(escenario, nombre=""),
    ):
        r = crear(client, escenario, datos)
        assert r.status_code == 422
        assert r.json()["codigo"] == "DATOS_INVALIDOS"


def test_el_personal_comun_no_puede_crear_turnos(
    client, escenario, crear_usuario, asignar_personal, token_de
):
    from .ayudas import cabecera

    lucia = crear_usuario("lucia.fernandez@relevo.test", "Lucía Fernández")
    asignar_personal(lucia, escenario.central, rol="personal")
    r = crear(client, escenario, noche(escenario), cabeceras=cabecera(token_de(lucia.email)))
    assert r.status_code == 403


def test_un_jefe_no_crea_turnos_en_otro_servicio(client, escenario):
    r = crear(client, escenario, noche(escenario), servicio=escenario.pediatria)
    assert r.status_code == 403


def test_listar_ordenado_y_filtrando_por_activo(client, escenario):
    crear(client, escenario, noche(escenario))
    dia = crear(
        client, escenario,
        {"nombre": "Día", "hora_inicio": "08:00", "hora_fin": "20:00", "cobertura": []},
    ).json()
    url = f"{API}/servicios/{escenario.central.id}/tipos-turno"
    todos = client.get(url, headers=escenario.jefa_central).json()
    assert [t["nombre"] for t in todos] == ["Día", "Noche"]
    client.patch(f"{API}/tipos-turno/{dia['id']}", json={"activo": False}, headers=escenario.jefa_central)
    activos = client.get(f"{url}?activo=true", headers=escenario.jefa_central).json()
    assert [t["nombre"] for t in activos] == ["Noche"]


def test_modificar_sin_tocar_la_cobertura_la_conserva(client, escenario):
    turno = crear(client, escenario, noche(escenario)).json()
    r = client.patch(
        f"{API}/tipos-turno/{turno['id']}",
        json={"nombre": "Noche larga", "hora_fin": "09:00"},
        headers=escenario.jefa_central,
    )
    assert r.status_code == 200
    assert r.json()["nombre"] == "Noche larga" and r.json()["hora_fin"] == "09:00:00"
    assert len(r.json()["cobertura"]) == 2


def test_modificar_la_cobertura_la_reemplaza_completa(client, escenario):
    turno = crear(client, escenario, noche(escenario)).json()
    r = client.patch(
        f"{API}/tipos-turno/{turno['id']}",
        json={"cobertura": [{"puesto_id": escenario.medico.id, "cantidad": 3}]},
        headers=escenario.jefa_central,
    )
    assert r.status_code == 200
    assert r.json()["cobertura"] == [{"puesto_id": escenario.medico.id, "cantidad": 3}]


def test_una_cobertura_vacia_la_borra(client, escenario):
    turno = crear(client, escenario, noche(escenario)).json()
    r = client.patch(
        f"{API}/tipos-turno/{turno['id']}", json={"cobertura": []}, headers=escenario.jefa_central
    )
    assert r.status_code == 200 and r.json()["cobertura"] == []


def test_otro_jefe_no_modifica_el_turno(client, escenario):
    turno = crear(client, escenario, noche(escenario)).json()
    r = client.patch(
        f"{API}/tipos-turno/{turno['id']}", json={"nombre": "X"}, headers=escenario.jefa_pediatria
    )
    assert r.status_code == 403


def test_modificar_turno_inexistente_da_404(client, escenario):
    r = client.patch(f"{API}/tipos-turno/9999", json={"nombre": "X"}, headers=escenario.admin)
    assert r.status_code == 404

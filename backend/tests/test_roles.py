from .ayudas import API, escenario  # noqa: F401
from .ayudas_guardias import asignar, guardias  # noqa: F401


def crear(client, servicio, cabeceras, anio=2027, mes=2):
    return client.post(
        f"{API}/servicios/{servicio.id}/roles", json={"anio": anio, "mes": mes}, headers=cabeceras
    )


def test_el_jefe_crea_el_rol_del_mes_como_borrador(client, guardias):
    r = crear(client, guardias.central, guardias.jefa_central)
    assert r.status_code == 201
    assert r.json()["estado"] == "borrador"
    assert (r.json()["anio"], r.json()["mes"]) == (2027, 2)


def test_no_se_repite_el_rol_de_un_mes(client, guardias):
    r = crear(client, guardias.central, guardias.jefa_central, mes=1)  # enero ya existe
    assert r.status_code == 409
    assert r.json()["codigo"] == "DUPLICADO"


def test_mes_o_anio_invalidos_dan_422(client, guardias):
    for anio, mes in ((2027, 13), (2027, 0), (1900, 5)):
        r = crear(client, guardias.central, guardias.jefa_central, anio=anio, mes=mes)
        assert r.status_code == 422
        assert r.json()["codigo"] == "DATOS_INVALIDOS"


def test_un_jefe_no_crea_roles_de_otro_servicio(client, guardias):
    assert crear(client, guardias.pediatria, guardias.jefa_central).status_code == 403


def test_el_personal_comun_no_crea_roles(client, guardias, token_de):
    from .ayudas import cabecera

    suyas = cabecera(token_de(guardias.lucia.email))
    # Lucía tiene personal en el servicio pero no es jefa
    assert crear(client, guardias.central, suyas).status_code == 403


def test_listar_con_filtros(client, guardias):
    crear(client, guardias.central, guardias.jefa_central, mes=2)
    url = f"{API}/servicios/{guardias.central.id}/roles"
    todos = client.get(url, headers=guardias.jefa_central).json()
    assert [(r["anio"], r["mes"]) for r in todos] == [(2027, 2), (2027, 1)]
    solo_enero = client.get(f"{url}?mes=1", headers=guardias.jefa_central).json()
    assert [r["mes"] for r in solo_enero] == [1]
    borradores = client.get(f"{url}?estado=publicado", headers=guardias.jefa_central).json()
    assert borradores == []


def test_ver_el_rol_con_sus_asignaciones_ordenadas(client, guardias):
    asignar(client, guardias, guardias.lucia_c, guardias.dia, 20)
    asignar(client, guardias, guardias.juan_c, guardias.noche, 10)
    r = client.get(f"{API}/roles/{guardias.rol.id}", headers=guardias.jefa_central)
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["estado"] == "borrador"
    assert [a["personal_nombre"] for a in cuerpo["asignaciones"]] == ["Juan Pérez", "Lucía Fernández"]
    assert cuerpo["asignaciones"][0]["tipo_turno_nombre"] == "Noche"
    assert cuerpo["asignaciones"][0]["color"] == "#6366f1"


def test_ver_un_rol_vacio(client, guardias):
    r = client.get(f"{API}/roles/{guardias.rol.id}", headers=guardias.jefa_central)
    assert r.json()["asignaciones"] == []


def test_otro_jefe_no_ve_el_rol(client, guardias):
    r = client.get(f"{API}/roles/{guardias.rol.id}", headers=guardias.jefa_pediatria)
    assert r.status_code == 403


def test_rol_inexistente_da_404(client, guardias):
    assert client.get(f"{API}/roles/9999", headers=guardias.admin).status_code == 404

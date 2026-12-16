from .ayudas import API, cabecera, escenario  # noqa: F401
from .ayudas_guardias import asignar, guardias  # noqa: F401


def datos(personal, desde="2027-01-10T00:00:00", hasta="2027-01-20T00:00:00", motivo="Licencia por vacaciones"):
    return {"personal_id": personal.id, "desde": desde, "hasta": hasta, "motivo": motivo}


def crear(client, personal, cabeceras, **extra):
    return client.post(f"{API}/indisponibilidades", json=datos(personal, **extra), headers=cabeceras)


def propias(guardias, token_de):
    return cabecera(token_de(guardias.juan.email))


def test_la_persona_declara_su_propia_indisponibilidad(client, guardias, token_de):
    r = crear(client, guardias.juan_c, propias(guardias, token_de))
    assert r.status_code == 201
    cuerpo = r.json()
    assert cuerpo["personal_nombre"] == "Juan Pérez" and cuerpo["servicio_id"] == guardias.central.id
    assert cuerpo["guardias_afectadas"] == []


def test_avisa_de_las_guardias_ya_asignadas_que_quedan_afectadas(client, guardias, token_de):
    dentro = asignar(client, guardias, guardias.juan_c, guardias.dia, 15).json()
    asignar(client, guardias, guardias.juan_c, guardias.dia, 25)
    r = crear(client, guardias.juan_c, propias(guardias, token_de))
    assert r.status_code == 201  # no se bloquea la carga
    assert r.json()["guardias_afectadas"] == [dentro["id"]]


def test_una_persona_no_declara_por_otra(client, guardias, token_de):
    r = crear(client, guardias.lucia_c, propias(guardias, token_de))
    assert r.status_code == 403


def test_el_jefe_la_carga_para_su_personal_pero_no_para_otro_servicio(client, guardias):
    assert crear(client, guardias.juan_c, guardias.jefa_central).status_code == 201
    assert crear(client, guardias.juan_c, guardias.jefa_pediatria).status_code == 403
    assert crear(client, guardias.lucia_c, guardias.admin).status_code == 201


def test_datos_invalidos_dan_422(client, guardias):
    casos = (
        dict(desde="2027-01-20T00:00:00", hasta="2027-01-10T00:00:00"),
        dict(desde="2027-01-10T00:00:00", hasta="2027-01-10T00:00:00"),
        dict(motivo=""),
        dict(desde="2027-01-10T00:00:00Z"),  # con zona horaria: se esperan horas locales
    )
    for extra in casos:
        r = crear(client, guardias.juan_c, guardias.jefa_central, **extra)
        assert r.status_code == 422 and r.json()["codigo"] == "DATOS_INVALIDOS"


def test_persona_inexistente_da_404(client, guardias):
    r = client.post(f"{API}/indisponibilidades", json={"personal_id": 9999, "desde": "2027-01-10T00:00:00",
                    "hasta": "2027-01-11T00:00:00", "motivo": "X"}, headers=guardias.admin)
    assert r.status_code == 404


def test_cada_uno_ve_lo_que_le_corresponde(client, guardias, token_de):
    crear(client, guardias.juan_c, guardias.jefa_central)
    crear(client, guardias.lucia_c, guardias.jefa_central, motivo="Estudio")

    def nombres(cabeceras, consulta=""):
        return sorted(i["personal_nombre"] for i in client.get(f"{API}/indisponibilidades{consulta}", headers=cabeceras).json())

    assert nombres(propias(guardias, token_de)) == ["Juan Pérez"]
    assert nombres(guardias.jefa_central) == ["Juan Pérez", "Lucía Fernández"]
    assert nombres(guardias.jefa_pediatria) == []
    assert nombres(guardias.admin) == ["Juan Pérez", "Lucía Fernández"]


def test_filtrar_por_fechas_y_por_persona(client, guardias):
    crear(client, guardias.juan_c, guardias.jefa_central)
    crear(client, guardias.juan_c, guardias.jefa_central, desde="2027-03-01T00:00:00", hasta="2027-03-05T00:00:00")
    def cuantas(consulta):
        return len(client.get(f"{API}/indisponibilidades{consulta}", headers=guardias.jefa_central).json())
    assert cuantas("") == 2
    assert cuantas("?desde=2027-02-01T00:00:00&hasta=2027-04-01T00:00:00") == 1
    assert cuantas("?desde=2027-01-20T00:00:00") == 1  # la de enero termina justo ahí: no se superpone
    assert cuantas(f"?personal_id={guardias.lucia_c.id}") == 0


def test_sin_token_da_401(client):
    assert client.get(f"{API}/indisponibilidades").status_code == 401


def test_borrar_la_propia_o_con_permiso_del_jefe(client, guardias, token_de):
    propia = crear(client, guardias.juan_c, propias(guardias, token_de)).json()
    assert client.delete(f"{API}/indisponibilidades/{propia['id']}", headers=propias(guardias, token_de)).status_code == 204
    otra = crear(client, guardias.juan_c, guardias.jefa_central).json()
    assert client.delete(f"{API}/indisponibilidades/{otra['id']}", headers=guardias.jefa_central).status_code == 204
    assert client.get(f"{API}/indisponibilidades", headers=guardias.admin).json() == []


def test_no_se_borra_la_de_otra_persona_ni_la_inexistente(client, guardias, token_de):
    creada = crear(client, guardias.juan_c, guardias.jefa_central).json()
    de_lucia = cabecera(token_de(guardias.lucia.email))
    assert client.delete(f"{API}/indisponibilidades/{creada['id']}", headers=de_lucia).status_code == 403
    assert client.delete(f"{API}/indisponibilidades/{creada['id']}", headers=guardias.jefa_pediatria).status_code == 403
    assert client.delete(f"{API}/indisponibilidades/9999", headers=guardias.admin).status_code == 404


def test_la_indisponibilidad_bloquea_asignaciones_y_al_borrarla_se_libera(client, guardias):
    creada = crear(client, guardias.juan_c, guardias.jefa_central).json()
    bloqueada = asignar(client, guardias, guardias.juan_c, guardias.dia, 15)
    assert bloqueada.status_code == 409 and bloqueada.json()["codigo"] == "INDISPONIBLE"
    client.delete(f"{API}/indisponibilidades/{creada['id']}", headers=guardias.jefa_central)
    assert asignar(client, guardias, guardias.juan_c, guardias.dia, 15).status_code == 201

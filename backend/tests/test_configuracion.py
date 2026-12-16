from .ayudas import API, cabecera, escenario  # noqa: F401
from .ayudas_guardias import asignar, guardias  # noqa: F401

REGLAS = {"descanso_minimo_horas": 10, "tope_horas_mensuales": 160, "max_guardias_consecutivas": 4}


def reglas_url(e):
    return f"{API}/servicios/{e.central.id}/reglas"


# --- reglas ------------------------------------------------------------------


def test_el_jefe_ve_las_reglas_con_valores_por_defecto(client, escenario):
    r = client.get(reglas_url(escenario), headers=escenario.jefa_central)
    assert r.status_code == 200
    assert r.json() == {"servicio_id": escenario.central.id, "descanso_minimo_horas": 12,
                        "tope_horas_mensuales": 192, "max_guardias_consecutivas": 3}


def test_otro_jefe_no_ve_las_reglas(client, escenario):
    assert client.get(reglas_url(escenario), headers=escenario.jefa_pediatria).status_code == 403


def test_solo_el_administrador_cambia_las_reglas(client, escenario):
    assert client.put(reglas_url(escenario), json=REGLAS, headers=escenario.jefa_central).status_code == 403
    r = client.put(reglas_url(escenario), json=REGLAS, headers=escenario.admin)
    assert r.status_code == 200
    assert client.get(reglas_url(escenario), headers=escenario.jefa_central).json()["tope_horas_mensuales"] == 160


def test_valores_invalidos_de_las_reglas_dan_422(client, escenario):
    for cambio in ({"descanso_minimo_horas": -1}, {"tope_horas_mensuales": 0},
                   {"max_guardias_consecutivas": 0}, {"tope_horas_mensuales": 5000}):
        r = client.put(reglas_url(escenario), json={**REGLAS, **cambio}, headers=escenario.admin)
        assert r.status_code == 422


def test_reglas_de_un_servicio_inexistente_dan_404(client, escenario):
    assert client.put(f"{API}/servicios/9999/reglas", json=REGLAS, headers=escenario.admin).status_code == 404


def test_cambiar_las_reglas_cambia_lo_que_se_puede_asignar(client, guardias):
    asignar(client, guardias, guardias.juan_c, guardias.noche, 15)
    assert asignar(client, guardias, guardias.juan_c, guardias.dia, 16).status_code == 422
    client.put(reglas_url(guardias), json={**REGLAS, "descanso_minimo_horas": 0}, headers=guardias.admin)
    assert asignar(client, guardias, guardias.juan_c, guardias.dia, 16).status_code == 201


# --- franja nocturna ---------------------------------------------------------


def test_cualquiera_ve_la_franja_nocturna(client, escenario, token_de):
    r = client.get(f"{API}/parametros", headers=cabecera(token_de(escenario.juan.email)))
    assert r.status_code == 200
    assert r.json() == {"nocturna_inicio": "21:00:00", "nocturna_fin": "06:00:00"}
    assert client.get(f"{API}/parametros").status_code == 401


def test_solo_el_administrador_cambia_la_franja(client, escenario):
    nueva = {"nocturna_inicio": "22:00", "nocturna_fin": "05:30"}
    assert client.put(f"{API}/parametros", json=nueva, headers=escenario.jefa_central).status_code == 403
    r = client.put(f"{API}/parametros", json=nueva, headers=escenario.admin)
    assert r.status_code == 200
    assert client.get(f"{API}/parametros", headers=escenario.admin).json()["nocturna_fin"] == "05:30:00"


def test_la_franja_no_puede_tener_inicio_igual_al_fin(client, escenario):
    r = client.put(f"{API}/parametros", json={"nocturna_inicio": "21:00", "nocturna_fin": "21:00"},
                   headers=escenario.admin)
    assert r.status_code == 422


# --- feriados ----------------------------------------------------------------


def feriado(client, e, fecha="2027-01-01", cabeceras=None):
    return client.post(f"{API}/feriados", json={"fecha": fecha, "descripcion": "Año Nuevo"},
                       headers=cabeceras or e.admin)


def test_el_administrador_carga_feriados_y_cualquiera_los_ve(client, escenario, token_de):
    assert feriado(client, escenario).status_code == 201
    feriado(client, escenario, fecha="2028-01-01")
    de_juan = cabecera(token_de(escenario.juan.email))
    todos = client.get(f"{API}/feriados", headers=de_juan).json()
    assert [f["fecha"] for f in todos] == ["2027-01-01", "2028-01-01"]
    de_2027 = client.get(f"{API}/feriados?anio=2027", headers=de_juan).json()
    assert [f["fecha"] for f in de_2027] == ["2027-01-01"]


def test_un_jefe_no_carga_ni_borra_feriados(client, escenario):
    assert feriado(client, escenario, cabeceras=escenario.jefa_central).status_code == 403
    creado = feriado(client, escenario).json()
    assert client.delete(f"{API}/feriados/{creado['id']}", headers=escenario.jefa_central).status_code == 403


def test_no_se_repite_la_fecha_de_un_feriado(client, escenario):
    feriado(client, escenario)
    r = feriado(client, escenario)
    assert r.status_code == 409 and r.json()["codigo"] == "DUPLICADO"


def test_borrar_un_feriado(client, escenario):
    creado = feriado(client, escenario).json()
    assert client.delete(f"{API}/feriados/{creado['id']}", headers=escenario.admin).status_code == 204
    assert client.get(f"{API}/feriados", headers=escenario.admin).json() == []
    assert client.delete(f"{API}/feriados/{creado['id']}", headers=escenario.admin).status_code == 404


def test_fecha_invalida_da_422(client, escenario):
    assert feriado(client, escenario, fecha="2027-02-30").status_code == 422

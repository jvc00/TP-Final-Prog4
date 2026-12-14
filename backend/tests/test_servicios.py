from app.models import ReglaServicio

from .ayudas import API, escenario  # noqa: F401


def test_admin_crea_servicio_con_reglas_por_defecto(client, session, escenario):
    r = client.post(f"{API}/servicios", json={"nombre": "Terapia Intensiva"}, headers=escenario.admin)
    assert r.status_code == 201
    regla = session.get(ReglaServicio, r.json()["id"])
    assert regla is not None
    assert regla.descanso_minimo_horas == 12


def test_un_jefe_no_puede_crear_servicios(client, escenario):
    r = client.post(f"{API}/servicios", json={"nombre": "Otro"}, headers=escenario.jefa_central)
    assert r.status_code == 403


def test_admin_ve_todos_los_servicios_y_el_jefe_solo_el_suyo(client, escenario):
    todos = client.get(f"{API}/servicios", headers=escenario.admin).json()
    assert [s["nombre"] for s in todos] == ["Guardia Central", "Pediatría"]
    propios = client.get(f"{API}/servicios", headers=escenario.jefa_central).json()
    assert [s["nombre"] for s in propios] == ["Guardia Central"]


def test_modificar_y_desactivar_servicio(client, escenario):
    r = client.patch(
        f"{API}/servicios/{escenario.central.id}",
        json={"nombre": " Guardia General ", "activo": False},
        headers=escenario.admin,
    )
    assert r.status_code == 200
    assert r.json()["nombre"] == "Guardia General" and r.json()["activo"] is False
    activos = client.get(f"{API}/servicios?activo=true", headers=escenario.admin).json()
    assert [s["nombre"] for s in activos] == ["Pediatría"]


def test_modificar_servicio_inexistente_da_404(client, escenario):
    r = client.patch(f"{API}/servicios/9999", json={"nombre": "X"}, headers=escenario.admin)
    assert r.status_code == 404


def test_jefe_crea_y_lista_puestos_de_su_servicio(client, escenario):
    r = client.post(
        f"{API}/servicios/{escenario.central.id}/puestos",
        json={"nombre": "Técnico"},
        headers=escenario.jefa_central,
    )
    assert r.status_code == 201
    lista = client.get(
        f"{API}/servicios/{escenario.central.id}/puestos", headers=escenario.jefa_central
    ).json()
    assert [p["nombre"] for p in lista] == ["Enfermería", "Médico", "Técnico"]


def test_jefe_no_opera_puestos_de_otro_servicio(client, escenario):
    url = f"{API}/servicios/{escenario.pediatria.id}/puestos"
    assert client.get(url, headers=escenario.jefa_central).status_code == 403
    r = client.post(url, json={"nombre": "Técnico"}, headers=escenario.jefa_central)
    assert r.status_code == 403


def test_puesto_duplicado_ignora_mayusculas(client, escenario):
    r = client.post(
        f"{API}/servicios/{escenario.central.id}/puestos",
        json={"nombre": "  médico "},
        headers=escenario.jefa_central,
    )
    assert r.status_code == 409
    assert r.json()["codigo"] == "DUPLICADO"


def test_el_mismo_puesto_puede_existir_en_otro_servicio(client, escenario):
    r = client.post(
        f"{API}/servicios/{escenario.pediatria.id}/puestos",
        json={"nombre": "Médico"},
        headers=escenario.jefa_pediatria,
    )
    assert r.status_code == 201


def test_admin_opera_cualquier_servicio_y_distingue_el_404(client, escenario):
    ok = client.post(
        f"{API}/servicios/{escenario.pediatria.id}/puestos",
        json={"nombre": "Técnico"},
        headers=escenario.admin,
    )
    assert ok.status_code == 201
    inexistente = client.get(f"{API}/servicios/9999/puestos", headers=escenario.admin)
    assert inexistente.status_code == 404


def test_un_jefe_recibe_403_aunque_el_servicio_no_exista(client, escenario):
    r = client.get(f"{API}/servicios/9999/puestos", headers=escenario.jefa_central)
    assert r.status_code == 403

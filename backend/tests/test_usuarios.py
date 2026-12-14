from .ayudas import API, cabecera, escenario  # noqa: F401


def nuevo(**extra):
    datos = {
        "email": "lucia.fernandez@relevo.test",
        "nombre": "Lucía Fernández",
        "password": "clave-segura-1",
    }
    datos.update(extra)
    return datos


def test_admin_crea_usuario_y_no_se_expone_la_clave(client, escenario):
    r = client.post(f"{API}/usuarios", json=nuevo(), headers=escenario.admin)
    assert r.status_code == 201
    cuerpo = r.json()
    assert cuerpo["email"] == "lucia.fernandez@relevo.test"
    assert cuerpo["es_admin"] is False and cuerpo["activo"] is True
    assert "password" not in cuerpo and "password_hash" not in cuerpo


def test_el_usuario_nuevo_puede_iniciar_sesion(client, escenario):
    client.post(f"{API}/usuarios", json=nuevo(), headers=escenario.admin)
    r = client.post(
        f"{API}/auth/login",
        json={"email": "lucia.fernandez@relevo.test", "password": "clave-segura-1"},
    )
    assert r.status_code == 200


def test_el_email_se_guarda_normalizado(client, escenario):
    r = client.post(
        f"{API}/usuarios", json=nuevo(email=" Lucia.Fernandez@Relevo.test "), headers=escenario.admin
    )
    assert r.status_code == 201
    assert r.json()["email"] == "lucia.fernandez@relevo.test"


def test_un_jefe_no_puede_crear_usuarios(client, escenario):
    r = client.post(f"{API}/usuarios", json=nuevo(), headers=escenario.jefa_central)
    assert r.status_code == 403
    assert r.json()["codigo"] == "SIN_PERMISO"


def test_sin_token_da_401(client):
    assert client.post(f"{API}/usuarios", json=nuevo()).status_code == 401


def test_email_duplicado_da_409(client, escenario):
    r = client.post(
        f"{API}/usuarios", json=nuevo(email="MARIA.GOMEZ@relevo.test"), headers=escenario.admin
    )
    assert r.status_code == 409
    assert r.json()["codigo"] == "DUPLICADO"


def test_datos_invalidos_dan_422(client, escenario):
    for datos in (nuevo(email="sin-arroba"), nuevo(password="corta"), nuevo(nombre="")):
        r = client.post(f"{API}/usuarios", json=datos, headers=escenario.admin)
        assert r.status_code == 422
        assert r.json()["codigo"] == "DATOS_INVALIDOS"


def test_listar_filtra_por_activo(client, escenario):
    creado = client.post(f"{API}/usuarios", json=nuevo(), headers=escenario.admin).json()
    client.patch(f"{API}/usuarios/{creado['id']}", json={"activo": False}, headers=escenario.admin)
    inactivos = client.get(f"{API}/usuarios?activo=false", headers=escenario.admin).json()
    assert [u["email"] for u in inactivos] == ["lucia.fernandez@relevo.test"]
    todos = client.get(f"{API}/usuarios", headers=escenario.admin).json()
    assert len(todos) == 5


def test_usuario_desactivado_no_puede_iniciar_sesion(client, escenario):
    creado = client.post(f"{API}/usuarios", json=nuevo(), headers=escenario.admin).json()
    client.patch(f"{API}/usuarios/{creado['id']}", json={"activo": False}, headers=escenario.admin)
    r = client.post(
        f"{API}/auth/login",
        json={"email": "lucia.fernandez@relevo.test", "password": "clave-segura-1"},
    )
    assert r.status_code == 401


def test_cambiar_la_clave(client, escenario):
    creado = client.post(f"{API}/usuarios", json=nuevo(), headers=escenario.admin).json()
    client.patch(
        f"{API}/usuarios/{creado['id']}", json={"password": "otra-clave-2"}, headers=escenario.admin
    )
    viejo = client.post(
        f"{API}/auth/login", json={"email": creado["email"], "password": "clave-segura-1"}
    )
    nuevo_login = client.post(
        f"{API}/auth/login", json={"email": creado["email"], "password": "otra-clave-2"}
    )
    assert viejo.status_code == 401 and nuevo_login.status_code == 200


def test_el_admin_no_puede_desactivarse_ni_quitarse_el_rol(client, escenario):
    mi_id = escenario.admin_usuario.id
    for cambio in ({"activo": False}, {"es_admin": False}):
        r = client.patch(f"{API}/usuarios/{mi_id}", json=cambio, headers=escenario.admin)
        assert r.status_code == 409
        assert r.json()["codigo"] == "OPERACION_NO_PERMITIDA"


def test_modificar_usuario_inexistente_da_404(client, escenario):
    r = client.patch(f"{API}/usuarios/9999", json={"nombre": "X"}, headers=escenario.admin)
    assert r.status_code == 404

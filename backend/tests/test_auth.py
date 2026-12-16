API = "/api/v1"


def test_login_correcto_devuelve_token(client, crear_usuario):
    crear_usuario("maria.gomez@relevo.test")
    r = client.post(f"{API}/auth/login", json={"email": "maria.gomez@relevo.test", "password": "clave123"})
    assert r.status_code == 200
    assert r.json()["token_type"] == "bearer"
    assert r.json()["access_token"]


def test_login_ignora_mayusculas_y_espacios_en_el_email(client, crear_usuario):
    crear_usuario("maria.gomez@relevo.test")
    r = client.post(f"{API}/auth/login", json={"email": " Maria.Gomez@Relevo.test ", "password": "clave123"})
    assert r.status_code == 200


def test_login_con_password_incorrecta_da_401(client, crear_usuario):
    crear_usuario("maria.gomez@relevo.test")
    r = client.post(f"{API}/auth/login", json={"email": "maria.gomez@relevo.test", "password": "otra"})
    assert r.status_code == 401
    assert r.json()["codigo"] == "CREDENCIALES_INVALIDAS"


def test_login_de_usuario_inactivo_da_401(client, crear_usuario):
    crear_usuario("juan.perez@relevo.test", activo=False)
    r = client.post(f"{API}/auth/login", json={"email": "juan.perez@relevo.test", "password": "clave123"})
    assert r.status_code == 401


def test_login_con_datos_incompletos_da_422_con_el_formato_comun(client):
    r = client.post(f"{API}/auth/login", json={"email": "alguien@relevo.test"})
    assert r.status_code == 422
    cuerpo = r.json()
    assert cuerpo["codigo"] == "DATOS_INVALIDOS"
    assert cuerpo["infracciones"][0]["regla"] == "body.password"


def test_me_sin_token_da_401(client):
    r = client.get(f"{API}/auth/me")
    assert r.status_code == 401
    assert r.json()["codigo"] == "NO_AUTENTICADO"


def test_me_con_token_invalido_da_401(client):
    r = client.get(f"{API}/auth/me", headers={"Authorization": "Bearer cualquier-cosa"})
    assert r.status_code == 401
    assert r.json()["codigo"] == "TOKEN_INVALIDO"


def test_me_devuelve_usuario_y_sus_servicios(
    client, crear_usuario, crear_servicio, asignar_personal, token_de
):
    maria = crear_usuario("maria.gomez@relevo.test", nombre="María Gómez")
    servicio = crear_servicio("Guardia Central")
    personal = asignar_personal(maria, servicio, rol="jefe")

    r = client.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {token_de('maria.gomez@relevo.test')}"})
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["nombre"] == "María Gómez"
    assert cuerpo["es_admin"] is False
    assert cuerpo["servicios"] == [
        {
            "personal_id": personal.id,
            "servicio_id": servicio.id,
            "servicio_nombre": "Guardia Central",
            "rol": "jefe",
            "puesto_id": None,
        }
    ]


def test_ruta_inexistente_usa_el_formato_comun(client):
    r = client.get(f"{API}/no-existe")
    assert r.status_code == 404
    assert r.json()["codigo"] == "NO_EXISTE"

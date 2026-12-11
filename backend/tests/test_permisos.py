import pytest

from app.deps import exigir_acceso_servicio
from app.errors import ApiError


def test_admin_pasa_en_cualquier_servicio(session, crear_usuario, crear_servicio):
    admin = crear_usuario("admin@relevo.test", es_admin=True)
    servicio = crear_servicio()
    assert exigir_acceso_servicio(session, admin, servicio.id, roles=("jefe",)) is None


def test_jefe_opera_su_servicio(session, crear_usuario, crear_servicio, asignar_personal):
    maria = crear_usuario("maria.gomez@relevo.test")
    servicio = crear_servicio()
    asignar_personal(maria, servicio, rol="jefe")
    personal = exigir_acceso_servicio(session, maria, servicio.id, roles=("jefe",))
    assert personal.rol == "jefe"


def test_jefe_no_opera_otro_servicio(session, crear_usuario, crear_servicio, asignar_personal):
    maria = crear_usuario("maria.gomez@relevo.test")
    propio = crear_servicio("Guardia Central")
    ajeno = crear_servicio("Pediatría")
    asignar_personal(maria, propio, rol="jefe")
    with pytest.raises(ApiError) as error:
        exigir_acceso_servicio(session, maria, ajeno.id, roles=("jefe",))
    assert error.value.status == 403


def test_personal_no_puede_hacer_acciones_de_jefe(session, crear_usuario, crear_servicio, asignar_personal):
    juan = crear_usuario("juan.perez@relevo.test")
    servicio = crear_servicio()
    asignar_personal(juan, servicio, rol="personal")
    with pytest.raises(ApiError) as error:
        exigir_acceso_servicio(session, juan, servicio.id, roles=("jefe",))
    assert error.value.status == 403
    # pero sí puede ver el servicio si no se exige un rol
    assert exigir_acceso_servicio(session, juan, servicio.id) is not None

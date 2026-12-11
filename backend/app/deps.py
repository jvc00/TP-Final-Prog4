from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlmodel import Session, select

from .database import get_session
from .errors import ApiError
from .models import Personal, Usuario
from .security import leer_token

bearer = HTTPBearer(auto_error=False)


def usuario_actual(
    credenciales: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = Depends(get_session),
) -> Usuario:
    if credenciales is None:
        raise ApiError(401, "NO_AUTENTICADO", "Falta el token de acceso")
    usuario_id = leer_token(credenciales.credentials)
    if usuario_id is None:
        raise ApiError(401, "TOKEN_INVALIDO", "El token no es válido o venció")
    usuario = session.get(Usuario, usuario_id)
    if usuario is None or not usuario.activo:
        raise ApiError(401, "TOKEN_INVALIDO", "El usuario no existe o está inactivo")
    return usuario


def requerir_admin(usuario: Usuario = Depends(usuario_actual)) -> Usuario:
    if not usuario.es_admin:
        raise ApiError(403, "SIN_PERMISO", "Esta acción es solo para administradores")
    return usuario


def exigir_acceso_servicio(
    session: Session,
    usuario: Usuario,
    servicio_id: int,
    roles: tuple[str, ...] | None = None,
) -> Personal | None:
    """Verifica que el usuario pueda operar en el servicio.

    - El administrador pasa siempre (devuelve None).
    - Los demás deben ser Personal activo de ese servicio y, si se pasa `roles`,
      tener alguno de esos roles (por ejemplo ("jefe",)).
    Se usa dentro de cada endpoint que recibe un servicio_id.
    """
    if usuario.es_admin:
        return None
    personal = session.exec(
        select(Personal).where(
            Personal.usuario_id == usuario.id,
            Personal.servicio_id == servicio_id,
            Personal.activo == True,  # noqa: E712
        )
    ).first()
    if personal is None:
        raise ApiError(403, "SIN_PERMISO", "No pertenecés a este servicio")
    if roles is not None and personal.rol not in roles:
        raise ApiError(403, "SIN_PERMISO", "Tu rol en este servicio no permite esta acción")
    return personal

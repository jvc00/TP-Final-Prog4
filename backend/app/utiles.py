"""Funciones que usan varios endpoints."""

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from .deps import exigir_acceso_servicio
from .errors import ApiError
from .models import Servicio, Usuario


def servicio_para(
    session: Session,
    usuario: Usuario,
    servicio_id: int,
    roles: tuple[str, ...] | None = None,
) -> Servicio:
    """Verifica el permiso sobre el servicio y lo devuelve.

    Primero se controla el permiso, así quien no pertenece al servicio
    recibe 403 sin saber si el servicio existe.
    """
    exigir_acceso_servicio(session, usuario, servicio_id, roles)
    servicio = session.get(Servicio, servicio_id)
    if servicio is None:
        raise ApiError(404, "NO_EXISTE", "El servicio no existe")
    return servicio


def guardar(session: Session, *objetos, duplicado: str = "Ya existe un registro igual") -> None:
    """Guarda y refresca. Si choca con una restricción única, responde 409."""
    try:
        session.add_all(objetos)
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ApiError(409, "DUPLICADO", duplicado)
    for objeto in objetos:
        session.refresh(objeto)


def normalizar_email(valor: str) -> str:
    return valor.strip().lower()

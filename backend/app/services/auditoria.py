from sqlmodel import Session

from ..models import Auditoria, Usuario


def registrar(
    session: Session,
    usuario: Usuario,
    accion: str,
    entidad: str,
    entidad_id: int | None = None,
    servicio_id: int | None = None,
    motivo: str | None = None,
) -> None:
    """Agrega una fila de auditoría. No hace commit: se guarda junto con la acción."""
    session.add(
        Auditoria(
            usuario_id=usuario.id,
            servicio_id=servicio_id,
            accion=accion,
            entidad=entidad,
            entidad_id=entidad_id,
            motivo=motivo,
        )
    )

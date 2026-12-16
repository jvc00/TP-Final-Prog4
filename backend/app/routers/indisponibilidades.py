from datetime import datetime

from fastapi import APIRouter, Depends, Response
from sqlmodel import Session, select

from ..database import get_session
from ..deps import exigir_acceso_servicio, usuario_actual
from ..errors import ApiError
from ..models import Asignacion, Indisponibilidad, Personal, Usuario
from ..schemas.indisponibilidades import (
    IndisponibilidadCreadaOut,
    IndisponibilidadIn,
    IndisponibilidadOut,
)
from ..utiles import guardar

router = APIRouter(prefix="/indisponibilidades", tags=["indisponibilidades"])


def _exigir_gestion(session: Session, usuario: Usuario, personal: Personal) -> None:
    """Puede gestionarla: la propia persona, el jefe de su servicio o el administrador."""
    if usuario.es_admin or personal.usuario_id == usuario.id:
        return
    exigir_acceso_servicio(session, usuario, personal.servicio_id, roles=("jefe",))


def _salida(indisponibilidad: Indisponibilidad, personal: Personal, persona: Usuario) -> IndisponibilidadOut:
    return IndisponibilidadOut(
        id=indisponibilidad.id,
        personal_id=personal.id,
        personal_nombre=persona.nombre,
        servicio_id=personal.servicio_id,
        desde=indisponibilidad.desde,
        hasta=indisponibilidad.hasta,
        motivo=indisponibilidad.motivo,
    )


@router.get("", response_model=list[IndisponibilidadOut])
def listar(
    personal_id: int | None = None,
    servicio_id: int | None = None,
    desde: datetime | None = None,
    hasta: datetime | None = None,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    """La persona ve las suyas; el jefe, las de su servicio; el administrador, todas."""
    consulta = (
        select(Indisponibilidad, Personal, Usuario)
        .join(Personal, Personal.id == Indisponibilidad.personal_id)
        .join(Usuario, Usuario.id == Personal.usuario_id)
        .order_by(Indisponibilidad.desde, Usuario.nombre)
    )
    if not usuario.es_admin:
        servicios_que_dirige = select(Personal.servicio_id).where(
            Personal.usuario_id == usuario.id,
            Personal.rol == "jefe",
            Personal.activo == True,  # noqa: E712
        )
        consulta = consulta.where(
            (Personal.usuario_id == usuario.id) | Personal.servicio_id.in_(servicios_que_dirige)
        )
    if personal_id is not None:
        consulta = consulta.where(Indisponibilidad.personal_id == personal_id)
    if servicio_id is not None:
        consulta = consulta.where(Personal.servicio_id == servicio_id)
    if desde is not None:
        consulta = consulta.where(Indisponibilidad.hasta > desde)
    if hasta is not None:
        consulta = consulta.where(Indisponibilidad.desde < hasta)
    return [_salida(*fila) for fila in session.exec(consulta).all()]


@router.post("", response_model=IndisponibilidadCreadaOut, status_code=201)
def crear(
    datos: IndisponibilidadIn,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    personal = session.get(Personal, datos.personal_id)
    if personal is None:
        raise ApiError(404, "NO_EXISTE", "La persona no existe")
    _exigir_gestion(session, usuario, personal)

    nueva = Indisponibilidad(
        personal_id=personal.id, desde=datos.desde, hasta=datos.hasta, motivo=datos.motivo.strip()
    )
    guardar(session, nueva)

    afectadas = session.exec(
        select(Asignacion.id)
        .join(Personal, Personal.id == Asignacion.personal_id)
        .where(
            Personal.usuario_id == personal.usuario_id,
            Asignacion.inicio < nueva.hasta,
            Asignacion.fin > nueva.desde,
        )
        .order_by(Asignacion.inicio)
    ).all()
    persona = session.get(Usuario, personal.usuario_id)
    base = _salida(nueva, personal, persona)
    return IndisponibilidadCreadaOut(**base.model_dump(), guardias_afectadas=list(afectadas))


@router.delete("/{indisponibilidad_id}", status_code=204)
def borrar(
    indisponibilidad_id: int,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    indisponibilidad = session.get(Indisponibilidad, indisponibilidad_id)
    if indisponibilidad is None:
        raise ApiError(404, "NO_EXISTE", "La indisponibilidad no existe")
    personal = session.get(Personal, indisponibilidad.personal_id)
    _exigir_gestion(session, usuario, personal)
    session.delete(indisponibilidad)
    session.commit()
    return Response(status_code=204)

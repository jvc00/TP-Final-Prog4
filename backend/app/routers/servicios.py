from fastapi import APIRouter, Depends
from sqlalchemy import func
from sqlmodel import Session, select

from ..database import get_session
from ..deps import requerir_admin, usuario_actual
from ..errors import ApiError
from ..models import Personal, Puesto, ReglaServicio, Servicio, Usuario
from ..schemas.servicios import PuestoIn, PuestoOut, ServicioIn, ServicioOut, ServicioPatch
from ..utiles import guardar, servicio_para

router = APIRouter(tags=["servicios"])


@router.get("/servicios", response_model=list[ServicioOut])
def listar_servicios(
    activo: bool | None = None,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    """El administrador ve todos; el resto, solo los servicios donde trabaja."""
    consulta = select(Servicio).order_by(Servicio.nombre)
    if not usuario.es_admin:
        consulta = consulta.join(Personal, Personal.servicio_id == Servicio.id).where(
            Personal.usuario_id == usuario.id,
            Personal.activo == True,  # noqa: E712
        )
    if activo is not None:
        consulta = consulta.where(Servicio.activo == activo)
    return session.exec(consulta).all()


@router.post("/servicios", response_model=ServicioOut, status_code=201)
def crear_servicio(
    datos: ServicioIn,
    _: Usuario = Depends(requerir_admin),
    session: Session = Depends(get_session),
):
    servicio = Servicio(nombre=datos.nombre.strip())
    session.add(servicio)
    session.flush()
    session.add(ReglaServicio(servicio_id=servicio.id))  # reglas con valores por defecto
    session.commit()
    session.refresh(servicio)
    return servicio


@router.patch("/servicios/{servicio_id}", response_model=ServicioOut)
def modificar_servicio(
    servicio_id: int,
    datos: ServicioPatch,
    _: Usuario = Depends(requerir_admin),
    session: Session = Depends(get_session),
):
    servicio = session.get(Servicio, servicio_id)
    if servicio is None:
        raise ApiError(404, "NO_EXISTE", "El servicio no existe")
    cambios = datos.model_dump(exclude_unset=True)
    if cambios.get("nombre") is not None:
        servicio.nombre = cambios["nombre"].strip()
    if cambios.get("activo") is not None:
        servicio.activo = cambios["activo"]
    guardar(session, servicio)
    return servicio


@router.get("/servicios/{servicio_id}/puestos", response_model=list[PuestoOut])
def listar_puestos(
    servicio_id: int,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    servicio_para(session, usuario, servicio_id, roles=("jefe",))
    return session.exec(
        select(Puesto).where(Puesto.servicio_id == servicio_id).order_by(Puesto.nombre)
    ).all()


@router.post("/servicios/{servicio_id}/puestos", response_model=PuestoOut, status_code=201)
def crear_puesto(
    servicio_id: int,
    datos: PuestoIn,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    servicio_para(session, usuario, servicio_id, roles=("jefe",))
    nombre = datos.nombre.strip()
    repetido = session.exec(
        select(Puesto).where(
            Puesto.servicio_id == servicio_id, func.lower(Puesto.nombre) == nombre.lower()
        )
    ).first()
    if repetido:
        raise ApiError(409, "DUPLICADO", "Ya existe un puesto con ese nombre en este servicio")
    puesto = Puesto(servicio_id=servicio_id, nombre=nombre)
    guardar(session, puesto, duplicado="Ya existe un puesto con ese nombre en este servicio")
    return puesto

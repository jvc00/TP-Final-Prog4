from fastapi import APIRouter, Depends
from sqlmodel import Session, select

from ..database import get_session
from ..deps import usuario_actual
from ..errors import ApiError
from ..models import Asignacion, EstadoRol, RolMensual, Usuario
from ..schemas.roles import (
    CoberturaOut,
    PublicarIn,
    RolDetalleOut,
    RolIn,
    RolOut,
)
from ..services.asignaciones import a_salida, consulta_asignaciones
from ..services.auditoria import registrar
from ..services.cobertura import calcular_cobertura
from ..utiles import guardar, servicio_para

router = APIRouter(tags=["roles"])


def rol_o_404(session: Session, rol_id: int) -> RolMensual:
    rol = session.get(RolMensual, rol_id)
    if rol is None:
        raise ApiError(404, "NO_EXISTE", "El rol mensual no existe")
    return rol


@router.get("/servicios/{servicio_id}/roles", response_model=list[RolOut])
def listar_roles(
    servicio_id: int,
    anio: int | None = None,
    mes: int | None = None,
    estado: str | None = None,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    servicio_para(session, usuario, servicio_id, roles=("jefe",))
    consulta = (
        select(RolMensual)
        .where(RolMensual.servicio_id == servicio_id)
        .order_by(RolMensual.anio.desc(), RolMensual.mes.desc())
    )
    if anio is not None:
        consulta = consulta.where(RolMensual.anio == anio)
    if mes is not None:
        consulta = consulta.where(RolMensual.mes == mes)
    if estado is not None:
        consulta = consulta.where(RolMensual.estado == estado)
    return session.exec(consulta).all()


@router.post("/servicios/{servicio_id}/roles", response_model=RolOut, status_code=201)
def crear_rol(
    servicio_id: int,
    datos: RolIn,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    servicio_para(session, usuario, servicio_id, roles=("jefe",))
    existente = session.exec(
        select(RolMensual).where(
            RolMensual.servicio_id == servicio_id,
            RolMensual.anio == datos.anio,
            RolMensual.mes == datos.mes,
        )
    ).first()
    if existente:
        raise ApiError(409, "DUPLICADO", "Ya existe el rol de ese mes para este servicio")
    rol = RolMensual(servicio_id=servicio_id, anio=datos.anio, mes=datos.mes)
    guardar(session, rol, duplicado="Ya existe el rol de ese mes para este servicio")
    return rol


@router.get("/roles/{rol_id}", response_model=RolDetalleOut)
def ver_rol(
    rol_id: int,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    rol = rol_o_404(session, rol_id)
    servicio_para(session, usuario, rol.servicio_id, roles=("jefe",))
    filas = session.exec(
        consulta_asignaciones()
        .where(Asignacion.rol_id == rol.id)
        .order_by(Asignacion.inicio, Usuario.nombre)
    ).all()
    return RolDetalleOut(
        id=rol.id,
        servicio_id=rol.servicio_id,
        anio=rol.anio,
        mes=rol.mes,
        estado=rol.estado,
        asignaciones=[a_salida(f) for f in filas],
    )


@router.get("/roles/{rol_id}/cobertura", response_model=CoberturaOut)
def ver_cobertura(
    rol_id: int,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    rol = rol_o_404(session, rol_id)
    servicio_para(session, usuario, rol.servicio_id, roles=("jefe",))
    celdas = calcular_cobertura(session, rol)
    incompletas = sum(1 for c in celdas if c.semaforo != "verde")
    return CoberturaOut(
        rol_id=rol.id, completa=incompletas == 0, celdas_incompletas=incompletas, celdas=celdas
    )


@router.post("/roles/{rol_id}/publicar", response_model=RolOut)
def publicar(
    rol_id: int,
    datos: PublicarIn,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    rol = rol_o_404(session, rol_id)
    servicio_para(session, usuario, rol.servicio_id, roles=("jefe",))
    if rol.estado != EstadoRol.borrador.value:
        raise ApiError(409, "ESTADO_INVALIDO", f"El rol está {rol.estado}; solo se publica un borrador")

    faltantes = [c for c in calcular_cobertura(session, rol) if c.semaforo != "verde"]
    if faltantes:
        if not datos.forzar:
            raise ApiError(
                422,
                "COBERTURA_INCOMPLETA",
                f"Faltan cubrir {len(faltantes)} turnos o puestos para publicar",
                [
                    {
                        "regla": "COBERTURA_MINIMA",
                        "mensaje": f"El {c.fecha:%d/%m} en {c.tipo_turno_nombre} faltan "
                        f"{c.faltan} de {c.puesto_nombre}",
                    }
                    for c in faltantes
                ],
            )
        motivo = (datos.motivo or "").strip()
        if not motivo:
            raise ApiError(422, "MOTIVO_OBLIGATORIO", "Para publicar forzando hay que indicar un motivo")
        registrar(
            session, usuario, "publicar_forzado", "rol_mensual", rol.id,
            servicio_id=rol.servicio_id, motivo=motivo,
        )

    rol.estado = EstadoRol.publicado.value
    session.add(rol)
    session.commit()
    session.refresh(rol)
    return rol


@router.post("/roles/{rol_id}/cerrar", response_model=RolOut)
def cerrar(
    rol_id: int,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    rol = rol_o_404(session, rol_id)
    servicio_para(session, usuario, rol.servicio_id, roles=("jefe",))
    if rol.estado != EstadoRol.publicado.value:
        raise ApiError(409, "ESTADO_INVALIDO", "Solo se puede cerrar un rol publicado")
    rol.estado = EstadoRol.cerrado.value
    guardar(session, rol)
    return rol

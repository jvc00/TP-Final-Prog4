from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Response
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ..database import get_session
from ..deps import usuario_actual
from ..errors import ApiError
from ..models import (
    Asignacion,
    EstadoRol,
    Permuta,
    Personal,
    RolMensual,
    Servicio,
    TipoTurno,
    Usuario,
)
from ..schemas.roles import AsignacionIn, AsignacionOut, MiGuardiaOut
from ..services.asignaciones import a_salida, consulta_asignaciones, validar_asignacion
from ..services.auditoria import registrar
from ..services.tiempo import intervalo_de_turno
from ..services.validador import INDISPONIBLE
from ..utiles import servicio_para
from .roles import rol_o_404

router = APIRouter(tags=["asignaciones"])


def _exigir_modificable(rol: RolMensual) -> None:
    if rol.estado == EstadoRol.cerrado.value:
        raise ApiError(409, "ROL_CERRADO", "El rol está cerrado y no se puede modificar")


@router.post("/roles/{rol_id}/asignaciones", response_model=AsignacionOut, status_code=201)
def asignar(
    rol_id: int,
    datos: AsignacionIn,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    rol = rol_o_404(session, rol_id)
    servicio_para(session, usuario, rol.servicio_id, roles=("jefe",))
    _exigir_modificable(rol)

    personal = session.get(Personal, datos.personal_id)
    if personal is None or personal.servicio_id != rol.servicio_id:
        raise ApiError(422, "DATOS_INVALIDOS", "La persona no pertenece a este servicio")
    if not personal.activo:
        raise ApiError(409, "PERSONAL_INACTIVO", "La persona está inactiva en este servicio")

    turno = session.get(TipoTurno, datos.tipo_turno_id)
    if turno is None or turno.servicio_id != rol.servicio_id:
        raise ApiError(422, "DATOS_INVALIDOS", "El tipo de turno no pertenece a este servicio")
    if not turno.activo:
        raise ApiError(409, "TURNO_INACTIVO", "El tipo de turno está inactivo")

    if (datos.fecha.year, datos.fecha.month) != (rol.anio, rol.mes):
        raise ApiError(
            422, "DATOS_INVALIDOS", f"La fecha no pertenece al rol de {rol.mes:02d}/{rol.anio}"
        )

    inicio, fin = intervalo_de_turno(datos.fecha, turno.hora_inicio, turno.hora_fin)

    repetida = session.exec(
        select(Asignacion).where(Asignacion.personal_id == personal.id, Asignacion.inicio == inicio)
    ).first()
    if repetida:
        raise ApiError(409, "DUPLICADO", "La persona ya tiene una guardia que empieza en ese momento")

    infracciones = validar_asignacion(session, personal, inicio, fin)
    motivo = (datos.motivo or "").strip()
    if infracciones:
        detalle = [i.a_dict() for i in infracciones]
        if any(i.regla == INDISPONIBLE for i in infracciones):
            raise ApiError(
                409,
                "INDISPONIBLE",
                "La persona está de licencia o indisponible; esto no se puede forzar",
                detalle,
            )
        if not datos.forzar:
            raise ApiError(422, "REGLAS", "La guardia no cumple las reglas del servicio", detalle)
        if not motivo:
            raise ApiError(422, "MOTIVO_OBLIGATORIO", "Para forzar una guardia hay que indicar un motivo")

    asignacion = Asignacion(
        rol_id=rol.id,
        personal_id=personal.id,
        tipo_turno_id=turno.id,
        inicio=inicio,
        fin=fin,
        forzada=bool(infracciones),
        motivo_forzado=motivo if infracciones else None,
    )
    try:
        session.add(asignacion)
        session.flush()
        if infracciones:
            registrar(
                session, usuario, "forzar_asignacion", "asignacion", asignacion.id,
                servicio_id=rol.servicio_id, motivo=motivo,
            )
        if rol.estado == EstadoRol.publicado.value:
            registrar(
                session, usuario, "modificar_post_publicacion", "asignacion", asignacion.id,
                servicio_id=rol.servicio_id, motivo="Se agregó una guardia a un rol publicado",
            )
        session.commit()
    except IntegrityError:
        session.rollback()
        raise ApiError(409, "DUPLICADO", "La persona ya tiene una guardia que empieza en ese momento")

    fila = session.exec(consulta_asignaciones().where(Asignacion.id == asignacion.id)).one()
    return a_salida(fila)


@router.delete("/asignaciones/{asignacion_id}", status_code=204)
def quitar(
    asignacion_id: int,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    asignacion = session.get(Asignacion, asignacion_id)
    if asignacion is None:
        raise ApiError(404, "NO_EXISTE", "La guardia no existe")
    rol = rol_o_404(session, asignacion.rol_id)
    servicio_para(session, usuario, rol.servicio_id, roles=("jefe",))
    _exigir_modificable(rol)

    con_permuta = session.exec(
        select(Permuta).where(
            or_(
                Permuta.asignacion_origen_id == asignacion.id,
                Permuta.asignacion_destino_id == asignacion.id,
            )
        )
    ).first()
    if con_permuta:
        raise ApiError(409, "CON_PERMUTA", "La guardia tiene permutas asociadas y no se puede quitar")

    if rol.estado == EstadoRol.publicado.value:
        registrar(
            session, usuario, "modificar_post_publicacion", "asignacion", asignacion.id,
            servicio_id=rol.servicio_id, motivo="Se quitó una guardia de un rol publicado",
        )
    session.delete(asignacion)
    session.commit()
    return Response(status_code=204)


@router.get("/mis-guardias", response_model=list[MiGuardiaOut])
def mis_guardias(
    desde: date | None = None,
    hasta: date | None = None,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    """Guardias propias de roles ya publicados (o cerrados), de todos los servicios."""
    consulta = (
        select(Asignacion, TipoTurno, RolMensual, Servicio)
        .join(Personal, Personal.id == Asignacion.personal_id)
        .join(TipoTurno, TipoTurno.id == Asignacion.tipo_turno_id)
        .join(RolMensual, RolMensual.id == Asignacion.rol_id)
        .join(Servicio, Servicio.id == RolMensual.servicio_id)
        .where(
            Personal.usuario_id == usuario.id,
            RolMensual.estado != EstadoRol.borrador.value,
        )
        .order_by(Asignacion.inicio)
    )
    if desde is not None:
        consulta = consulta.where(Asignacion.inicio >= datetime.combine(desde, datetime.min.time()))
    if hasta is not None:
        consulta = consulta.where(
            Asignacion.inicio < datetime.combine(hasta + timedelta(days=1), datetime.min.time())
        )
    return [
        MiGuardiaOut(
            id=a.id,
            servicio_id=s.id,
            servicio_nombre=s.nombre,
            rol_estado=r.estado,
            tipo_turno_nombre=t.nombre,
            color=t.color,
            inicio=a.inicio,
            fin=a.fin,
        )
        for a, t, r, s in session.exec(consulta).all()
    ]

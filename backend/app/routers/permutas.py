from fastapi import APIRouter, Depends
from sqlalchemy import or_
from sqlmodel import Session, select

from ..database import get_session
from ..deps import usuario_actual
from ..errors import ApiError
from ..models import (
    Asignacion,
    EstadoPermuta,
    EstadoRol,
    Permuta,
    Personal,
    RolMensual,
    Servicio,
    TipoTurno,
    Usuario,
)
from ..schemas.permutas import (
    GuardiaPermutaOut,
    IntercambiableOut,
    PermutaIn,
    PermutaOut,
    RechazoIn,
)
from ..services import reloj
from ..services.auditoria import registrar
from ..services.permutas import (
    ACTIVAS,
    Contexto,
    acciones_para,
    cargar,
    es_jefe_o_admin,
    exigir_condiciones,
    exigir_intercambio_valido,
    infracciones_del_intercambio,
    revalidar,
)
from ..utiles import guardar

router = APIRouter(tags=["permutas"])


# --- armado de respuestas ----------------------------------------------------


def _guardia(session: Session, asignacion: Asignacion, personal_id: int) -> GuardiaPermutaOut:
    turno = session.get(TipoTurno, asignacion.tipo_turno_id)
    personal = session.get(Personal, personal_id)
    persona = session.get(Usuario, personal.usuario_id)
    return GuardiaPermutaOut(
        asignacion_id=asignacion.id,
        personal_id=personal_id,
        personal_nombre=persona.nombre,
        tipo_turno_nombre=turno.nombre,
        color=turno.color,
        inicio=asignacion.inicio,
        fin=asignacion.fin,
    )


def _salida(session: Session, usuario: Usuario, permuta: Permuta) -> PermutaOut:
    ctx = cargar(session, permuta)
    servicio = session.get(Servicio, ctx.servicio_id)
    resolvio = (
        session.get(Usuario, permuta.resuelta_por_usuario_id)
        if permuta.resuelta_por_usuario_id
        else None
    )
    return PermutaOut(
        id=permuta.id,
        estado=permuta.estado,
        servicio_id=servicio.id,
        servicio_nombre=servicio.nombre,
        creada_en=permuta.creada_en,
        actualizada_en=permuta.actualizada_en,
        origen=_guardia(session, ctx.origen, permuta.personal_origen_id),
        destino=_guardia(session, ctx.destino, permuta.personal_destino_id),
        resuelta_por_nombre=resolvio.nombre if resolvio else None,
        motivo_resolucion=permuta.motivo_resolucion,
        acciones=acciones_para(session, usuario, ctx),
    )


def _permuta_o_404(session: Session, permuta_id: int, bloquear: bool = False) -> Permuta:
    """Con `bloquear`, la fila queda bloqueada hasta el commit y se lee su estado actual:
    así dos acciones simultáneas sobre la misma permuta se ejecutan una detrás de otra."""
    consulta = select(Permuta).where(Permuta.id == permuta_id)
    if bloquear:
        consulta = consulta.with_for_update().execution_options(populate_existing=True)
    permuta = session.exec(consulta).first()
    if permuta is None:
        raise ApiError(404, "NO_EXISTE", "La permuta no existe")
    return permuta


def _exigir_estado(permuta: Permuta, *estados: str) -> None:
    if permuta.estado not in estados:
        raise ApiError(
            409, "ESTADO_INVALIDO", f"La permuta está {permuta.estado} y no admite esta acción"
        )


def _cambiar_estado(permuta: Permuta, estado: EstadoPermuta, usuario: Usuario | None = None, motivo=None):
    permuta.estado = estado.value
    permuta.actualizada_en = reloj.ahora()
    if usuario is not None:
        permuta.resuelta_por_usuario_id = usuario.id
    if motivo is not None:
        permuta.motivo_resolucion = motivo


# --- consulta ----------------------------------------------------------------


@router.get("/permutas", response_model=list[PermutaOut])
def listar(
    estado: str | None = None,
    servicio_id: int | None = None,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    """Cada persona ve las suyas; el jefe, las de su servicio; el administrador, todas."""
    consulta = (
        select(Permuta)
        .join(Asignacion, Asignacion.id == Permuta.asignacion_origen_id)
        .join(RolMensual, RolMensual.id == Asignacion.rol_id)
        .order_by(Permuta.creada_en.desc(), Permuta.id.desc())
    )
    if not usuario.es_admin:
        mias = select(Personal.id).where(Personal.usuario_id == usuario.id)
        que_dirige = select(Personal.servicio_id).where(
            Personal.usuario_id == usuario.id,
            Personal.rol == "jefe",
            Personal.activo == True,  # noqa: E712
        )
        consulta = consulta.where(
            or_(
                Permuta.personal_origen_id.in_(mias),
                Permuta.personal_destino_id.in_(mias),
                RolMensual.servicio_id.in_(que_dirige),
            )
        )
    if estado is not None:
        consulta = consulta.where(Permuta.estado == estado)
    if servicio_id is not None:
        consulta = consulta.where(RolMensual.servicio_id == servicio_id)
    return [_salida(session, usuario, p) for p in session.exec(consulta).all()]


@router.get("/asignaciones/{asignacion_id}/intercambiables", response_model=list[IntercambiableOut])
def intercambiables(
    asignacion_id: int,
    validar: bool = False,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    """Guardias con las que se podría permutar la indicada: mismo servicio y puesto, publicadas y futuras.

    Con `validar=true` indica además si el intercambio cumpliría las reglas para las dos personas.
    """
    origen = session.get(Asignacion, asignacion_id)
    if origen is None:
        raise ApiError(404, "NO_EXISTE", "La guardia no existe")
    p_origen = session.get(Personal, origen.personal_id)
    rol = session.get(RolMensual, origen.rol_id)
    if p_origen.usuario_id != usuario.id and not es_jefe_o_admin(session, usuario, rol.servicio_id):
        raise ApiError(403, "SIN_PERMISO", "Solo podés ver las opciones de tus propias guardias")
    if rol.estado == EstadoRol.cerrado.value:
        raise ApiError(409, "ROL_CERRADO", "El rol está cerrado")
    if rol.estado != EstadoRol.publicado.value:
        raise ApiError(409, "ROL_NO_PUBLICADO", "Solo se permutan guardias de roles publicados")
    if p_origen.puesto_id is None:
        raise ApiError(422, "DATOS_INVALIDOS", "La persona no tiene un puesto asignado")
    ahora = reloj.ahora()
    if origen.inicio <= ahora:
        raise ApiError(409, "GUARDIA_PASADA", "La guardia ya empezó o ya pasó")

    en_curso = select(Permuta.asignacion_origen_id).where(Permuta.estado.in_(ACTIVAS)).union(
        select(Permuta.asignacion_destino_id).where(Permuta.estado.in_(ACTIVAS))
    )
    filas = session.exec(
        select(Asignacion, Personal, Usuario, TipoTurno)
        .join(Personal, Personal.id == Asignacion.personal_id)
        .join(Usuario, Usuario.id == Personal.usuario_id)
        .join(TipoTurno, TipoTurno.id == Asignacion.tipo_turno_id)
        .join(RolMensual, RolMensual.id == Asignacion.rol_id)
        .where(
            RolMensual.servicio_id == rol.servicio_id,
            RolMensual.estado == EstadoRol.publicado.value,
            Personal.puesto_id == p_origen.puesto_id,
            Personal.id != p_origen.id,
            Personal.activo == True,  # noqa: E712
            Asignacion.inicio > ahora,
            Asignacion.inicio != origen.inicio,
            Asignacion.id.not_in(en_curso),
        )
        .order_by(Asignacion.inicio, Usuario.nombre)
    ).all()

    resultado = []
    for candidata, p_candidata, persona, turno in filas:
        compatible, motivos = None, []
        if validar:
            infracciones = infracciones_del_intercambio(session, origen, candidata, p_origen, p_candidata)
            compatible = not infracciones
            motivos = [i.mensaje for i in infracciones]
        resultado.append(
            IntercambiableOut(
                asignacion_id=candidata.id,
                personal_id=p_candidata.id,
                personal_nombre=persona.nombre,
                tipo_turno_nombre=turno.nombre,
                color=turno.color,
                inicio=candidata.inicio,
                fin=candidata.fin,
                compatible=compatible,
                motivos=motivos,
            )
        )
    return resultado


# --- acciones ----------------------------------------------------------------


@router.post("/permutas", response_model=PermutaOut, status_code=201)
def proponer(
    datos: PermutaIn,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    origen = session.get(Asignacion, datos.asignacion_origen_id)
    destino = session.get(Asignacion, datos.asignacion_destino_id)
    if origen is None or destino is None:
        raise ApiError(404, "NO_EXISTE", "Alguna de las guardias no existe")
    p_origen = session.get(Personal, origen.personal_id)
    p_destino = session.get(Personal, destino.personal_id)
    if p_origen.usuario_id != usuario.id:
        raise ApiError(403, "SIN_PERMISO", "Solo podés proponer permutas con tus propias guardias")

    exigir_condiciones(
        origen, destino, p_origen, p_destino,
        session.get(RolMensual, origen.rol_id), session.get(RolMensual, destino.rol_id),
    )
    en_curso = session.exec(
        select(Permuta).where(
            Permuta.estado.in_(ACTIVAS),
            or_(
                Permuta.asignacion_origen_id.in_([origen.id, destino.id]),
                Permuta.asignacion_destino_id.in_([origen.id, destino.id]),
            ),
        )
    ).first()
    if en_curso:
        raise ApiError(409, "PERMUTA_EN_CURSO", "Alguna de las guardias ya tiene una permuta en curso")
    exigir_intercambio_valido(session, origen, destino, p_origen, p_destino)

    permuta = Permuta(
        asignacion_origen_id=origen.id,
        asignacion_destino_id=destino.id,
        personal_origen_id=p_origen.id,
        personal_destino_id=p_destino.id,
    )
    guardar(session, permuta)
    return _salida(session, usuario, permuta)


@router.post("/permutas/{permuta_id}/aceptar", response_model=PermutaOut)
def aceptar(
    permuta_id: int,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    permuta = _permuta_o_404(session, permuta_id, bloquear=True)
    ctx = cargar(session, permuta, bloquear=True)
    if usuario.id != ctx.p_destino.usuario_id:
        raise ApiError(403, "SIN_PERMISO", "Solo la persona a la que se le propuso puede aceptarla")
    _exigir_estado(permuta, EstadoPermuta.propuesta.value)
    revalidar(session, ctx)
    _cambiar_estado(permuta, EstadoPermuta.aceptada)
    guardar(session, permuta)
    return _salida(session, usuario, permuta)


@router.post("/permutas/{permuta_id}/aprobar", response_model=PermutaOut)
def aprobar(
    permuta_id: int,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    """Aprueba y ejecuta el intercambio, todo en una sola transacción."""
    permuta = _permuta_o_404(session, permuta_id, bloquear=True)
    ctx = cargar(session, permuta, bloquear=True)
    if not es_jefe_o_admin(session, usuario, ctx.servicio_id):
        raise ApiError(403, "SIN_PERMISO", "Solo el jefe del servicio o un administrador aprueba permutas")
    if usuario.id in ctx.participantes():
        raise ApiError(403, "SIN_PERMISO", "No podés aprobar una permuta en la que participás")
    _exigir_estado(permuta, EstadoPermuta.aceptada.value)
    revalidar(session, ctx)

    ctx.origen.personal_id, ctx.destino.personal_id = ctx.destino.personal_id, ctx.origen.personal_id
    ctx.origen.version += 1
    ctx.destino.version += 1
    _cambiar_estado(permuta, EstadoPermuta.ejecutada, usuario)
    registrar(
        session, usuario, "aprobar_permuta", "permuta", permuta.id,
        servicio_id=ctx.servicio_id, motivo="Permuta aprobada y ejecutada",
    )
    session.add_all([ctx.origen, ctx.destino, permuta])
    session.commit()
    session.refresh(permuta)
    return _salida(session, usuario, permuta)


@router.post("/permutas/{permuta_id}/rechazar", response_model=PermutaOut)
def rechazar(
    permuta_id: int,
    datos: RechazoIn | None = None,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    permuta = _permuta_o_404(session, permuta_id, bloquear=True)
    ctx = cargar(session, permuta)
    es_destinatario = usuario.id == ctx.p_destino.usuario_id
    decide = es_jefe_o_admin(session, usuario, ctx.servicio_id) and usuario.id not in ctx.participantes()
    _exigir_estado(permuta, *ACTIVAS)
    if not ((es_destinatario and permuta.estado == EstadoPermuta.propuesta.value) or decide):
        raise ApiError(403, "SIN_PERMISO", "No podés rechazar esta permuta")

    motivo = (datos.motivo.strip() if datos and datos.motivo else None) or None
    _cambiar_estado(permuta, EstadoPermuta.rechazada, usuario, motivo)
    if decide and not es_destinatario:
        registrar(
            session, usuario, "rechazar_permuta", "permuta", permuta.id,
            servicio_id=ctx.servicio_id, motivo=motivo,
        )
    guardar(session, permuta)
    return _salida(session, usuario, permuta)


@router.post("/permutas/{permuta_id}/cancelar", response_model=PermutaOut)
def cancelar(
    permuta_id: int,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    permuta = _permuta_o_404(session, permuta_id, bloquear=True)
    ctx = cargar(session, permuta)
    if usuario.id != ctx.p_origen.usuario_id:
        raise ApiError(403, "SIN_PERMISO", "Solo quien propuso la permuta puede cancelarla")
    _exigir_estado(permuta, *ACTIVAS)
    _cambiar_estado(permuta, EstadoPermuta.cancelada, usuario)
    guardar(session, permuta)
    return _salida(session, usuario, permuta)

from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from sqlmodel import Session, select

from ..database import get_session
from ..deps import requerir_admin, usuario_actual
from ..errors import ApiError
from ..models import Feriado, ParametroGeneral, ReglaServicio, Servicio, Usuario
from ..schemas.configuracion import (
    FeriadoIn,
    FeriadoOut,
    ParametrosIn,
    ParametrosOut,
    ReglaIn,
    ReglaOut,
)
from ..utiles import guardar, servicio_para

router = APIRouter(tags=["configuración"])


def obtener_parametros(session: Session) -> ParametroGeneral:
    """Devuelve la única fila de parámetros; si no existe, la crea con los valores por defecto."""
    parametros = session.exec(select(ParametroGeneral)).first()
    if parametros is None:
        parametros = ParametroGeneral()
        session.add(parametros)
        session.commit()
        session.refresh(parametros)
    return parametros


# --- reglas por servicio -----------------------------------------------------


@router.get("/servicios/{servicio_id}/reglas", response_model=ReglaOut)
def ver_reglas(
    servicio_id: int,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    servicio_para(session, usuario, servicio_id, roles=("jefe",))
    regla = session.get(ReglaServicio, servicio_id) or ReglaServicio(servicio_id=servicio_id)
    return ReglaOut(
        servicio_id=servicio_id,
        descanso_minimo_horas=regla.descanso_minimo_horas,
        tope_horas_mensuales=regla.tope_horas_mensuales,
        max_guardias_consecutivas=regla.max_guardias_consecutivas,
    )


@router.put("/servicios/{servicio_id}/reglas", response_model=ReglaOut)
def cambiar_reglas(
    servicio_id: int,
    datos: ReglaIn,
    _: Usuario = Depends(requerir_admin),
    session: Session = Depends(get_session),
):
    if session.get(Servicio, servicio_id) is None:
        raise ApiError(404, "NO_EXISTE", "El servicio no existe")
    regla = session.get(ReglaServicio, servicio_id) or ReglaServicio(servicio_id=servicio_id)
    regla.descanso_minimo_horas = datos.descanso_minimo_horas
    regla.tope_horas_mensuales = datos.tope_horas_mensuales
    regla.max_guardias_consecutivas = datos.max_guardias_consecutivas
    guardar(session, regla)
    return ReglaOut(servicio_id=servicio_id, **datos.model_dump())


# --- franja nocturna ---------------------------------------------------------


@router.get("/parametros", response_model=ParametrosOut)
def ver_parametros(
    _: Usuario = Depends(usuario_actual), session: Session = Depends(get_session)
):
    return obtener_parametros(session)


@router.put("/parametros", response_model=ParametrosOut)
def cambiar_parametros(
    datos: ParametrosIn,
    _: Usuario = Depends(requerir_admin),
    session: Session = Depends(get_session),
):
    parametros = obtener_parametros(session)
    parametros.nocturna_inicio = datos.nocturna_inicio
    parametros.nocturna_fin = datos.nocturna_fin
    guardar(session, parametros)
    return parametros


# --- feriados ----------------------------------------------------------------


@router.get("/feriados", response_model=list[FeriadoOut])
def listar_feriados(
    anio: int | None = Query(default=None, ge=1900, le=2200),
    _: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    consulta = select(Feriado).order_by(Feriado.fecha)
    if anio is not None:
        consulta = consulta.where(Feriado.fecha >= date(anio, 1, 1), Feriado.fecha <= date(anio, 12, 31))
    return session.exec(consulta).all()


@router.post("/feriados", response_model=FeriadoOut, status_code=201)
def crear_feriado(
    datos: FeriadoIn,
    _: Usuario = Depends(requerir_admin),
    session: Session = Depends(get_session),
):
    feriado = Feriado(fecha=datos.fecha, descripcion=datos.descripcion.strip())
    guardar(session, feriado, duplicado="Ya hay un feriado cargado en esa fecha")
    return feriado


@router.delete("/feriados/{feriado_id}", status_code=204)
def borrar_feriado(
    feriado_id: int,
    _: Usuario = Depends(requerir_admin),
    session: Session = Depends(get_session),
):
    feriado = session.get(Feriado, feriado_id)
    if feriado is None:
        raise ApiError(404, "NO_EXISTE", "El feriado no existe")
    session.delete(feriado)
    session.commit()
    return Response(status_code=204)

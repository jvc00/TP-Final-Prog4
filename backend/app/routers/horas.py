import calendar
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session, select

from ..database import get_session
from ..deps import usuario_actual
from ..models import Asignacion, EstadoRol, Feriado, Personal, Puesto, RolMensual, Usuario
from ..schemas.horas import HorasOut, HorasPersonaOut, HorasTotalesOut
from ..services.horas import Horas, horas_por_franja
from ..utiles import servicio_para
from .configuracion import obtener_parametros

router = APIRouter(tags=["horas"])


def _redondear(valor: float) -> float:
    return round(valor, 2)


@router.get("/servicios/{servicio_id}/horas", response_model=HorasOut)
def resumen_de_horas(
    servicio_id: int,
    anio: int = Query(ge=2000, le=2100),
    mes: int = Query(ge=1, le=12),
    personal_id: int | None = None,
    puesto_id: int | None = None,
    solo_publicados: bool = False,
    usuario: Usuario = Depends(usuario_actual),
    session: Session = Depends(get_session),
):
    """Horas por persona y categoría.

    Cada guardia se atribuye al mes en que empieza (igual que el tope mensual),
    y sus horas se clasifican tramo por tramo según la fecha de cada uno.
    """
    servicio_para(session, usuario, servicio_id, roles=("jefe",))
    parametros = obtener_parametros(session)

    primero = datetime(anio, mes, 1)
    siguiente = primero + timedelta(days=calendar.monthrange(anio, mes)[1])
    feriados = {
        f.fecha
        for f in session.exec(
            select(Feriado).where(
                Feriado.fecha >= primero.date(), Feriado.fecha <= (siguiente + timedelta(days=2)).date()
            )
        ).all()
    }

    consulta = (
        select(Asignacion, RolMensual)
        .join(RolMensual, RolMensual.id == Asignacion.rol_id)
        .where(
            RolMensual.servicio_id == servicio_id,
            Asignacion.inicio >= primero,
            Asignacion.inicio < siguiente,
        )
    )
    if solo_publicados:
        consulta = consulta.where(RolMensual.estado != EstadoRol.borrador.value)
    acumulado: dict[int, tuple[int, Horas]] = {}
    for asignacion, _rol in session.exec(consulta).all():
        horas = horas_por_franja(
            asignacion.inicio, asignacion.fin,
            parametros.nocturna_inicio, parametros.nocturna_fin, feriados,
        )
        cantidad, total = acumulado.get(asignacion.personal_id, (0, Horas()))
        total.sumar(horas)
        acumulado[asignacion.personal_id] = (cantidad + 1, total)

    filas = session.exec(
        select(Personal, Usuario, Puesto)
        .join(Usuario, Usuario.id == Personal.usuario_id)
        .outerjoin(Puesto, Puesto.id == Personal.puesto_id)
        .where(Personal.servicio_id == servicio_id)
        .order_by(Usuario.nombre)
    ).all()

    personas: list[HorasPersonaOut] = []
    totales = Horas()
    cantidad_total = 0
    for personal, persona, puesto in filas:
        if personal_id is not None and personal.id != personal_id:
            continue
        if puesto_id is not None and personal.puesto_id != puesto_id:
            continue
        if not personal.activo and personal.id not in acumulado:
            continue
        cantidad, horas = acumulado.get(personal.id, (0, Horas()))
        totales.sumar(horas)
        cantidad_total += cantidad
        personas.append(
            HorasPersonaOut(
                personal_id=personal.id,
                nombre=persona.nombre,
                puesto_nombre=puesto.nombre if puesto else None,
                guardias=cantidad,
                horas_totales=_redondear(horas.total),
                horas_diurnas=_redondear(horas.diurnas),
                horas_nocturnas=_redondear(horas.nocturnas),
                horas_feriado=_redondear(horas.feriado),
            )
        )

    return HorasOut(
        servicio_id=servicio_id,
        anio=anio,
        mes=mes,
        franja_nocturna_inicio=parametros.nocturna_inicio,
        franja_nocturna_fin=parametros.nocturna_fin,
        personas=personas,
        totales=HorasTotalesOut(
            guardias=cantidad_total,
            horas_totales=_redondear(totales.total),
            horas_diurnas=_redondear(totales.diurnas),
            horas_nocturnas=_redondear(totales.nocturnas),
            horas_feriado=_redondear(totales.feriado),
        ),
    )

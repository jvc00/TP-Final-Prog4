"""Conecta el validador puro con la base de datos."""

from datetime import datetime, timedelta

from sqlmodel import Session, select

from ..models import Asignacion, Indisponibilidad, Personal, ReglaServicio, TipoTurno, Usuario
from ..schemas.roles import AsignacionOut
from .validador import Infraccion, Intervalo, Reglas, Turno, validar


def reglas_del_servicio(session: Session, servicio_id: int) -> Reglas:
    fila = session.get(ReglaServicio, servicio_id)
    if fila is None:
        return Reglas()
    return Reglas(
        descanso_minimo_horas=fila.descanso_minimo_horas,
        tope_horas_mensuales=fila.tope_horas_mensuales,
        max_guardias_consecutivas=fila.max_guardias_consecutivas,
    )


def validar_asignacion(
    session: Session,
    personal: Personal,
    inicio: datetime,
    fin: datetime,
    excluir_ids: frozenset[int] = frozenset(),
) -> list[Infraccion]:
    """Valida una guardia nueva de `personal` contra todo lo que ya tiene la persona.

    Se miran las guardias y las indisponibilidades de la persona en todos sus
    servicios, pero con las reglas del servicio donde se asigna. Se carga el mes
    completo más un margen, para que el descanso y las consecutivas funcionen
    en los límites del mes.
    """
    reglas = reglas_del_servicio(session, personal.servicio_id)
    persona = session.get(Usuario, personal.usuario_id)

    margen = timedelta(
        days=(reglas.max_guardias_consecutivas or 0) + 2,
        hours=reglas.descanso_minimo_horas or 0,
    )
    primero_del_mes = datetime(inicio.year, inicio.month, 1)
    primero_del_siguiente = (primero_del_mes + timedelta(days=32)).replace(day=1)
    desde = min(primero_del_mes, inicio) - margen
    hasta = max(primero_del_siguiente, fin) + margen

    filas = session.exec(
        select(Asignacion)
        .join(Personal, Personal.id == Asignacion.personal_id)
        .where(
            Personal.usuario_id == personal.usuario_id,
            Asignacion.inicio >= desde,
            Asignacion.inicio < hasta,
        )
    ).all()
    existentes = [Turno(a.inicio, a.fin, a.id) for a in filas if a.id not in excluir_ids]

    licencias = session.exec(
        select(Indisponibilidad)
        .join(Personal, Personal.id == Indisponibilidad.personal_id)
        .where(
            Personal.usuario_id == personal.usuario_id,
            Indisponibilidad.desde < hasta,
            Indisponibilidad.hasta > desde,
        )
    ).all()
    indisponibilidades = [Intervalo(i.desde, i.hasta, i.motivo) for i in licencias]

    return validar(
        existentes,
        [Turno(inicio, fin)],
        reglas,
        indisponibilidades,
        persona=persona.nombre if persona else None,
    )


# --- lectura de asignaciones con nombres ------------------------------------


def consulta_asignaciones():
    return (
        select(Asignacion, Personal, Usuario, TipoTurno)
        .join(Personal, Personal.id == Asignacion.personal_id)
        .join(Usuario, Usuario.id == Personal.usuario_id)
        .join(TipoTurno, TipoTurno.id == Asignacion.tipo_turno_id)
    )


def a_salida(fila) -> AsignacionOut:
    asignacion, _personal, usuario, turno = fila
    return AsignacionOut(
        id=asignacion.id,
        rol_id=asignacion.rol_id,
        personal_id=asignacion.personal_id,
        personal_nombre=usuario.nombre,
        tipo_turno_id=asignacion.tipo_turno_id,
        tipo_turno_nombre=turno.nombre,
        color=turno.color,
        inicio=asignacion.inicio,
        fin=asignacion.fin,
        forzada=asignacion.forzada,
        motivo_forzado=asignacion.motivo_forzado,
        version=asignacion.version,
    )

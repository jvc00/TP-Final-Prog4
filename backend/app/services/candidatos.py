"""Candidatos para cubrir una guardia: quién puede tomarla sin violar reglas, por equidad de horas."""

import calendar
from collections import defaultdict
from datetime import date, datetime, timedelta

from sqlmodel import Session, select

from ..models import Asignacion, Personal, Puesto, RolMensual, TipoTurno, Usuario
from ..schemas.permutas import CandidatoOut
from .asignaciones import validar_asignacion
from .tiempo import intervalo_de_turno


def candidatos_para(
    session: Session,
    rol: RolMensual,
    fecha: date,
    turno: TipoTurno,
    puesto_id: int | None,
    incluir_no_aptos: bool,
) -> list[CandidatoOut]:
    inicio, fin = intervalo_de_turno(fecha, turno.hora_inicio, turno.hora_fin)

    consulta = (
        select(Personal, Usuario, Puesto)
        .join(Usuario, Usuario.id == Personal.usuario_id)
        .outerjoin(Puesto, Puesto.id == Personal.puesto_id)
        .where(
            Personal.servicio_id == rol.servicio_id,
            Personal.activo == True,  # noqa: E712
            Usuario.activo == True,  # noqa: E712
        )
    )
    if puesto_id is not None:
        consulta = consulta.where(Personal.puesto_id == puesto_id)
    filas = session.exec(consulta).all()
    if not filas:
        return []

    # quienes ya tienen esa guardia no son candidatos
    ya_asignados = set(
        session.exec(
            select(Asignacion.personal_id).where(
                Asignacion.personal_id.in_([p.id for p, _, _ in filas]), Asignacion.inicio == inicio
            )
        ).all()
    )

    # horas del mes de cada persona (en todos sus servicios): la medida de equidad
    primero = datetime(rol.anio, rol.mes, 1)
    siguiente = primero + timedelta(days=calendar.monthrange(rol.anio, rol.mes)[1])
    horas = defaultdict(float)
    cantidad = defaultdict(int)
    del_mes = session.exec(
        select(Asignacion, Personal.usuario_id)
        .join(Personal, Personal.id == Asignacion.personal_id)
        .where(
            Personal.usuario_id.in_([p.usuario_id for p, _, _ in filas]),
            Asignacion.inicio >= primero,
            Asignacion.inicio < siguiente,
        )
    ).all()
    for asignacion, usuario_id in del_mes:
        horas[usuario_id] += (asignacion.fin - asignacion.inicio).total_seconds() / 3600
        cantidad[usuario_id] += 1

    resultado: list[CandidatoOut] = []
    for personal, persona, puesto in filas:
        if personal.id in ya_asignados:
            continue
        infracciones = validar_asignacion(session, personal, inicio, fin)
        apto = not infracciones
        if not apto and not incluir_no_aptos:
            continue
        resultado.append(
            CandidatoOut(
                personal_id=personal.id,
                nombre=persona.nombre,
                puesto_nombre=puesto.nombre if puesto else None,
                horas_mes=round(horas[persona.id], 2),
                guardias_mes=cantidad[persona.id],
                apto=apto,
                motivos=[i.mensaje for i in infracciones],
            )
        )
    resultado.sort(key=lambda c: (not c.apto, c.horas_mes, c.guardias_mes, c.nombre))
    return resultado

"""Cobertura mínima de un rol mensual: cuántas personas faltan en cada turno y puesto."""

import calendar
from collections import Counter
from datetime import date

from sqlmodel import Session, select

from ..models import Asignacion, CoberturaMinima, Personal, Puesto, RolMensual, TipoTurno
from ..schemas.roles import CeldaCobertura


def calcular_cobertura(session: Session, rol: RolMensual) -> list[CeldaCobertura]:
    filas = session.exec(
        select(CoberturaMinima, TipoTurno, Puesto)
        .join(TipoTurno, TipoTurno.id == CoberturaMinima.tipo_turno_id)
        .join(Puesto, Puesto.id == CoberturaMinima.puesto_id)
        .where(TipoTurno.servicio_id == rol.servicio_id, TipoTurno.activo == True)  # noqa: E712
        .order_by(TipoTurno.hora_inicio, Puesto.nombre)
    ).all()

    asignadas = session.exec(
        select(Asignacion, Personal)
        .join(Personal, Personal.id == Asignacion.personal_id)
        .where(Asignacion.rol_id == rol.id)
    ).all()
    contador = Counter((a.inicio.date(), a.tipo_turno_id, p.puesto_id) for a, p in asignadas)

    celdas: list[CeldaCobertura] = []
    for dia in range(1, calendar.monthrange(rol.anio, rol.mes)[1] + 1):
        fecha = date(rol.anio, rol.mes, dia)
        for cobertura, turno, puesto in filas:
            asignados = contador[(fecha, turno.id, puesto.id)]
            requeridos = cobertura.cantidad
            if asignados >= requeridos:
                semaforo = "verde"
            elif asignados == 0:
                semaforo = "rojo"
            else:
                semaforo = "amarillo"
            celdas.append(
                CeldaCobertura(
                    fecha=fecha,
                    tipo_turno_id=turno.id,
                    tipo_turno_nombre=turno.nombre,
                    puesto_id=puesto.id,
                    puesto_nombre=puesto.nombre,
                    requeridos=requeridos,
                    asignados=asignados,
                    faltan=max(requeridos - asignados, 0),
                    semaforo=semaforo,
                )
            )
    return celdas

"""Cálculos de fechas y horas de los turnos. Sin base de datos."""

from datetime import date, datetime, time, timedelta


def intervalo_de_turno(fecha: date, hora_inicio: time, hora_fin: time) -> tuple[datetime, datetime]:
    """Devuelve (inicio, fin) de un turno que empieza en `fecha`.

    Si hora_fin <= hora_inicio, el turno termina al día siguiente
    (por ejemplo 20:00 a 08:00). Si son iguales, dura 24 horas.
    """
    inicio = datetime.combine(fecha, hora_inicio)
    fin = datetime.combine(fecha, hora_fin)
    if hora_fin <= hora_inicio:
        fin += timedelta(days=1)
    return inicio, fin

"""Cálculo de horas por franja (diurnas, nocturnas y de feriado). Sin base de datos.

Criterios acordados:
- Cada hora cae en una sola categoría. Si el día es feriado, cuenta como feriado
  aunque sea nocturna.
- Una guardia que cruza la medianoche se parte según la fecha de cada tramo.
- La franja nocturna es configurable (por ejemplo 21:00 a 06:00) y puede cruzar la medianoche.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta


@dataclass
class Horas:
    diurnas: float = 0.0
    nocturnas: float = 0.0
    feriado: float = 0.0

    @property
    def total(self) -> float:
        return self.diurnas + self.nocturnas + self.feriado

    def sumar(self, otra: "Horas") -> None:
        self.diurnas += otra.diurnas
        self.nocturnas += otra.nocturnas
        self.feriado += otra.feriado


def es_hora_nocturna(hora: time, nocturna_inicio: time, nocturna_fin: time) -> bool:
    if nocturna_inicio == nocturna_fin:  # sin franja nocturna
        return False
    if nocturna_inicio > nocturna_fin:  # cruza la medianoche, por ejemplo 21:00 a 06:00
        return hora >= nocturna_inicio or hora < nocturna_fin
    return nocturna_inicio <= hora < nocturna_fin  # dentro del mismo día


def horas_por_franja(
    inicio: datetime,
    fin: datetime,
    nocturna_inicio: time,
    nocturna_fin: time,
    feriados: set[date],
) -> Horas:
    if fin <= inicio:
        raise ValueError("El fin debe ser posterior al inicio")

    cortes = {inicio, fin}
    dia = inicio.date()
    while dia <= fin.date():
        for momento in (
            datetime.combine(dia, time.min),
            datetime.combine(dia, nocturna_inicio),
            datetime.combine(dia, nocturna_fin),
        ):
            if inicio < momento < fin:
                cortes.add(momento)
        dia += timedelta(days=1)

    resultado = Horas()
    ordenados = sorted(cortes)
    for desde, hasta in zip(ordenados, ordenados[1:]):
        horas = (hasta - desde).total_seconds() / 3600
        if desde.date() in feriados:
            resultado.feriado += horas
        elif es_hora_nocturna(desde.time(), nocturna_inicio, nocturna_fin):
            resultado.nocturnas += horas
        else:
            resultado.diurnas += horas
    return resultado

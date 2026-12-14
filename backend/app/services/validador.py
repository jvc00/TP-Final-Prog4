"""Validador de reglas de guardias.

Es una función pura: no consulta la base de datos. Quien la llama carga los
datos y se los pasa. Se usa una vez por persona.

Reglas (los criterios son los acordados en el documento del contrato):

- DESCANSO_MINIMO: horas entre el fin de una guardia y el inicio de la siguiente.
  Igual al mínimo es válido; superponerse no.
- TOPE_MENSUAL: cada guardia cuenta entera en el mes en que empieza.
- MAX_CONSECUTIVAS: días seguidos en los que empieza una guardia, aunque cambie el mes.
- INDISPONIBLE: cualquier superposición con una indisponibilidad.

Solo se informan infracciones en las que participa alguno de los turnos nuevos.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta

DESCANSO_MINIMO = "DESCANSO_MINIMO"
TOPE_MENSUAL = "TOPE_MENSUAL"
MAX_CONSECUTIVAS = "MAX_CONSECUTIVAS"
INDISPONIBLE = "INDISPONIBLE"

# El jefe puede forzar estas tres con un motivo. Una indisponibilidad no se fuerza.
FORZABLES = frozenset({DESCANSO_MINIMO, TOPE_MENSUAL, MAX_CONSECUTIVAS})


@dataclass(frozen=True)
class Turno:
    inicio: datetime
    fin: datetime
    id: int | None = None

    def __post_init__(self):
        if self.fin <= self.inicio:
            raise ValueError("El fin del turno debe ser posterior al inicio")

    @property
    def horas(self) -> float:
        return (self.fin - self.inicio).total_seconds() / 3600


@dataclass(frozen=True)
class Intervalo:
    desde: datetime
    hasta: datetime
    motivo: str | None = None


@dataclass(frozen=True)
class Reglas:
    """Un valor None desactiva esa regla."""

    descanso_minimo_horas: int | None = 12
    tope_horas_mensuales: int | None = 192
    max_guardias_consecutivas: int | None = 3


@dataclass(frozen=True)
class Infraccion:
    regla: str
    mensaje: str
    asignacion_conflicto_id: int | None = None

    def a_dict(self) -> dict:
        return {
            "regla": self.regla,
            "mensaje": self.mensaje,
            "asignacion_conflicto_id": self.asignacion_conflicto_id,
        }


def estado_http(infracciones: list[Infraccion]) -> int:
    """409 si hay una indisponibilidad; 422 si solo hay infracciones de reglas."""
    if any(i.regla == INDISPONIBLE for i in infracciones):
        return 409
    return 422 if infracciones else 200


def puede_forzarse(infracciones: list[Infraccion]) -> bool:
    return all(i.regla in FORZABLES for i in infracciones)


# --- formato de los mensajes -------------------------------------------------


def _fecha(valor: datetime) -> str:
    return valor.strftime("%d/%m %H:%M")


def _dia(valor: date) -> str:
    return valor.strftime("%d/%m")


def _horas(valor: float) -> str:
    redondeado = round(valor, 1)
    texto = str(int(redondeado)) if redondeado == int(redondeado) else f"{redondeado:.1f}".replace(".", ",")
    return texto


def _se_superponen(a_inicio: datetime, a_fin: datetime, b_inicio: datetime, b_fin: datetime) -> bool:
    return a_inicio < b_fin and b_inicio < a_fin


# --- validación --------------------------------------------------------------


def validar(
    existentes: list[Turno],
    nuevos: list[Turno],
    reglas: Reglas,
    indisponibilidades: list[Intervalo],
    *,
    persona: str | None = None,
) -> list[Infraccion]:
    """Devuelve las infracciones que provocan los turnos `nuevos`.

    `existentes`: guardias que la persona ya tiene (de todos sus servicios),
    incluyendo los días vecinos del mes anterior y del siguiente. En una permuta
    no debe incluir la guardia que la persona entrega.
    """
    ids_nuevos = {t.id for t in nuevos if t.id is not None}
    existentes = [t for t in existentes if t.id is None or t.id not in ids_nuevos]
    prefijo = f"{persona}: " if persona else ""

    infracciones: list[Infraccion] = []
    infracciones += _indisponibles(nuevos, indisponibilidades, prefijo)
    if reglas.descanso_minimo_horas is not None:
        infracciones += _descansos(existentes, nuevos, reglas.descanso_minimo_horas, prefijo)
    if reglas.tope_horas_mensuales is not None:
        infracciones += _tope_mensual(existentes, nuevos, reglas.tope_horas_mensuales, prefijo)
    if reglas.max_guardias_consecutivas is not None:
        infracciones += _consecutivas(existentes, nuevos, reglas.max_guardias_consecutivas, prefijo)
    return infracciones


def _indisponibles(nuevos, indisponibilidades, prefijo) -> list[Infraccion]:
    resultado = []
    for turno in sorted(nuevos, key=lambda t: t.inicio):
        for indis in sorted(indisponibilidades, key=lambda i: i.desde):
            if _se_superponen(turno.inicio, turno.fin, indis.desde, indis.hasta):
                motivo = f" ({indis.motivo})" if indis.motivo else ""
                resultado.append(
                    Infraccion(
                        INDISPONIBLE,
                        f"{prefijo}La guardia del {_fecha(turno.inicio)} al {_fecha(turno.fin)} "
                        f"cae en una indisponibilidad del {_fecha(indis.desde)} "
                        f"al {_fecha(indis.hasta)}{motivo}",
                    )
                )
    return resultado


def _descansos(existentes, nuevos, minimo_horas, prefijo) -> list[Infraccion]:
    minimo = timedelta(hours=minimo_horas)
    resultado = []
    nuevos_ordenados = sorted(nuevos, key=lambda t: t.inicio)

    pares: list[tuple[Turno, Turno, int | None]] = []
    for nuevo in nuevos_ordenados:
        for otro in sorted(existentes, key=lambda t: t.inicio):
            pares.append((nuevo, otro, otro.id))
    for i, nuevo in enumerate(nuevos_ordenados):
        for otro in nuevos_ordenados[i + 1 :]:
            pares.append((nuevo, otro, None))

    for a, b, conflicto_id in pares:
        primero, segundo = (a, b) if a.inicio <= b.inicio else (b, a)
        if primero.fin > segundo.inicio:
            resultado.append(
                Infraccion(
                    DESCANSO_MINIMO,
                    f"{prefijo}La guardia del {_fecha(primero.inicio)} al {_fecha(primero.fin)} "
                    f"se superpone con la del {_fecha(segundo.inicio)} al {_fecha(segundo.fin)}",
                    conflicto_id,
                )
            )
        elif segundo.inicio - primero.fin < minimo:
            descanso = (segundo.inicio - primero.fin).total_seconds() / 3600
            resultado.append(
                Infraccion(
                    DESCANSO_MINIMO,
                    f"{prefijo}Hay {_horas(descanso)} h de descanso entre la guardia que termina el "
                    f"{_fecha(primero.fin)} y la que empieza el {_fecha(segundo.inicio)}; "
                    f"el mínimo es {_horas(minimo_horas)} h",
                    conflicto_id,
                )
            )
    return sorted(resultado, key=lambda i: i.mensaje)


def _tope_mensual(existentes, nuevos, tope, prefijo) -> list[Infraccion]:
    horas_por_mes: dict[tuple[int, int], float] = defaultdict(float)
    for turno in [*existentes, *nuevos]:
        horas_por_mes[(turno.inicio.year, turno.inicio.month)] += turno.horas
    meses_con_nuevos = sorted({(t.inicio.year, t.inicio.month) for t in nuevos})

    resultado = []
    for anio, mes in meses_con_nuevos:
        total = horas_por_mes[(anio, mes)]
        if total > tope:
            resultado.append(
                Infraccion(
                    TOPE_MENSUAL,
                    f"{prefijo}Con esta guardia el total de {mes:02d}/{anio} sería de "
                    f"{_horas(total)} h y el tope mensual es {_horas(tope)} h",
                )
            )
    return resultado


def _consecutivas(existentes, nuevos, maximo, prefijo) -> list[Infraccion]:
    dias_nuevos = {t.inicio.date() for t in nuevos}
    dias = sorted({t.inicio.date() for t in [*existentes, *nuevos]})

    rachas: list[list[date]] = []
    for dia in dias:
        if rachas and dia - rachas[-1][-1] == timedelta(days=1):
            rachas[-1].append(dia)
        else:
            rachas.append([dia])

    resultado = []
    for racha in rachas:
        if len(racha) > maximo and dias_nuevos.intersection(racha):
            resultado.append(
                Infraccion(
                    MAX_CONSECUTIVAS,
                    f"{prefijo}Serían {len(racha)} días seguidos con guardia "
                    f"(del {_dia(racha[0])} al {_dia(racha[-1])}) y el máximo es {maximo}",
                )
            )
    return resultado

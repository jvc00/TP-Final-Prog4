from datetime import date, datetime, time, timedelta
from random import Random

import pytest

from app.models import Feriado, ParametroGeneral
from app.services.horas import horas_por_franja

from .ayudas import API, cabecera, escenario  # noqa: F401
from .ayudas_guardias import asignar, guardias  # noqa: F401

NOCHE = (time(21, 0), time(6, 0))


def calcular(inicio, fin, franja=NOCHE, feriados=()):
    return horas_por_franja(inicio, fin, franja[0], franja[1], set(feriados))


def tupla(horas):
    return (horas.diurnas, horas.nocturnas, horas.feriado)


# --- cálculo puro ------------------------------------------------------------


def test_guardia_de_dia_es_toda_diurna():
    horas = calcular(datetime(2027, 1, 10, 8), datetime(2027, 1, 10, 20))
    assert tupla(horas) == (12, 0, 0) and horas.total == 12


def test_guardia_nocturna_se_parte_en_diurnas_y_nocturnas():
    horas = calcular(datetime(2027, 1, 15, 20), datetime(2027, 1, 16, 8))
    # 20-21 y 06-08 diurnas; 21-24 y 00-06 nocturnas
    assert tupla(horas) == (3, 9, 0)


def test_si_el_dia_siguiente_es_feriado_esas_horas_son_de_feriado():
    horas = calcular(datetime(2027, 1, 15, 20), datetime(2027, 1, 16, 8), feriados=[date(2027, 1, 16)])
    assert tupla(horas) == (1, 3, 8)  # el tramo del 16 es feriado aunque sea de madrugada


def test_si_el_dia_de_inicio_es_feriado_solo_cuenta_ese_tramo():
    horas = calcular(datetime(2027, 1, 15, 20), datetime(2027, 1, 16, 8), feriados=[date(2027, 1, 15)])
    assert tupla(horas) == (2, 6, 4)


def test_guardia_de_24_horas():
    horas = calcular(datetime(2027, 1, 10, 8), datetime(2027, 1, 11, 8))
    assert horas.total == 24 and tupla(horas) == (15, 9, 0)


def test_franja_nocturna_distinta():
    horas = calcular(datetime(2027, 1, 15, 20), datetime(2027, 1, 16, 8), franja=(time(22), time(5)))
    assert tupla(horas) == (5, 7, 0)  # 20-22 y 05-08 diurnas; 22-24 y 00-05 nocturnas


def test_franja_nocturna_dentro_del_mismo_dia():
    horas = calcular(datetime(2027, 1, 10, 0), datetime(2027, 1, 10, 12), franja=(time(0), time(6)))
    assert tupla(horas) == (6, 6, 0)


def test_sin_franja_nocturna_si_inicio_y_fin_son_iguales():
    horas = calcular(datetime(2027, 1, 15, 20), datetime(2027, 1, 16, 8), franja=(time(21), time(21)))
    assert tupla(horas) == (12, 0, 0)


def test_guardia_que_cruza_de_mes_y_de_anio():
    horas = calcular(
        datetime(2026, 12, 31, 20), datetime(2027, 1, 1, 8), feriados=[date(2027, 1, 1)]
    )
    assert tupla(horas) == (1, 3, 8)


def test_un_turno_invalido_da_error():
    with pytest.raises(ValueError):
        calcular(datetime(2027, 1, 10, 8), datetime(2027, 1, 10, 8))


def test_la_suma_de_categorias_siempre_es_la_duracion():
    azar = Random(7)
    for _ in range(300):
        inicio = datetime(2027, 1, 1) + timedelta(minutes=azar.randrange(0, 60 * 24 * 40))
        fin = inicio + timedelta(minutes=azar.randrange(1, 60 * 30))
        franja = (time(azar.randrange(24), azar.choice([0, 30])), time(azar.randrange(24), azar.choice([0, 30])))
        feriados = {date(2027, 1, azar.randrange(1, 28)) for _ in range(5)}
        horas = horas_por_franja(inicio, fin, franja[0], franja[1], feriados)
        assert horas.total == pytest.approx((fin - inicio).total_seconds() / 3600)


# --- endpoint ----------------------------------------------------------------


def resumen(client, e, cabeceras=None, consulta="?anio=2027&mes=1"):
    return client.get(f"{API}/servicios/{e.central.id}/horas{consulta}", headers=cabeceras or e.jefa_central)


def por_nombre(respuesta):
    return {p["nombre"]: p for p in respuesta.json()["personas"]}


def test_resumen_de_horas_por_persona(client, guardias, session):
    session.add(Feriado(fecha=date(2027, 1, 16), descripcion="Feriado de prueba"))
    session.commit()
    asignar(client, guardias, guardias.juan_c, guardias.noche, 15)
    asignar(client, guardias, guardias.juan_c, guardias.dia, 10)

    r = resumen(client, guardias)
    assert r.status_code == 200
    personas = por_nombre(r)
    juan = personas["Juan Pérez"]
    assert juan["guardias"] == 2 and juan["puesto_nombre"] == "Médico"
    assert (juan["horas_diurnas"], juan["horas_nocturnas"], juan["horas_feriado"]) == (13, 3, 8)
    assert juan["horas_totales"] == 24
    assert personas["Lucía Fernández"]["guardias"] == 0  # figuran aunque no tengan guardias
    assert r.json()["totales"]["horas_totales"] == 24 and r.json()["totales"]["guardias"] == 2
    assert r.json()["franja_nocturna_inicio"] == "21:00:00"


def test_una_guardia_cuenta_en_el_mes_en_que_empieza(client, guardias, session):
    session.add(Feriado(fecha=date(2027, 2, 1), descripcion="Feriado de prueba"))
    session.commit()
    asignar(client, guardias, guardias.juan_c, guardias.noche, 31)  # termina el 1 de febrero
    enero = por_nombre(resumen(client, guardias))["Juan Pérez"]
    assert (enero["horas_diurnas"], enero["horas_nocturnas"], enero["horas_feriado"]) == (1, 3, 8)
    febrero = por_nombre(resumen(client, guardias, consulta="?anio=2027&mes=2"))["Juan Pérez"]
    assert febrero["guardias"] == 0


def test_filtros_por_puesto_y_por_persona(client, guardias):
    por_puesto = resumen(client, guardias, consulta=f"?anio=2027&mes=1&puesto_id={guardias.medico.id}")
    assert set(por_nombre(por_puesto)) == {"Juan Pérez", "Lucía Fernández"}
    por_persona = resumen(client, guardias, consulta=f"?anio=2027&mes=1&personal_id={guardias.carlos_c.id}")
    assert set(por_nombre(por_persona)) == {"Carlos Díaz"}


def test_solo_publicados_deja_afuera_los_borradores(client, guardias):
    asignar(client, guardias, guardias.juan_c, guardias.dia, 10)
    todos = por_nombre(resumen(client, guardias))["Juan Pérez"]
    publicados = por_nombre(resumen(client, guardias, consulta="?anio=2027&mes=1&solo_publicados=true"))["Juan Pérez"]
    assert todos["guardias"] == 1 and publicados["guardias"] == 0


def test_cambiar_la_franja_nocturna_cambia_el_resumen(client, guardias, session):
    asignar(client, guardias, guardias.juan_c, guardias.noche, 15)
    client.put(f"{API}/parametros", json={"nocturna_inicio": "20:00", "nocturna_fin": "08:00"}, headers=guardias.admin)
    juan = por_nombre(resumen(client, guardias))["Juan Pérez"]
    assert (juan["horas_diurnas"], juan["horas_nocturnas"]) == (0, 12)


def test_permisos_del_resumen(client, guardias, token_de):
    assert resumen(client, guardias, cabeceras=guardias.jefa_pediatria).status_code == 403
    assert resumen(client, guardias, cabeceras=cabecera(token_de(guardias.lucia.email))).status_code == 403
    assert resumen(client, guardias, cabeceras=guardias.admin).status_code == 200
    assert client.get(f"{API}/servicios/{guardias.central.id}/horas?anio=2027&mes=1").status_code == 401


def test_el_mes_y_el_anio_son_obligatorios(client, guardias):
    assert resumen(client, guardias, consulta="").status_code == 422
    assert resumen(client, guardias, consulta="?anio=2027&mes=13").status_code == 422

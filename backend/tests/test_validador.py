from datetime import date, datetime, time

import pytest

from app.services.tiempo import intervalo_de_turno
from app.services.validador import (
    DESCANSO_MINIMO,
    INDISPONIBLE,
    MAX_CONSECUTIVAS,
    TOPE_MENSUAL,
    Infraccion,
    Intervalo,
    Reglas,
    Turno,
    estado_http,
    puede_forzarse,
    validar,
)

REGLAS = Reglas(descanso_minimo_horas=12, tope_horas_mensuales=192, max_guardias_consecutivas=3)


def turno(dia, hora_inicio, dia_fin, hora_fin, id=None, mes=1, anio=2027, mes_fin=None, anio_fin=None):
    return Turno(
        datetime(anio, mes, dia, hora_inicio),
        datetime(anio_fin or anio, mes_fin or mes, dia_fin, hora_fin),
        id,
    )


def dia_completo(dia, mes=1, anio=2027, id=None):
    """Guardia de 12 horas de 08:00 a 20:00."""
    return turno(dia, 8, dia, 20, id=id, mes=mes, anio=anio)


def nombres(infracciones):
    return [i.regla for i in infracciones]


# --- intervalo de un turno ---------------------------------------------------


def test_turno_diurno_termina_el_mismo_dia():
    inicio, fin = intervalo_de_turno(date(2027, 1, 15), time(8), time(20))
    assert (inicio, fin) == (datetime(2027, 1, 15, 8), datetime(2027, 1, 15, 20))


def test_turno_nocturno_cruza_la_medianoche():
    inicio, fin = intervalo_de_turno(date(2027, 1, 15), time(20), time(8))
    assert fin == datetime(2027, 1, 16, 8)


def test_turno_que_cruza_el_fin_de_mes_y_de_anio():
    _, fin = intervalo_de_turno(date(2026, 12, 31), time(20), time(8))
    assert fin == datetime(2027, 1, 1, 8)


def test_turno_con_inicio_igual_al_fin_dura_24_horas():
    inicio, fin = intervalo_de_turno(date(2027, 1, 15), time(8), time(8))
    assert (fin - inicio).total_seconds() == 24 * 3600


def test_un_turno_con_fin_anterior_al_inicio_es_invalido():
    with pytest.raises(ValueError):
        Turno(datetime(2027, 1, 15, 20), datetime(2027, 1, 15, 8))


# --- descanso mínimo ---------------------------------------------------------


def test_descanso_exacto_es_valido():
    existente = turno(15, 0, 15, 6, id=1)
    assert validar([existente], [turno(15, 18, 15, 23)], REGLAS, []) == []


def test_descanso_menor_al_minimo_informa_el_conflicto():
    existente = turno(15, 0, 15, 6, id=41)
    resultado = validar([existente], [turno(15, 17, 15, 23)], REGLAS, [])
    assert nombres(resultado) == [DESCANSO_MINIMO]
    assert resultado[0].asignacion_conflicto_id == 41
    assert "11 h de descanso" in resultado[0].mensaje
    assert "mínimo es 12 h" in resultado[0].mensaje


def test_el_descanso_se_controla_tambien_hacia_atras():
    existente = turno(15, 20, 16, 8, id=7)
    nuevo = turno(15, 0, 15, 12)  # termina 12:00 y la otra empieza 20:00: 8 h
    resultado = validar([existente], [nuevo], REGLAS, [])
    assert nombres(resultado) == [DESCANSO_MINIMO]
    assert resultado[0].asignacion_conflicto_id == 7


def test_turno_nocturno_que_cruza_medianoche_y_descanso():
    existente = turno(15, 20, 16, 8, id=3)
    corto = turno(16, 14, 16, 22)  # 6 h después de las 08:00
    suficiente = turno(16, 20, 17, 8)  # 12 h después
    assert nombres(validar([existente], [corto], REGLAS, [])) == [DESCANSO_MINIMO]
    assert validar([existente], [suficiente], REGLAS, []) == []


def test_descanso_entre_el_fin_de_un_mes_y_el_inicio_del_siguiente():
    existente = turno(31, 20, 1, 8, id=5, mes=1, mes_fin=2)
    corto = turno(1, 14, 1, 22, mes=2)
    assert nombres(validar([existente], [corto], REGLAS, [])) == [DESCANSO_MINIMO]
    assert validar([existente], [turno(1, 20, 2, 8, mes=2, mes_fin=2)], REGLAS, []) == []


def test_descanso_entre_un_anio_y_el_siguiente():
    existente = turno(31, 20, 1, 8, id=5, mes=12, anio=2026, mes_fin=1, anio_fin=2027)
    corto = turno(1, 12, 1, 20, mes=1, anio=2027)
    assert nombres(validar([existente], [corto], REGLAS, [])) == [DESCANSO_MINIMO]


def test_superponerse_es_una_infraccion_de_descanso():
    existente = turno(15, 8, 15, 20, id=9)
    resultado = validar([existente], [turno(15, 18, 16, 6)], REGLAS, [])
    assert nombres(resultado) == [DESCANSO_MINIMO]
    assert "se superpone" in resultado[0].mensaje
    assert resultado[0].asignacion_conflicto_id == 9


def test_dos_turnos_nuevos_se_controlan_entre_si():
    resultado = validar([], [dia_completo(15), turno(16, 0, 16, 6)], REGLAS, [])
    assert nombres(resultado) == [DESCANSO_MINIMO]
    assert resultado[0].asignacion_conflicto_id is None


def test_un_turno_con_el_mismo_id_que_uno_existente_no_choca_consigo_mismo():
    editado = turno(15, 8, 15, 20, id=4)
    assert validar([turno(15, 8, 15, 18, id=4)], [editado], REGLAS, []) == []


def test_no_se_informan_infracciones_entre_turnos_existentes():
    existentes = [turno(10, 8, 10, 20, id=1), turno(10, 21, 10, 23, id=2)]
    assert validar(existentes, [dia_completo(20)], REGLAS, []) == []


def test_el_descanso_desactivado_no_se_controla():
    reglas = Reglas(descanso_minimo_horas=None)
    assert validar([turno(15, 0, 15, 6)], [turno(15, 7, 15, 12)], reglas, []) == []


# --- tope mensual ------------------------------------------------------------


def guardias_de_12(cantidad, mes=1):
    return [dia_completo(1 + 2 * i, mes=mes, id=100 + i) for i in range(cantidad)]


def test_llegar_justo_al_tope_es_valido():
    existentes = guardias_de_12(15)  # 180 h
    assert validar(existentes, [dia_completo(31)], REGLAS, []) == []


def test_superar_el_tope_informa_el_total():
    existentes = guardias_de_12(16)  # 192 h, días impares
    resultado = validar(existentes, [dia_completo(2)], Reglas(max_guardias_consecutivas=None), [])
    assert nombres(resultado) == [TOPE_MENSUAL]
    assert "204 h" in resultado[0].mensaje and "192 h" in resultado[0].mensaje
    assert "01/2027" in resultado[0].mensaje


def test_una_guardia_cuenta_entera_en_el_mes_en_que_empieza():
    existentes = guardias_de_12(16)  # enero: 192 h
    nuevo = turno(31, 20, 1, 8, mes=1, mes_fin=2)  # empieza en enero
    reglas = Reglas(descanso_minimo_horas=None, max_guardias_consecutivas=None)
    assert nombres(validar(existentes, [nuevo], reglas, [])) == [TOPE_MENSUAL]
    de_febrero = turno(1, 20, 2, 8, mes=2, mes_fin=2)
    assert validar(existentes, [de_febrero], reglas, []) == []


def test_cada_mes_tiene_su_propio_tope():
    existentes = guardias_de_12(16, mes=1)
    reglas = Reglas(descanso_minimo_horas=None, max_guardias_consecutivas=None)
    assert validar(existentes, [dia_completo(1, mes=2)], reglas, []) == []


def test_el_tope_desactivado_no_se_controla():
    reglas = Reglas(descanso_minimo_horas=None, tope_horas_mensuales=None, max_guardias_consecutivas=None)
    existentes = guardias_de_12(15)  # 180 h
    assert validar(existentes, [turno(31, 0, 31, 23)], reglas, []) == []  # 203 h en total


# --- guardias consecutivas ---------------------------------------------------


def con_dias(*dias, mes=1):
    return [turno(d, 8, d, 12, id=200 + d, mes=mes) for d in dias]


def test_tres_dias_seguidos_es_valido_y_cuatro_no():
    assert validar(con_dias(14, 15), [turno(16, 8, 16, 12)], REGLAS, []) == []
    resultado = validar(con_dias(14, 15, 16), [turno(17, 8, 17, 12)], REGLAS, [])
    assert nombres(resultado) == [MAX_CONSECUTIVAS]
    assert "4 días seguidos" in resultado[0].mensaje
    assert "del 14/01 al 17/01" in resultado[0].mensaje


def test_un_dia_libre_corta_la_racha():
    assert validar(con_dias(14, 15, 16), [turno(18, 8, 18, 12)], REGLAS, []) == []


def test_un_turno_nuevo_puede_unir_dos_rachas():
    resultado = validar(con_dias(13, 14, 16, 17), [turno(15, 8, 15, 12)], REGLAS, [])
    assert nombres(resultado) == [MAX_CONSECUTIVAS]
    assert "5 días seguidos" in resultado[0].mensaje


def test_dos_guardias_el_mismo_dia_cuentan_como_un_dia():
    existentes = con_dias(14, 15) + [turno(15, 18, 15, 20, id=300)]
    assert validar(existentes, [turno(16, 8, 16, 12)], REGLAS, []) == []


def test_la_racha_cruza_el_cambio_de_mes():
    existentes = con_dias(30, 31)
    nuevos = [turno(1, 8, 1, 12, mes=2), turno(2, 8, 2, 12, mes=2)]
    resultado = validar(existentes, nuevos, REGLAS, [])
    assert nombres(resultado) == [MAX_CONSECUTIVAS]
    assert "4 días seguidos" in resultado[0].mensaje


def test_una_racha_ya_excedida_lejos_del_nuevo_turno_no_se_informa():
    existentes = con_dias(1, 2, 3, 4, 5)
    assert validar(existentes, [turno(20, 8, 20, 12)], REGLAS, []) == []


def test_las_consecutivas_desactivadas_no_se_controlan():
    reglas = Reglas(max_guardias_consecutivas=None)
    assert validar(con_dias(14, 15, 16), [turno(17, 8, 17, 12)], reglas, []) == []


# --- indisponibilidades ------------------------------------------------------


def licencia(desde, hasta, motivo="Licencia por vacaciones"):
    return Intervalo(desde, hasta, motivo)


def test_guardia_dentro_de_una_licencia():
    resultado = validar(
        [], [turno(15, 8, 15, 20)], REGLAS, [licencia(datetime(2027, 1, 10), datetime(2027, 1, 20))]
    )
    assert nombres(resultado) == [INDISPONIBLE]
    assert "Licencia por vacaciones" in resultado[0].mensaje


def test_superposicion_parcial_con_la_indisponibilidad():
    resultado = validar(
        [], [turno(15, 20, 16, 8)], REGLAS, [licencia(datetime(2027, 1, 16, 6), datetime(2027, 1, 18))]
    )
    assert nombres(resultado) == [INDISPONIBLE]


def test_tocarse_en_el_borde_no_es_superposicion():
    indisponible = licencia(datetime(2027, 1, 15, 20), datetime(2027, 1, 18))
    assert validar([], [turno(15, 8, 15, 20)], REGLAS, [indisponible]) == []


def test_guardia_sin_relacion_con_la_indisponibilidad():
    indisponible = licencia(datetime(2027, 2, 1), datetime(2027, 2, 5))
    assert validar([], [turno(15, 8, 15, 20)], REGLAS, [indisponible]) == []


# --- varias reglas y utilidades ----------------------------------------------


def test_varias_infracciones_a_la_vez_salen_en_orden_fijo():
    existentes = [
        turno(14, 8, 14, 12, id=1),
        turno(15, 8, 15, 12, id=2),
        turno(16, 8, 16, 23, id=3),
    ]
    nuevo = turno(17, 0, 17, 6)  # solo 1 h después de la última guardia
    resultado = validar(
        existentes,
        [nuevo],
        Reglas(descanso_minimo_horas=12, tope_horas_mensuales=10, max_guardias_consecutivas=3),
        [licencia(datetime(2027, 1, 17), datetime(2027, 1, 18))],
    )
    assert nombres(resultado) == [INDISPONIBLE, DESCANSO_MINIMO, TOPE_MENSUAL, MAX_CONSECUTIVAS]


def test_el_nombre_de_la_persona_encabeza_los_mensajes():
    resultado = validar(
        [turno(15, 0, 15, 6, id=1)], [turno(15, 10, 15, 14)], REGLAS, [], persona="María Gómez"
    )
    assert resultado[0].mensaje.startswith("María Gómez: ")


def test_estado_http_segun_las_infracciones():
    descanso = Infraccion(DESCANSO_MINIMO, "x")
    indisponible = Infraccion(INDISPONIBLE, "x")
    assert estado_http([]) == 200
    assert estado_http([descanso]) == 422
    assert estado_http([descanso, indisponible]) == 409


def test_solo_se_pueden_forzar_las_reglas_y_no_la_indisponibilidad():
    assert puede_forzarse([Infraccion(DESCANSO_MINIMO, "x"), Infraccion(TOPE_MENSUAL, "x")])
    assert not puede_forzarse([Infraccion(DESCANSO_MINIMO, "x"), Infraccion(INDISPONIBLE, "x")])


def test_rendimiento_un_mes_completo_de_una_persona_es_instantaneo():
    existentes = [turno(d, 8, d, 12, id=d) for d in range(1, 31)]
    import time as reloj

    inicio = reloj.perf_counter()
    for _ in range(200):  # unas 6.000 validaciones de turnos
        validar(existentes, [turno(31, 8, 31, 12)], REGLAS, [])
    assert reloj.perf_counter() - inicio < 2

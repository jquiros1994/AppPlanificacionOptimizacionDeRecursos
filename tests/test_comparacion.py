"""Comparación de ejecuciones (RF-09), tabla por actividad (RF-04) y tiempos del genético (RF-05)."""

import json
import os
import pickle
import subprocess
import sys
from dataclasses import replace
from datetime import datetime, timedelta
from functools import partial
from pathlib import Path

import pytest

from planificador.algoritmos import (
    AlgoritmoBase, AlgoritmoGenetico, ConfiguracionGenetica, evaluar_genetico,
)
from planificador.algoritmos.comparacion import (
    MetricasEjecucion, comparar, como_texto, metricas_de_registro,
)
from planificador.algoritmos.resultado import tabla_actividades, tabla_como_texto
from planificador.dominio import (
    Actividad, Asignacion, Escenario, EstadoActividad, Intervalo, Planificacion, Prioridad,
    Recurso, TipoRecurso, ValidacionError,
)
from planificador.escenarios import ConfiguracionEscenario, generar_escenario
from planificador.paralelo import ConfiguracionParalela, comparar_ejecuciones
from planificador.persistencia import (
    EscenarioGuardado, RepositorioEjecuciones, registro_de_base, registro_de_genetico,
)

RAIZ = Path(__file__).resolve().parent.parent
INICIO = datetime(2026, 11, 2, 8)


def _metricas(etiqueta="A", **cambios) -> MetricasEjecucion:
    valores = dict(
        etiqueta=etiqueta, algoritmo="greedy", huella_escenario="h1",
        horizonte=(INICIO, INICIO + timedelta(days=1)), factible=True, asignadas=90, pendientes=10,
        costo=100_000.0, horas_retraso=20.0, recursos_usados=10, utilizacion_media=0.5,
        violaciones={}, segundos=1.0, aptitud=1_000.0,
    )
    valores.update(cambios)
    return MetricasEjecucion(**valores)


# --- Ejemplos de RF-09 ----------------------------------------------------------

def test_rf09_costo_de_100000_a_90000_es_una_reduccion_de_10_por_ciento():
    comparacion = comparar(_metricas("Inicial"), _metricas("Genético", costo=90_000.0, aptitud=900.0))
    costo = comparacion.fila("costo")
    assert (costo.diferencia, costo.porcentaje, costo.juicio) == (-10_000.0, -10.0, "mejoró")
    assert comparacion.veredicto == "mejoró"
    assert "reduce el costo en 10,000.00 (10.00 %)" in comparacion.interpretacion


def test_rf09_menos_costo_con_menos_actividades_no_es_globalmente_mejor():
    inicial = _metricas("Inicial")
    genetico = _metricas("Genético", costo=90_000.0, asignadas=70, pendientes=30, aptitud=950.0)
    comparacion = comparar(inicial, genetico)
    assert comparacion.veredicto == "intercambio"
    assert comparacion.fila("costo").juicio == "mejoró"
    assert comparacion.fila("asignadas").juicio == "empeoró"
    texto = comparacion.interpretacion
    assert "asigna 70 actividades en vez de 90" in texto and "reduce el costo" in texto
    assert "globalmente mejor solo por su costo" in texto


def test_ahorro_con_mas_retraso_se_muestra_como_intercambio():
    comparacion = comparar(_metricas(), _metricas("G", costo=90_000.0, horas_retraso=35.0))
    assert comparacion.veredicto == "intercambio"
    assert "aumenta el retraso en 15.00 h" in comparacion.interpretacion


def test_sin_diferencias_el_resultado_no_cambio():
    comparacion = comparar(_metricas(), _metricas("G"))
    assert comparacion.veredicto == "sin cambios"
    assert {f.juicio for f in comparacion.filas} == {"sin cambio"}


def test_base_cero_no_calcula_porcentaje_y_lo_indica():
    comparacion = comparar(_metricas(costo=0.0), _metricas("G", costo=5_000.0))
    costo = comparacion.fila("costo")
    assert (costo.diferencia, costo.porcentaje) == (5_000.0, None)
    linea = next(l for l in como_texto(comparacion).splitlines() if l.startswith("Costo acumulado"))
    assert "n/d" in linea
    assert comparacion.veredicto == "empeoró"


def test_una_solucion_con_conflictos_nunca_es_mejor_aunque_sea_mas_barata():
    comparacion = comparar(
        _metricas(), _metricas("G", factible=False, costo=1.0, violaciones={"CAPACIDAD": 2}),
    )
    assert comparacion.veredicto == "empeoró"
    assert comparacion.fila("factible").juicio == "empeoró"
    assert comparacion.fila("violaciones:CAPACIDAD").segunda == 2
    inversa = comparar(_metricas(factible=False), _metricas("G"))
    assert inversa.veredicto == "mejoró"


@pytest.mark.parametrize("cambio, texto", [
    ({"huella_escenario": "otra"}, "escenarios no son equivalentes"),
    ({"horizonte": (INICIO, INICIO + timedelta(days=3))}, "horizontes"),
])
def test_entradas_no_equivalentes_advierten_que_la_comparacion_no_es_valida(cambio, texto):
    comparacion = comparar(_metricas("Inicial"), _metricas("Genético", costo=1.0, **cambio))
    assert not comparacion.valida and comparacion.veredicto == "no válida"
    assert texto in comparacion.advertencias[0]
    assert "mejor" not in comparacion.interpretacion
    assert {f.juicio for f in comparacion.filas} <= {"sin cambio", "informativa"}
    assert como_texto(comparacion).startswith("ADVERTENCIA")


def test_tiempo_y_recursos_son_informativos_y_no_deciden_el_veredicto():
    comparacion = comparar(_metricas(), _metricas("G", segundos=50.0, recursos_usados=3, utilizacion_media=0.9))
    assert comparacion.veredicto == "sin cambios"
    assert comparacion.fila("segundos").juicio == "informativa"


def test_la_tabla_incluye_las_violaciones_por_regla_y_es_serializable():
    comparacion = comparar(
        _metricas(violaciones={"CAPACIDAD": 1}), _metricas("G", violaciones={"DEPENDENCIAS": 2}),
    )
    claves = [f.clave for f in comparacion.filas]
    assert "violaciones:CAPACIDAD" in claves and "violaciones:DEPENDENCIAS" in claves
    assert json.loads(json.dumps(comparacion.a_dict()))["veredicto"] == "empeoró"
    assert "Violaciones CAPACIDAD" in como_texto(comparacion)


# --- Con ejecuciones reales -----------------------------------------------------

@pytest.fixture(scope="module")
def corrida():
    generado = generar_escenario(ConfiguracionEscenario(tamano="pequeno", semilla=2026))
    fuente = EscenarioGuardado.desde_generado(generado)
    resultado = AlgoritmoGenetico(generado.escenario, ConfiguracionGenetica(), generado.horizonte).ejecutar()
    return fuente, resultado, registro_de_base(resultado.base, fuente), registro_de_genetico(resultado, fuente)


def test_comparar_greedy_y_genetico_del_escenario_pequeno_reproduce_el_excel(corrida):
    _, resultado, inicial, genetico = corrida
    comparacion = comparar(metricas_de_registro(inicial, "Inicial"), metricas_de_registro(genetico, "Genético"))
    assert comparacion.valida and comparacion.veredicto == "mejoró"
    assert comparacion.fila("costo").diferencia == 0
    retraso = comparacion.fila("horas_retraso")
    assert (retraso.primera, retraso.segunda, retraso.diferencia) == (94.25, 73.25, -21.0)
    assert (comparacion.fila("asignadas").primera, comparacion.fila("pendientes").primera) == (18, 2)
    assert comparacion.fila("factible").segunda is True


def test_metricas_de_registro_calcula_recursos_utilizacion_violaciones_y_tiempos(corrida):
    fuente, resultado, inicial, genetico = corrida
    metricas = metricas_de_registro(genetico)
    assert metricas.etiqueta == "genetico" and metricas.algoritmo == "genetico"
    assert metricas.huella_escenario == fuente.huella
    assert 0 < metricas.recursos_usados <= 4
    assert 0 < metricas.utilizacion_media < 1
    assert metricas.violaciones == {} and metricas.factible
    assert metricas.segundos == resultado.segundos
    assert metricas_de_registro(inicial).segundos == resultado.base.segundos


def test_la_comparacion_de_ejecuciones_guardadas_es_la_misma_que_la_de_las_recien_hechas(tmp_path, corrida):
    _, _, inicial, genetico = corrida
    repositorio = RepositorioEjecuciones(tmp_path)
    guardadas = [repositorio.guardar(inicial), repositorio.guardar(genetico)]
    reabiertas = [RepositorioEjecuciones(tmp_path).abrir(g.id) for g in guardadas]
    vivas = comparar(metricas_de_registro(inicial, "I"), metricas_de_registro(genetico, "G"))
    reabierta = comparar(metricas_de_registro(reabiertas[0], "I"), metricas_de_registro(reabiertas[1], "G"))
    assert vivas.a_dict() == reabierta.a_dict()


def test_ejecuciones_de_escenarios_distintos_no_son_comparables(corrida):
    _, _, inicial, _ = corrida
    otro = generar_escenario(ConfiguracionEscenario(tamano="pequeno", semilla=2027))
    ajeno = registro_de_base(AlgoritmoBase(otro.escenario, otro.horizonte).ejecutar(), otro)
    assert not comparar(metricas_de_registro(inicial), metricas_de_registro(ajeno)).valida


def test_un_escenario_editado_cambia_la_huella_y_la_comparacion_lo_detecta(corrida):
    _, _, inicial, _ = corrida
    editado = generar_escenario(ConfiguracionEscenario(tamano="pequeno", semilla=2026))
    editado.escenario.editar_recurso("R002", costo_hora=1)
    registro = registro_de_base(AlgoritmoBase(editado.escenario, editado.horizonte).ejecutar(), editado)
    assert not comparar(metricas_de_registro(inicial), metricas_de_registro(registro)).valida


def test_caso_del_escenario_grande_el_genetico_asigna_mas_pero_cuesta_mas():
    generado = generar_escenario(ConfiguracionEscenario(tamano="grande", semilla=2026))
    fuente = EscenarioGuardado.desde_generado(generado)
    configuracion = ConfiguracionGenetica(poblacion=10, generaciones=6, paciencia=None)
    resultado = AlgoritmoGenetico(generado.escenario, configuracion, generado.horizonte).ejecutar()
    comparacion = comparar(
        metricas_de_registro(registro_de_base(resultado.base, fuente), "Inicial"),
        metricas_de_registro(registro_de_genetico(resultado, fuente), "Genético"),
    )
    assert comparacion.veredicto == "intercambio"
    assert comparacion.fila("asignadas").juicio == "mejoró" and comparacion.fila("costo").juicio == "empeoró"
    assert "globalmente" in comparacion.interpretacion


# --- Tabla por actividad (RF-04) ------------------------------------------------

def _hora(h):
    return INICIO + timedelta(hours=h)


def _mini_escenario():
    recurso = Recurso("R001", "R", TipoRecurso.HUMANO, 2, 100.0, frozenset({"x"}),
                      (Intervalo(_hora(0), _hora(9)),))
    def actividad(aid, estado=EstadoActividad.PENDIENTE, limite=9):
        return Actividad(aid, aid, 2, Prioridad.MEDIA, _hora(0), _hora(limite), frozenset({"x"}), 1,
                         frozenset(), estado)
    return Escenario({"R001": recurso}, {a.id: a for a in (
        actividad("A001", limite=1), actividad("A002"), actividad("A003"),
        actividad("A004", EstadoActividad.COMPLETADA),
    )})


def test_tabla_muestra_costo_retraso_estado_y_motivo_de_cada_actividad():
    escenario = _mini_escenario()
    plan = Planificacion((Asignacion("A001", frozenset({"R001"}), Intervalo(_hora(0), _hora(2))),
                          Asignacion("A002", frozenset({"R001"}), Intervalo(_hora(2), _hora(4)))), "x")
    filas = tabla_actividades(plan, escenario, {"A003": "no hay horario con recursos suficientes"})
    assert [(f.actividad_id, f.estado) for f in filas] == [
        ("A001", "asignada"), ("A002", "asignada"), ("A003", "pendiente")]
    a001, a002, a003 = filas
    assert (a001.costo, a001.retraso_horas, a001.recursos) == (200.0, 1.0, ("R001",))
    assert (a002.costo, a002.retraso_horas) == (200.0, 0.0)
    assert a003.motivo == "no hay horario con recursos suficientes" and a003.inicio is None
    texto = tabla_como_texto(filas)
    assert "asignada" in texto and "pendiente: no hay horario" in texto and "A004" not in texto


def test_tabla_sin_motivo_registrado_y_asignaciones_duplicadas_son_visibles():
    escenario = _mini_escenario()
    doble = Planificacion(tuple(
        Asignacion("A001", frozenset({"R001"}), Intervalo(_hora(i), _hora(i + 2))) for i in (0, 3)), "x")
    filas = tabla_actividades(doble, escenario, {})
    assert [f.actividad_id for f in filas].count("A001") == 2
    assert next(f for f in filas if f.actividad_id == "A002").motivo == "sin motivo registrado"


def test_tabla_del_registro_coincide_con_el_resultado_del_algoritmo(corrida):
    fuente, resultado, _, genetico = corrida
    filas = genetico.tabla_actividades()
    asignadas = {f.actividad_id for f in filas if f.estado == "asignada"}
    assert asignadas == {a.actividad_id for a in resultado.planificacion.asignaciones}
    assert {f.actividad_id: f.motivo for f in filas if f.estado == "pendiente"} == resultado.pendientes
    assert sum(f.costo for f in filas) == pytest.approx(resultado.aptitud.costo)
    assert sum(f.retraso_horas for f in filas) == pytest.approx(resultado.aptitud.horas_retraso)
    assert json.loads(json.dumps([f.a_dict() for f in filas]))[0]["actividad_id"] == "A001"


# --- Criterio de orden del algoritmo inicial (RF-04) ----------------------------

def test_criterio_de_orden_desempata_siempre_por_id_y_cambia_el_resultado():
    escenario = generar_escenario(ConfiguracionEscenario(tamano="pequeno", semilla=2026)).escenario
    por_prioridad = AlgoritmoBase.orden(escenario, "prioridad")
    por_fecha = AlgoritmoBase.orden(escenario, "fecha_limite")
    assert por_prioridad != por_fecha and sorted(por_prioridad) == sorted(por_fecha)
    claves = [(escenario.actividades[i].fecha_limite, -escenario.actividades[i].prioridad, i) for i in por_fecha]
    assert claves == sorted(claves)
    assert por_prioridad == AlgoritmoBase.orden(escenario)


def test_algoritmo_base_con_criterio_registra_cual_uso_y_rechaza_los_invalidos():
    generado = generar_escenario(ConfiguracionEscenario(tamano="pequeno", semilla=2026))
    resultado = AlgoritmoBase(generado.escenario, generado.horizonte, "fecha_limite").ejecutar()
    assert resultado.criterio == "fecha_limite" and "fecha límite" in resultado.descripcion_criterio
    assert resultado.aptitud.factible
    registro = registro_de_base(resultado, generado)
    assert registro.parametros["criterio_orden"] == "fecha_limite"
    with pytest.raises(ValidacionError, match="criterio"):
        AlgoritmoBase(generado.escenario, generado.horizonte, "azar")


def test_genetico_con_criterio_nunca_es_peor_que_su_algoritmo_inicial():
    generado = generar_escenario(ConfiguracionEscenario(tamano="pequeno", semilla=2026))
    configuracion = ConfiguracionGenetica(poblacion=10, generaciones=5, paciencia=None)
    resultado = AlgoritmoGenetico(generado.escenario, configuracion, generado.horizonte, "fecha_limite").ejecutar()
    assert resultado.base.criterio == "fecha_limite"
    assert resultado.aptitud.valor <= resultado.base.aptitud.valor


# --- Tiempos y cachés del genético (RF-05) --------------------------------------

def test_ejecutar_dos_veces_la_misma_instancia_no_reutiliza_cachos_de_la_anterior():
    generado = generar_escenario(ConfiguracionEscenario(tamano="pequeno", semilla=2026))
    configuracion = ConfiguracionGenetica(poblacion=10, generaciones=5, semilla=3, paciencia=None)
    algoritmo = AlgoritmoGenetico(generado.escenario, configuracion, generado.horizonte)
    llamadas = []
    original = algoritmo._decodificador.decodificar
    algoritmo._decodificador.decodificar = lambda genes: (llamadas.append(1), original(genes))[1]

    primero = algoritmo.ejecutar()
    decodificaciones_primera = len(llamadas)
    llamadas.clear()
    segundo = algoritmo.ejecutar()

    assert len(llamadas) == decodificaciones_primera > 0
    assert primero.resumen(incluir_tiempo=False) == segundo.resumen(incluir_tiempo=False)


def test_los_tiempos_se_separan_en_inicial_evolucion_y_total():
    generado = generar_escenario(ConfiguracionEscenario(tamano="pequeno", semilla=2026))
    configuracion = ConfiguracionGenetica(poblacion=10, generaciones=3, paciencia=None)
    resultado = AlgoritmoGenetico(generado.escenario, configuracion, generado.horizonte).ejecutar()
    assert resultado.segundos_evolucion == pytest.approx(resultado.segundos - resultado.base.segundos)
    assert resultado.segundos_evolucion > 0
    resumen = resultado.resumen()
    assert {"segundos", "segundos_base", "segundos_evolucion"} <= set(resumen)
    assert not {"segundos", "segundos_base", "segundos_evolucion"} & set(resultado.resumen(incluir_tiempo=False))


def test_el_resumen_incluye_el_diagnostico_completo_y_los_motivos():
    generado = generar_escenario(ConfiguracionEscenario(tamano="pequeno", semilla=2026))
    configuracion = ConfiguracionGenetica(poblacion=10, generaciones=3, paciencia=None)
    resumen = AlgoritmoGenetico(generado.escenario, configuracion, generado.horizonte).ejecutar().resumen()
    assert resumen["diagnostico"]["estado"] == "FACTIBLE"
    assert resumen["diagnostico"]["pendientes"] == ["A010", "A020"]
    assert set(resumen["motivos_pendientes"]) == {"A010", "A020"}
    json.dumps(resumen)


# --- Evaluador genético para el paralelismo (RF-07) -----------------------------

def test_evaluar_genetico_recibe_horizonte_y_configuracion():
    generado = generar_escenario(ConfiguracionEscenario(tamano="pequeno", semilla=2026))
    configuracion = ConfiguracionGenetica(poblacion=6, generaciones=3, paciencia=None)
    completo = evaluar_genetico(generado.escenario, 5, generado.horizonte, configuracion)
    primer_dia = Intervalo(generado.horizonte.inicio, generado.horizonte.inicio + timedelta(days=1))
    corto = evaluar_genetico(generado.escenario, 5, primer_dia, configuracion)
    assert corto["asignadas"] < completo["asignadas"]
    assert completo["parametros"]["poblacion"] == 6 and completo["parametros"]["semilla"] == 5
    assert "segundos" not in completo


def test_evaluador_con_partial_se_puede_enviar_a_otros_procesos_y_los_resultados_coinciden():
    generado = generar_escenario(ConfiguracionEscenario(tamano="pequeno", semilla=2026))
    evaluador = partial(
        evaluar_genetico, horizonte=generado.horizonte,
        configuracion=ConfiguracionGenetica(poblacion=6, generaciones=3),
    )
    pickle.dumps(evaluador)
    comparacion = comparar_ejecuciones(generado.escenario, ConfiguracionParalela(4, 2, 2026), evaluador)
    assert comparacion.secuencial.fallos == comparacion.paralelo.fallos == 0
    assert comparacion.equivalentes
    assert comparacion.aceleracion is not None


# --- Líneas de comandos ---------------------------------------------------------

def _ejecutar(*argumentos):
    return subprocess.run(
        [sys.executable, "-m", *argumentos], cwd=RAIZ, capture_output=True, text=True, encoding="utf-8",
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )


def test_cli_algoritmos_compara_un_escenario_guardado():
    resultado = _ejecutar("planificador.algoritmos", "--escenario", "datos/escenario_ejemplo.json",
                          "--generaciones", "4", "--paciencia", "no", "--detalle")
    assert resultado.returncode == 0, resultado.stderr
    for texto in ("Escenario: ejemplo-pequeno-2026", "Actividades asignadas", "Resultado: mejoró",
                  "detalle por actividad", "pendiente: no hay recursos activos"):
        assert texto in resultado.stdout


def test_cli_algoritmos_json_incluye_comparacion_y_tablas():
    resultado = _ejecutar("planificador.algoritmos", "--escenario", "datos/escenario_ejemplo.json",
                          "--generaciones", "3", "--paciencia", "no", "--json", "--criterio", "fecha_limite")
    datos = json.loads(resultado.stdout)
    assert datos["comparacion"]["valida"] and datos["criterio_inicial"] == "fecha_limite"
    assert len(datos["tabla_genetico"]) == 20 and datos["escenario"]["actividades"] == 20


def test_cli_con_archivo_inexistente_termina_con_error_controlado():
    resultado = _ejecutar("planificador.algoritmos", "--escenario", "no_existe.json")
    assert resultado.returncode == 2
    assert "no existe" in resultado.stderr and "Traceback" not in resultado.stderr


def test_cli_paralelo_con_evaluador_genetico_sobre_un_escenario_guardado():
    resultado = _ejecutar("planificador.paralelo", "--escenario", "datos/escenario_ejemplo.json",
                          "--evaluador", "genetico", "--generaciones", "3", "--poblacion", "6",
                          "--evaluaciones", "2", "--procesos", "2")
    datos = json.loads(resultado.stdout)
    assert datos["evaluador"] == "genetico" and datos["comparacion"]["equivalentes"] is True
    assert resultado.returncode == 0

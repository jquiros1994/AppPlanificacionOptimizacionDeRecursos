"""El decodificador optimizado debe dar exactamente los mismos resultados que el cálculo directo."""

from datetime import datetime, timedelta
from random import Random

from planificador.algoritmos import AlgoritmoGenetico, ConfiguracionGenetica
from planificador.algoritmos.decodificador import _hay_cupo, _ocupacion_maxima
from planificador.dominio import Intervalo
from planificador.escenarios.generador import ConfiguracionEscenario, generar_escenario

BASE = datetime(2026, 11, 2, 8)


def _intervalo(azar: Random) -> Intervalo:
    inicio = BASE + timedelta(hours=azar.randint(0, 20))
    return Intervalo(inicio, inicio + timedelta(hours=azar.randint(1, 6)))


def test_hay_cupo_equivale_a_ocupacion_maxima_menor_que_capacidad():
    azar = Random(7)
    for _ in range(3000):
        ocupados = [_intervalo(azar) for _ in range(azar.randint(0, 8))]
        intervalo = _intervalo(azar)
        capacidad = azar.randint(1, 5)
        assert _hay_cupo(ocupados, intervalo, capacidad) == (_ocupacion_maxima(ocupados, intervalo) < capacidad)


def test_intervalos_que_solo_se_tocan_no_cuentan_como_ocupacion():
    ocupados = [Intervalo(BASE, BASE + timedelta(hours=2))]
    siguiente = Intervalo(BASE + timedelta(hours=2), BASE + timedelta(hours=4))
    assert _ocupacion_maxima(ocupados, siguiente) == 0
    assert _hay_cupo(ocupados, siguiente, 1)


def test_resultado_del_genetico_es_reproducible():
    generado = generar_escenario(ConfiguracionEscenario(tamano="pequeno", semilla=2026))
    configuracion = ConfiguracionGenetica(poblacion=10, generaciones=5)
    primero = AlgoritmoGenetico(generado.escenario, configuracion, generado.horizonte).ejecutar()
    segundo = AlgoritmoGenetico(generado.escenario, configuracion, generado.horizonte).ejecutar()
    assert primero.resumen(incluir_tiempo=False) == segundo.resumen(incluir_tiempo=False)

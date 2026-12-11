"""Los experimentos del informe: datos coherentes, tablas y reproducibilidad."""

import pytest

from planificador.algoritmos import ConfiguracionGenetica
from planificador.experimentos.__main__ import guardar_csv
from planificador.experimentos.calidad import experimento_calidad, resumir
from planificador.experimentos.informe import Tabla, generar_tablas, insertar, numero, resumen_paralelo
from planificador.experimentos.vigilancia import Vigilante
from planificador.experimentos.rendimiento import experimento_paralelo
from planificador.paralelo.simulacion import evaluar_muestra

CORTA = ConfiguracionGenetica(poblacion=6, generaciones=3)


@pytest.fixture(scope="module")
def calidad():
    return experimento_calidad("pequeno", CORTA, (2026, 2027))


def test_resumir_media_y_desviacion_muestral():
    assert resumir([2.0, 4.0, 6.0]) == (4.0, 2.0)
    assert resumir([5.0]) == (5.0, 0.0)


def test_hay_una_fila_por_criterio_y_por_semilla(calidad):
    filas, evolucion = calidad
    assert [(f["algoritmo"], f["criterio"], f.get("semilla")) for f in filas] == [
        ("greedy", "prioridad", None), ("greedy", "fecha_limite", None),
        ("genetico", "prioridad", 2026), ("genetico", "prioridad", 2027),
    ]
    assert len({f["huella"] for f in filas}) == 1       # mismos datos para todos
    assert len(evolucion) == sum(f["generaciones"] for f in filas if f["algoritmo"] == "genetico")


def test_las_metricas_del_inicial_coinciden_con_las_cifras_de_referencia(calidad):
    inicial = calidad[0][0]
    assert (inicial["asignadas"], inicial["pendientes"]) == (18, 2)
    assert (inicial["costo"], inicial["horas_retraso"]) == (71000.0, 94.25)
    assert inicial["factible"] and inicial["conflictos_duros"] == 0


def test_el_conjunto_comun_no_supera_ninguno_de_los_planes(calidad):
    for fila in calidad[0][2:]:
        assert 0 < fila["comunes"] <= fila["asignadas"]
        assert fila["comun_costo_genetico"] <= fila["costo"]
        assert fila["comun_retraso_genetico"] <= fila["horas_retraso"]


def test_el_experimento_de_calidad_es_reproducible(calidad):
    repetido = experimento_calidad("pequeno", CORTA, (2026, 2027))[0]
    sin_tiempo = lambda filas: [{k: v for k, v in f.items() if k != "segundos"} for f in filas]
    assert sin_tiempo(repetido) == sin_tiempo(calidad[0])


@pytest.mark.lento
def test_rendimiento_registra_cada_medicion_y_comprueba_equivalencia(monkeypatch):
    monkeypatch.setattr("planificador.experimentos.rendimiento.con_corriente", lambda: True)
    filas = experimento_paralelo(
        "pequeno", "muestra", lambda horizonte: evaluar_muestra,
        evaluaciones=2, procesos=(2,), repeticiones=2)
    assert [(f["repeticion"], f["modalidad"], f["procesos"]) for f in filas] == [
        (1, "secuencial", 1), (1, "paralelo", 2), (2, "secuencial", 1), (2, "paralelo", 2)]
    assert all(f["equivalente"] and f["fallos"] == 0 and f["segundos"] > 0 for f in filas)
    assert all(f["cpu_segundos"] is not None and f["valida"] for f in filas if f["procesos"] == 1)


@pytest.mark.lento
def test_con_bateria_las_mediciones_se_descartan_y_se_repiten(monkeypatch):
    monkeypatch.setattr("planificador.experimentos.rendimiento.con_corriente", lambda: False)
    filas = experimento_paralelo(
        "pequeno", "muestra", lambda horizonte: evaluar_muestra,
        evaluaciones=2, procesos=(2,), repeticiones=1, intentos=2)
    assert [f["intento"] for f in filas] == [1, 1, 2, 2]
    assert not any(f["valida"] for f in filas)
    assert {f["motivo_descarte"] for f in filas} == {"batería"}
    assert all(f["aceleracion"] is None for f in filas)


def _fila(procesos, segundos, valida=True, aceleracion=None, equivalente=True):
    return {"evaluador": "genetico", "tamano": "grande", "procesos": str(procesos), "segundos": str(segundos),
            "valida": str(valida), "aceleracion": "" if aceleracion is None else str(aceleracion),
            "equivalente": str(equivalente), "fallos": "0"}


def test_el_resumen_descarta_las_mediciones_invalidas():
    filas = [_fila(1, 100), _fila(1, 257412, valida=False), _fila(1, 110),
             _fila(4, 30, aceleracion=3.3), _fila(4, 99999, valida=False, aceleracion=0.001),
             _fila(4, 40, aceleracion=2.75)]
    secuencial, paralelo = resumen_paralelo(filas)
    assert (secuencial.validas, secuencial.descartadas, secuencial.mediana, secuencial.maximo) == (2, 1, 105, 110)
    assert (paralelo.validas, paralelo.descartadas, paralelo.aceleracion) == (2, 1, 3.025)
    assert paralelo.concluyente and paralelo.eficiencia == pytest.approx(3.025 / 4)


def test_con_una_sola_medicion_valida_no_se_concluye():
    resumen = resumen_paralelo([_fila(2, 50, aceleracion=2.0), _fila(2, 60, valida=False)])[0]
    assert resumen.validas == 1 and not resumen.concluyente


def test_el_vigilante_cuenta_pausas_largas():
    with Vigilante(intervalo=0.01, umbral=0.05) as vigilante:
        import time
        time.sleep(0.02)
        assert vigilante.interrupciones == 0
        vigilante._intervalo = 0.01
        vigilante._umbral = 0.0          # cualquier pausa cuenta
        time.sleep(0.05)
    assert vigilante.interrupciones > 0


def test_formato_de_numeros_en_espanol():
    assert numero(1234567.5, 2) == "1.234.567,50"


def test_tablas_desde_los_csv(calidad, tmp_path):
    guardar_csv(tmp_path / "calidad.csv", calidad[0])
    tablas = generar_tablas(tmp_path)
    assert "paralelo" not in tablas
    # La configuración corta no es la común, así que la tabla principal solo muestra el inicial.
    assert [fila[1] for fila in tablas["calidad"].filas] == ["Inicial (prioridad)", "Inicial (fecha límite)"]
    assert tablas["calidad"].filas[0][4:6] == ("71.000", "94,25")


def test_insertar_reemplaza_solo_los_bloques_con_datos():
    texto = ("antes\n<!-- tabla:a -->\nviejo\n<!-- /tabla -->\nmedio\n"
             "<!-- tabla:b -->\nse conserva\n<!-- /tabla -->\n")
    nuevo = insertar(texto, {"a": Tabla(("X",), (("1",),))})
    assert "viejo" not in nuevo and "| 1 |" in nuevo
    assert "se conserva" in nuevo and nuevo.startswith("antes\n") and "medio\n" in nuevo
    assert insertar(nuevo, {"a": Tabla(("X",), (("1",),))}) == nuevo

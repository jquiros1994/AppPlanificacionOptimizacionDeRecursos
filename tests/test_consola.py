"""Menú de consola (RF-11) y su acceso a RF-01 a RF-10, con un guion de respuestas en lugar de teclado."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from planificador.dominio import EstadoRecurso, ValidacionError
from planificador.interfaz import entrada as e
from planificador.interfaz.consola import Consola
from planificador.interfaz.formato import tabla
from planificador.persistencia import RepositorioEjecuciones

RAIZ = Path(__file__).resolve().parent.parent

# Menú principal: 1 Escenarios, 2 Recursos, 3 Actividades, 4 Algoritmo inicial, 5 Genético, 6 Validar,
# 7 Comparación, 8 Análisis funcional, 9 Paralelo, 10 Historial, 0 Salir.
GENERAR = ["1", "1", "1", "", "0"]                 # Escenarios > Generar > pequeño > semilla 2026 > volver
SALIR_CON_CAMBIOS = ["0", "s"]                     # salir confirmando que se descartan los cambios
GENETICO_RAPIDO = ["5", "10", "3", "", "", "", "", "", ""]   # población 10, 3 generaciones, resto por defecto


class Guion:
    """Entrada y salida de prueba. Al terminar las respuestas, la entrada se agota y el programa sale."""

    def __init__(self, *respuestas) -> None:
        self._pendientes = iter(self._aplanar(respuestas))
        self.lineas: list[str] = []

    @staticmethod
    def _aplanar(respuestas) -> list[str]:
        """Admite respuestas sueltas y listas de listas, para armar los guiones por partes."""
        plano: list[str] = []
        for elemento in respuestas:
            plano.extend([elemento] if isinstance(elemento, str) else Guion._aplanar(elemento))
        return plano

    def entrada(self, pregunta: str) -> str:
        """Registra la pregunta con su respuesta, como se vería en pantalla."""
        try:
            respuesta = next(self._pendientes)
        except StopIteration:
            raise EOFError from None
        self.lineas.append(f"{pregunta}{respuesta}")
        return respuesta

    @property
    def texto(self) -> str:
        return "\n".join(self.lineas)


def correr(*respuestas, datos: Path) -> tuple[Consola, Guion]:
    guion = Guion(*respuestas)
    consola = Consola(guion.entrada, guion.lineas.append, datos)
    assert consola.ejecutar() == 0
    return consola, guion


@pytest.fixture
def datos(tmp_path) -> Path:
    carpeta = tmp_path / "datos"
    carpeta.mkdir()
    shutil.copy(RAIZ / "datos" / "escenario_ejemplo.json", carpeta / "escenario_ejemplo.json")
    return carpeta


# --- Arranque y mensajes de RF-11 ------------------------------------------------------------

def test_salir_directamente(datos):
    _, salida = correr("0", datos=datos)
    assert "MENÚ PRINCIPAL" in salida.texto and "Hasta pronto" in salida.texto
    for opcion in ("Escenarios", "Recursos", "Actividades", "Ejecutar algoritmo inicial", "Optimización genética",
                   "Validar planificación", "Comparación de resultados", "Procesamiento paralelo",
                   "Historial y persistencia"):
        assert opcion in salida.texto


def test_el_fin_de_la_entrada_cierra_sin_error(datos):
    consola, salida = correr("1", datos=datos)      # entra a Escenarios y se acaba la entrada
    assert "ESCENARIOS" in salida.texto


@pytest.mark.parametrize("opcion", ["2", "3", "4", "5", "9"])
def test_sin_escenario_se_pide_cargar_o_generar_y_el_menu_continua(datos, opcion):
    _, salida = correr(opcion, "0", datos=datos)
    assert "Error: Debe cargar o generar un escenario" in salida.texto
    assert "Hasta pronto" in salida.texto


@pytest.mark.parametrize("opcion", ["6", "7", "10"])
def test_sin_ejecuciones_se_informa_y_el_menu_continua(datos, opcion):
    respuestas = [opcion, "2"] if opcion == "10" else [opcion]
    _, salida = correr(*respuestas, "0", "0", datos=datos)
    assert ("No hay ejecuciones guardadas" in salida.texto)


def test_entradas_invalidas_no_cierran_el_programa(datos):
    _, salida = correr("99", "abc", "1", "1", "1", "no-es-numero", "2027", "0", "0", datos=datos)
    assert salida.texto.count("Error: opción no válida") == 2
    assert "semilla: debe ser un número entero" in salida.texto
    assert "Escenario generado: pequeno-2027" in salida.texto


def test_cancelar_abandona_la_operacion_sin_guardar(datos):
    consola, salida = correr(GENERAR, "2", "2", "R100", "cancelar", "0", SALIR_CON_CAMBIOS[:1], datos=datos)
    assert "Operación cancelada." in salida.texto
    assert "R100" not in consola.contexto.escenario.escenario.recursos
    assert not consola.contexto.sin_guardar


# --- Escenarios (RF-08) -------------------------------------------------------------------------

def test_generar_muestra_el_resumen_y_es_reproducible(datos):
    consola, salida = correr(GENERAR, "0", datos=datos)
    assert "Actividades:  20" in salida.texto and "Recursos:     5 (4 activos" in salida.texto
    primera = consola.contexto.escenario.huella
    otra, _ = correr(GENERAR, "0", datos=datos)
    assert otra.contexto.escenario.huella == primera


def test_cargar_el_escenario_de_ejemplo_por_su_numero(datos):
    consola, salida = correr("1", "3", "1", "0", "0", datos=datos)
    assert consola.contexto.escenario.nombre == "ejemplo-pequeno-2026"
    assert "Escenario cargado desde" in salida.texto


def test_un_archivo_invalido_no_reemplaza_el_escenario_activo(datos):
    malo = datos / "malo.json"
    datos_ejemplo = json.loads((datos / "escenario_ejemplo.json").read_text(encoding="utf-8"))
    datos_ejemplo["actividades"][0]["prioridad"] = 99
    malo.write_text(json.dumps(datos_ejemplo), encoding="utf-8")

    consola, salida = correr(GENERAR, "1", "3", str(malo), "0", "0", datos=datos)
    assert "Error:" in salida.texto and "actividades[0].prioridad" in salida.texto
    assert consola.contexto.escenario.nombre == "pequeno-2026"


def test_archivo_inexistente_y_archivo_danado_dan_error_controlado(datos):
    (datos / "roto.json").write_text("{ no es json", encoding="utf-8")
    _, salida = correr("1", "3", "no_existe.json", "3", str(datos / "roto.json"), "0", "0", datos=datos)
    assert "el archivo no existe" in salida.texto and "dañado" in salida.texto
    assert "Hasta pronto" in salida.texto


def test_guardar_y_volver_a_cargar_en_otra_sesion(datos):
    primera, salida = correr(GENERAR, "1", "4", "mi escenario", "0", "0", datos=datos)
    assert (datos / "escenarios" / "mi escenario.json").exists()
    assert "Escenario guardado en" in salida.texto

    segunda, _ = correr("1", "3", "2", "0", "0", datos=datos)     # 1 = ejemplo, 2 = el guardado
    assert segunda.contexto.escenario.nombre == "mi escenario"
    assert segunda.contexto.escenario.huella == primera.contexto.escenario.huella


def test_nombre_de_archivo_invalido_se_vuelve_a_pedir(datos):
    _, salida = correr(GENERAR, "1", "4", "../fuera", "ok", "0", "0", datos=datos)
    assert "nombre: use solo letras" in salida.texto
    assert (datos / "escenarios" / "ok.json").exists() and not (datos / "fuera.json").exists()


def test_cambios_sin_guardar_piden_confirmacion_antes_de_descartarlos(datos):
    registrar = ["2", "2", "R100", "Técnico", "humano", "1", "100", "x", "2026-11-02 08:00",
                 "2026-11-02 12:00", "", "0"]
    consola, salida = correr(GENERAR, registrar, "1", "1", "n", "0", "0", "n", "0", "s", datos=datos)
    assert "El escenario activo tiene cambios sin guardar. ¿Descartarlos?" in salida.texto
    assert "Operación cancelada." in salida.texto
    assert "R100" in consola.contexto.escenario.escenario.recursos       # no se descartó
    assert "Hay cambios sin guardar en el escenario. ¿Salir de todos modos?" in salida.texto


def test_escenario_vacio_para_registrar_datos_a_mano(datos):
    consola, salida = correr("1", "2", "manual", "0", "4", "0", datos=datos)   # sin_guardar: confirma al salir
    assert consola.contexto.escenario.nombre == "manual"
    assert len(consola.contexto.escenario.escenario.recursos) == 0
    assert "Escenario «manual» creado" in salida.texto


# --- Recursos (RF-01) -----------------------------------------------------------------------------

def test_listar_y_consultar_recursos(datos):
    _, salida = correr(GENERAR, "2", "1", "5", "R003", "0", "0", datos=datos)
    for columna in ("ID", "Nombre", "Tipo", "Habilidades", "Cap.", "Costo/h", "Disponibilidad", "Estado"):
        assert columna in salida.texto
    assert "Recurso R003" in salida.texto and "Disponibilidad (5 ventanas)" in salida.texto


def test_rf01_nuevo_recurso_muestra_campo_y_motivo_de_cada_error_y_guarda_al_final(datos):
    respuestas = [
        "2", "2",
        "R001", "R100",                                   # ID duplicado, luego uno nuevo
        "Técnico", "humano",
        "0", "2",                                         # capacidad inválida, luego válida
        "-5", "5000",                                     # costo negativo, luego válido
        "", "instalacion,soldadura",                      # habilidades vacías, luego válidas
        "2026-11-02 08:00", "2026-11-02 07:00",           # ventana con inicio posterior al fin
        "2026-11-02 08:00", "2026-11-02 12:00", "",
        "0",
    ]
    consola, salida = correr(GENERAR, respuestas, SALIR_CON_CAMBIOS, datos=datos)
    texto = salida.texto
    assert "ID duplicado: R001 ya existe" in texto
    assert "capacidad: debe ser un entero mayor o igual a 1" in texto
    assert "costo_hora: debe ser mayor o igual a 0" in texto
    assert "habilidades" in texto and "inicio: debe ser anterior a fin" in texto
    assert "Recurso R100 guardado." in texto
    recurso = consola.contexto.escenario.escenario.recursos["R100"]
    assert (recurso.capacidad, recurso.costo_hora) == (2, 5000.0)
    assert recurso.habilidades == frozenset({"instalacion", "soldadura"})
    assert len(recurso.disponibilidad) == 1


def test_editar_recurso_conserva_lo_que_no_se_cambia_y_valida_de_nuevo(datos):
    respuestas = ["2", "3", "R001", "", "", "0", "1", "2500", "", "", "n", "0"]   # capacidad 0 es inválida
    consola, salida = correr(GENERAR, respuestas, SALIR_CON_CAMBIOS, datos=datos)
    assert "capacidad: debe ser un entero mayor o igual a 1" in salida.texto
    recurso = consola.contexto.escenario.escenario.recursos["R001"]
    assert recurso.costo_hora == 2500.0 and recurso.capacidad == 1 and recurso.nombre == "Recurso 001"
    assert "Recurso R001 actualizado." in salida.texto


def test_editar_sin_cambios_no_modifica_nada(datos):
    consola, salida = correr(GENERAR, "2", "3", "R002", "", "", "", "", "", "", "n", "0", "0", datos=datos)
    assert "No hay cambios." in salida.texto and not consola.contexto.sin_guardar


def test_desactivar_recurso_pide_confirmacion(datos):
    consola, salida = correr(GENERAR, "2", "4", "R001", "n", "4", "R003", "s", "0", SALIR_CON_CAMBIOS, datos=datos)
    recursos = consola.contexto.escenario.escenario.recursos
    assert recursos["R001"].estado == EstadoRecurso.ACTIVO
    assert recursos["R003"].estado == EstadoRecurso.INACTIVO
    assert "No se hicieron cambios." in salida.texto and "Las nuevas ejecuciones no podrán elegirlo" in salida.texto


def test_un_recurso_inexistente_se_vuelve_a_pedir(datos):
    _, salida = correr(GENERAR, "2", "5", "R999", "R001", "0", "0", datos=datos)
    assert "id: R999 no existe" in salida.texto and "Recurso R001" in salida.texto


# --- Actividades (RF-02) --------------------------------------------------------------------------

def _actividad(identificador: str, dependencias: str = "-") -> list[str]:
    return [identificador, f"Tarea {identificador}", "2", "media", "2026-11-02 08:00", "2026-11-02 17:00",
            "-", "1", dependencias]


VACIO = ["1", "2", "demo", "0"]


def test_listar_y_ver_detalle_de_actividades(datos):
    _, salida = correr(GENERAR, "3", "1", "5", "A001", "0", "0", datos=datos)
    assert "Depende de" in salida.texto and "Dependen de ella: A002" in salida.texto


def test_nueva_actividad_con_dependencia_inexistente_vuelve_a_preguntar_solo_las_dependencias(datos):
    respuestas = ["3", "2", *_actividad("A001")[:-1], "A999", "-", "0"]
    consola, salida = correr(VACIO, respuestas, SALIR_CON_CAMBIOS, datos=datos)
    assert "A001 depende de A999, que no existe" in salida.texto
    assert "Actividad A001 guardada." in salida.texto
    assert consola.contexto.escenario.escenario.actividades["A001"].dependencias == frozenset()


def test_nueva_actividad_con_datos_invalidos_muestra_el_campo_y_no_guarda_parcialmente(datos):
    respuestas = ["3", "2", "A001", "Tarea", "0", "2", "99", "alta", "2026-11-02 17:00", "2026-11-02 08:00",
                  "-", "1", "-", "2026-11-02 07:00", "0"]
    consola, salida = correr(VACIO, respuestas, SALIR_CON_CAMBIOS, datos=datos)
    assert "duracion_horas: debe ser mayor o igual a" in salida.texto
    assert "prioridad: valor no permitido 99" in salida.texto
    assert "inicio_permitido: debe ser anterior a fecha_limite" in salida.texto
    assert consola.contexto.escenario.escenario.actividades["A001"].prioridad.name == "ALTA"


def test_rf02_un_ciclo_se_rechaza_con_la_cadena_y_el_escenario_queda_intacto(datos):
    crear = ["3", "2", *_actividad("A002"), "2", *_actividad("A004"), "2", *_actividad("A005", "A002,A004")]
    editar = ["3", "A002", "", "", "", "", "", "", "", "A005", "", "-", "", "0"]   # A002 pasaría a depender de A005
    consola, salida = correr(VACIO, crear, editar, SALIR_CON_CAMBIOS, datos=datos)
    assert "A002 → A005 → A002" in salida.texto
    actividades = consola.contexto.escenario.escenario.actividades
    assert actividades["A002"].dependencias == frozenset()
    assert actividades["A005"].dependencias == frozenset({"A002", "A004"})


def test_eliminar_solo_pendientes_y_sin_dependientes(datos):
    crear = ["3", "2", *_actividad("A001"), "2", *_actividad("A002", "A001")]
    respuestas = [crear, "4", "A001", "s", "4", "A002", "n", "4", "A002", "s", "4", "A001", "s", "0"]
    consola, salida = correr(VACIO, respuestas, SALIR_CON_CAMBIOS, datos=datos)
    assert "no se puede eliminar: depende de ella A002" in salida.texto
    assert "No se hicieron cambios." in salida.texto
    assert "Actividad A002 eliminada." in salida.texto and "Actividad A001 eliminada." in salida.texto
    assert consola.contexto.escenario.escenario.actividades == {}


def test_no_se_puede_eliminar_una_actividad_que_no_esta_pendiente(datos):
    crear = ["3", "2", *_actividad("A001")]
    cambiar_estado = ["3", "A001", "", "", "", "", "", "", "", "", "completada"]
    _, salida = correr(VACIO, crear, cambiar_estado, "4", "A001", "s", "0", SALIR_CON_CAMBIOS, datos=datos)
    assert "solo se puede eliminar una actividad pendiente" in salida.texto


# --- Algoritmo inicial (RF-04) --------------------------------------------------------------------

def test_rf04_algoritmo_inicial_muestra_tabla_totales_motivos_e_id(datos):
    consola, salida = correr(GENERAR, "4", "1", "0", datos=datos)
    texto = salida.texto
    for esperado in ("Algoritmo inicial terminado", "Actividad", "Recursos", "Inicio", "Fin", "Costo",
                     "Retraso h", "Estado", "pendiente: no hay recursos activos con las habilidades requeridas",
                     "Asignadas: 18", "Pendientes: 2", "Costo acumulado: 71,000.00", "Factibilidad: FACTIBLE",
                     "Tiempo de cómputo", "Ejecución guardada con el ID E001"):
        assert esperado in texto
    assert [r["id"] for r in consola.contexto.historial.listar()] == ["E001"]


def test_el_criterio_de_ordenamiento_se_registra_en_la_ejecucion(datos):
    consola, _ = correr(GENERAR, "4", "2", "0", datos=datos)
    assert consola.contexto.historial.abrir("E001").parametros["criterio_orden"] == "fecha_limite"


def test_rechaza_la_ejecucion_si_no_hay_recursos_o_actividades_validos(datos):
    _, salida = correr(VACIO, "4", "1", "4", "1", "0", SALIR_CON_CAMBIOS, datos=datos)
    assert "Error: escenario: no hay recursos activos" in salida.texto
    assert "Procesando" not in salida.texto


# --- Algoritmo genético (RF-05) -------------------------------------------------------------------

def test_rf05_genetico_valida_rangos_antes_de_iniciar_y_muestra_resultados(datos):
    respuestas = ["5", "1", "3", "", "", "", "", "", "", "10", "n", "0"]   # población 1 es inválida
    consola, salida = correr(GENERAR, respuestas, datos=datos)
    texto = salida.texto
    assert "poblacion: debe ser un entero mayor o igual a 2" in texto
    assert "Procesando: algoritmo genético (población 10, hasta 3 generaciones, semilla 2026)" in texto
    for esperado in ("Optimización terminada: 3 generaciones", "Semilla 2026", "Evolución de la aptitud",
                     "Generación", "Aptitud (menor es mejor)", "Resultado:", "Ejecuciones guardadas: E001"):
        assert esperado in texto
    assert [r["algoritmo"] for r in consola.contexto.historial.listar()] == ["greedy", "genetico"]


@pytest.mark.parametrize("campo, invalido, valido, mensaje", [
    ("prob_mutacion", "1.5", "0.1", "prob_mutacion: debe estar entre 0 y 1"),
    ("prob_cruce", "-0.2", "0.8", "prob_cruce: debe ser mayor o igual a 0"),
    ("paciencia", "0", "no", "paciencia: debe ser mayor o igual a 1"),
    ("generaciones", "abc", "3", "generaciones: debe ser un número entero"),
])
def test_un_parametro_invalido_se_rechaza_al_ingresarlo_y_se_vuelve_a_pedir(datos, campo, invalido, valido, mensaje):
    orden = ["poblacion", "generaciones", "prob_mutacion", "prob_cruce", "elitismo", "semilla", "paciencia",
             "tamano_torneo"]
    fijos = {"poblacion": "10", "generaciones": "3"}
    ingreso = []
    for nombre in orden:
        if nombre == campo:
            ingreso += [invalido, valido]          # el valor inválido se vuelve a preguntar en ese mismo campo
        else:
            ingreso.append(fijos.get(nombre, ""))
    _, salida = correr(GENERAR, "5", ingreso, "n", "0", datos=datos)
    assert mensaje in salida.texto and "Optimización terminada" in salida.texto


def test_los_rangos_entre_parametros_se_validan_antes_de_iniciar(datos):
    """El elitismo debe ser menor que la población: solo se sabe al juntar los dos valores."""
    ingreso = ["10", "3", "", "", "100", "", "", "", "1"]   # elitismo 100; la corrección es 1
    _, salida = correr(GENERAR, "5", ingreso, "n", "0", datos=datos)
    assert "elitismo: debe ser un entero entre 0 y poblacion - 1" in salida.texto
    assert "Optimización terminada" in salida.texto
    assert salida.texto.index("elitismo: debe ser") < salida.texto.index("Procesando: algoritmo genético")


def test_el_genetico_reutiliza_el_algoritmo_inicial_ya_guardado(datos):
    consola, salida = correr(GENERAR, "4", "1", GENETICO_RAPIDO, "n", "0", datos=datos)
    assert "Se comparó con E001, el algoritmo inicial ya guardado" in salida.texto
    assert [(r["id"], r["algoritmo"]) for r in consola.contexto.historial.listar()] == [
        ("E001", "greedy"), ("E002", "genetico")]


def test_el_detalle_por_actividad_del_genetico_es_opcional(datos):
    _, con_detalle = correr(GENERAR, GENETICO_RAPIDO, "s", "0", datos=datos)
    _, sin_detalle = correr(GENERAR, GENETICO_RAPIDO, "n", "0", datos=datos)
    assert "pendiente: no hay recursos activos" in con_detalle.texto
    assert "pendiente: no hay recursos activos" not in sin_detalle.texto


# --- Validación (RF-03), comparación (RF-09) y análisis funcional (RF-06) ---------------------------

def test_rf03_validar_una_planificacion_guardada_separa_pendientes_y_retrasos(datos):
    _, salida = correr(GENERAR, "4", "1", "6", "E001", "0", datos=datos)
    texto = salida.texto
    assert "Estado: FACTIBLE" in texto and "Restricciones duras: 0 incidencia(s)" in texto
    assert "Actividades pendientes sin asignar: A010, A020 (no invalidan el plan)" in texto
    assert "penalización, no violación): 94.25 h" in texto
    assert "No se modificó ninguna asignación" in texto


def test_validar_una_planificacion_con_conflictos_muestra_regla_ids_e_intervalo(datos):
    consola, _ = correr(GENERAR, "4", "1", "0", datos=datos)
    # Se altera la planificación guardada para que dos actividades choquen en un recurso de capacidad 1.
    ruta = consola.contexto.historial.carpeta / "E001.json"
    registro = json.loads(ruta.read_text(encoding="utf-8"))
    a001 = next(a for a in registro["asignaciones"] if a["actividad_id"] == "A016")
    a017 = next(a for a in registro["asignaciones"] if a["actividad_id"] == "A001")
    a017.update(recursos_ids=a001["recursos_ids"], inicio=a001["inicio"], fin=a001["fin"])
    ruta.write_text(json.dumps(registro), encoding="utf-8")

    _, salida = correr("6", "E001", "0", datos=datos)
    assert "Estado: NO FACTIBLE" in salida.texto
    assert "CAPACIDAD" in salida.texto and "A001,A016" in salida.texto and "intervalo 2026-11-05 13:00" in salida.texto


def test_rf09_comparar_dos_ejecuciones_con_interpretacion(datos):
    _, salida = correr(GENERAR, "4", "1", GENETICO_RAPIDO, "n", "7", "E001", "E002", "0", datos=datos)
    texto = salida.texto
    assert "E001 greedy" in texto and "E002 genetico" in texto
    assert "Actividades asignadas" in texto and "Utilización media" in texto
    assert "Resultado:" in texto


def test_comparar_ejecuciones_de_escenarios_distintos_advierte_que_no_es_valida(datos):
    otro = ["1", "1", "1", "2027", "0"]
    consola, salida = correr(GENERAR, "4", "1", otro, "4", "1", "7", "E001", "E002", "0", datos=datos)
    assert "ADVERTENCIA" in salida.texto and "no es válida" in salida.texto
    assert "Resultado: no válida" in salida.texto


def test_rf06_analisis_funcional_sobre_el_escenario_y_sobre_una_ejecucion(datos):
    sobre_escenario = ["8", "1", "1", "2", "0"]
    sobre_ejecucion = ["8", "2", "E001", "3", "4", "5", "6", "0"]
    _, salida = correr(GENERAR, "4", "1", sobre_escenario, sobre_ejecucion, "0", datos=datos)
    texto = salida.texto
    assert "Recursos activos: 4 de 5" in texto and "critica" in texto
    assert "Costo total: 71,000.00" in texto and "tareas retrasadas" in texto
    assert "Utilización = horas asignadas" in texto
    equivalencias = [l for l in texto.splitlines() if l.startswith(("Filtrar recursos activos",
                     "Calcular el costo total", "Agrupar actividades por prioridad"))]
    assert len(equivalencias) == 3 and all(l.rstrip().endswith("sí") for l in equivalencias)


# --- Procesamiento paralelo (RF-07) ---------------------------------------------------------------

def test_rf07_comparar_secuencial_y_paralelo_informa_equivalencia_y_aceleracion(datos):
    _, salida = correr(GENERAR, "9", "1", "4", "2", "", "3", "0", datos=datos)
    texto = salida.texto
    assert "secuencial:" in texto and "paralelo:" in texto and "0 fallos" in texto
    assert "Resultados equivalentes: sí" in texto and "Aceleración:" in texto


@pytest.mark.parametrize("accion, esperado", [("1", "secuencial:"), ("2", "paralelo:")])
def test_ejecutar_solo_una_modalidad(datos, accion, esperado):
    _, salida = correr(GENERAR, "9", "1", "3", "2", "", accion, "0", datos=datos)
    assert esperado in salida.texto and "3 evaluaciones" in salida.texto and "Aceleración" not in salida.texto


def test_parametros_invalidos_del_paralelismo_se_vuelven_a_pedir(datos):
    _, salida = correr(GENERAR, "9", "1", "0", "2", "x", "", "", "1", "0", datos=datos)
    assert "evaluaciones: debe ser un entero mayor o igual a 1" in salida.texto
    assert "procesos: debe ser un número entero" in salida.texto


# --- Historial (RF-10) ----------------------------------------------------------------------------

def test_rf10_guardar_cerrar_reabrir_muestra_los_mismos_resultados(datos):
    primera, _ = correr(GENERAR, GENETICO_RAPIDO, "n", "0", datos=datos)
    guardada = primera.contexto.historial.abrir("E002")

    # «Cerrar la aplicación»: una consola nueva sobre la misma carpeta, sin escenario cargado.
    segunda, salida = correr("10", "2", "E002", "n", "0", "0", datos=datos)
    assert segunda.contexto.escenario is None
    assert "Ejecución E002" in salida.texto and "Algoritmo:  genetico" in salida.texto
    assert f"costo {guardada.metricas['costo']:,.2f}" in salida.texto
    assert "Asignadas: 18" in salida.texto and "pendiente: no hay recursos activos" in salida.texto
    assert segunda.contexto.historial.abrir("E002") == guardada


def test_abrir_no_recalcula_ni_crea_ejecuciones_nuevas(datos):
    consola, _ = correr(GENERAR, "4", "1", "10", "2", "E001", "n", "0", "0", datos=datos)
    assert [r["id"] for r in consola.contexto.historial.listar()] == ["E001"]


@pytest.mark.parametrize("algoritmo, preparacion, esperado", [
    ("greedy", ["4", "1"], "E002"),
    ("genetico", GENETICO_RAPIDO + ["n"], "E003"),
])
def test_ejecutar_de_nuevo_comprueba_la_reproducibilidad(datos, algoritmo, preparacion, esperado):
    abrir = ["10", "2", "E001" if algoritmo == "greedy" else "E002", "s", "0"]
    consola, salida = correr(GENERAR, preparacion, abrir, "0", datos=datos)
    assert f"Nueva ejecución guardada con el ID {esperado}" in salida.texto
    assert "Reproducible: las asignaciones y el costo coinciden" in salida.texto
    antes, despues = (consola.contexto.historial.abrir(i) for i in ("E001" if algoritmo == "greedy" else "E002", esperado))
    assert antes.asignaciones == despues.asignaciones


def test_exportar_y_eliminar_con_confirmacion(datos, tmp_path):
    destino = tmp_path / "salida.json"
    consola, salida = correr(GENERAR, "4", "1", "10", "3", "E001", str(destino), "4", "E001", "n",
                             "4", "E001", "s", "0", "0", datos=datos)
    assert destino.exists() and "exportada a" in salida.texto
    assert "No se eliminó nada." in salida.texto and "Ejecución E001 eliminada." in salida.texto
    assert consola.contexto.historial.listar() == []


def test_una_ejecucion_danada_se_marca_y_no_cierra_el_programa(datos):
    consola, _ = correr(GENERAR, "4", "1", "0", datos=datos)
    ruta = consola.contexto.historial.carpeta / "E001.json"
    ruta.write_text(ruta.read_text(encoding="utf-8")[:200], encoding="utf-8")

    _, salida = correr("10", "1", "2", "E001", "0", "0", datos=datos)
    assert "DAÑADO" in salida.texto
    assert "Error:" in salida.texto and "dañado" in salida.texto and "Hasta pronto" in salida.texto


# --- Secuencia demostrativa mínima de RF-11 ---------------------------------------------------------

def test_rf11_secuencia_demostrativa_minima_completa(datos):
    """1) crear/cargar un escenario, 2) consultar datos, 3) algoritmo inicial, 4) revisar y validar,
    5) genético, 6) comparar, 7) secuencial y paralelo, 8) guardar y recuperar una ejecución."""
    sesion = [
        "1", "3", "1", "0",                    # 1) cargar el escenario de ejemplo
        "2", "1", "0", "3", "1", "0",          # 2) consultar recursos y actividades
        "4", "1",                              # 3) algoritmo inicial
        "6", "E001",                           # 4) revisar asignaciones y restricciones
        GENETICO_RAPIDO, "n",                  # 5) genético
        "7", "E001", "E002",                   # 6) comparar
        "9", "1", "2", "2", "", "3",           # 7) comparar secuencial y paralelo
        "1", "4", "demo", "0",                 # 8) guardar el escenario...
        "0",
    ]
    consola, salida = correr(sesion, datos=datos)
    texto = salida.texto
    for paso in ("Escenario cargado desde", "Algoritmo inicial terminado", "Estado: FACTIBLE",
                 "Optimización terminada", "Resultado:", "Resultados equivalentes: sí", "Escenario guardado en"):
        assert paso in texto
    assert "inesperado" not in texto and "Traceback" not in texto

    # ... y recuperar la ejecución guardada en otra sesión, sin recalcular.
    guardada = consola.contexto.historial.abrir("E002")
    _, reabierta = correr("10", "2", "E002", "n", "0", "0", datos=datos)
    assert f"costo {guardada.metricas['costo']:,.2f}" in reabierta.texto
    assert RepositorioEjecuciones(datos / "ejecuciones").abrir("E002") == guardada


# --- Punto de entrada: python -m planificador ----------------------------------------------------------

def _lanzar(entrada: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "planificador"], input=entrada, cwd=cwd, capture_output=True, text=True,
        encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONPATH": str(RAIZ)},
    )


def test_python_m_planificador_abre_el_menu_y_permite_salir(tmp_path):
    resultado = _lanzar("0\n", tmp_path)
    assert resultado.returncode == 0, resultado.stderr
    assert "MENÚ PRINCIPAL" in resultado.stdout and "Hasta pronto" in resultado.stdout


def test_python_m_planificador_soporta_el_paralelismo_con_procesos_nuevos(tmp_path):
    entrada = "1\n1\n1\n\n0\n9\n1\n2\n2\n\n3\n0\n"
    resultado = _lanzar(entrada + "0\n", tmp_path)
    assert resultado.returncode == 0, resultado.stderr
    assert "0 fallos" in resultado.stdout and "Resultados equivalentes: sí" in resultado.stdout


# --- Conversores de entrada ------------------------------------------------------------------------------

@pytest.mark.parametrize("conversor, texto, campo", [
    (e.a_entero("x"), "abc", "x"), (e.a_entero_positivo("x"), "0", "x"), (e.a_entero("x", 2), "1", "x"),
    (e.a_real("x"), "-1", "x"), (e.a_real("x"), "nan", "x"), (e.a_real("x"), "hola", "x"),
    (e.a_probabilidad("x"), "1.1", "x"), (e.a_paciencia("x"), "0", "x"),
    (e.a_fecha("x"), "mañana", "x"), (e.a_fecha("x"), "2026-11-02 08:00+02:00", "x"),
    (e.a_lista("x", obligatoria=True), "-", "x"), (e.a_texto("x"), "   ", "x"),
])
def test_los_conversores_rechazan_con_el_nombre_del_campo(conversor, texto, campo):
    with pytest.raises(ValidacionError) as error:
        conversor(texto)
    assert error.value.campo == campo


def test_los_conversores_aceptan_los_formatos_esperados():
    assert e.a_real("x")("1,5") == 1.5
    assert e.a_paciencia()("no") is None and e.a_paciencia()("7") == 7
    assert e.a_fecha("x")("2026-11-02 08:00").hour == 8
    assert e.a_lista("x")("a, b ,a") == frozenset({"a", "b"}) and e.a_lista("x")("-") == frozenset()
    assert e.a_si_no("Sí") is True and e.a_si_no("n") is False


def test_tabla_alinea_columnas():
    salida = tabla(("ID", "Costo"), [("A", "1"), ("BBB", "22")], derecha=(1,)).splitlines()
    assert salida[0] == "ID   Costo" and salida[2] == "A        1" and salida[3] == "BBB     22"

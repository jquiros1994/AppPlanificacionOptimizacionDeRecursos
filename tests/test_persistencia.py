"""Persistencia de escenarios y ejecuciones (RF-08 «Cargar»/«Guardar», RF-10)."""

import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

from planificador.algoritmos import AlgoritmoBase, AlgoritmoGenetico, ConfiguracionGenetica
from planificador.dominio import EstadoActividad, PersistenciaError
from planificador.escenarios import ConfiguracionEscenario, generar_escenario
from planificador.persistencia import (
    EscenarioGuardado, RegistroEjecucion, RepositorioEjecuciones, cargar_escenario,
    guardar_escenario, listar_escenarios, registro_de_base, registro_de_genetico,
)
from planificador.persistencia.archivos import escribir_json_atomico

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def generado():
    return generar_escenario(ConfiguracionEscenario(tamano="pequeno", semilla=2026))


@pytest.fixture(scope="module")
def corrida():
    """Una ejecución genética corta sobre el escenario pequeño, compartida por las pruebas."""
    fuente = generar_escenario(ConfiguracionEscenario(tamano="pequeno", semilla=2026))
    configuracion = ConfiguracionGenetica(poblacion=10, generaciones=5, semilla=7)
    return fuente, AlgoritmoGenetico(fuente.escenario, configuracion, fuente.horizonte).ejecutar()


def _modificar(ruta: Path, cambio) -> None:
    datos = json.loads(ruta.read_text(encoding="utf-8"))
    cambio(datos)
    ruta.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")


# --- Escenarios ---------------------------------------------------------------

def test_guardar_y_cargar_conserva_todos_los_datos(tmp_path, generado):
    escenario = generado.escenario
    escenario.desactivar_recurso("R001")
    escenario.editar_actividad("A001", estado=EstadoActividad.COMPLETADA, descripcion="Instalación ñandú")
    escenario.editar_actividad("A003", estado=EstadoActividad.CANCELADA)

    guardar_escenario(tmp_path / "e.json", generado)
    cargado = cargar_escenario(tmp_path / "e.json")

    assert cargado.escenario == escenario
    assert cargado.horizonte == generado.horizonte
    assert cargado.metadatos["semilla"] == 2026 and cargado.metadatos["tamano"] == "pequeno"
    assert cargado.escenario.actividades["A001"].descripcion == "Instalación ñandú"
    assert cargado.huella == EscenarioGuardado.desde_generado(generado).huella


def test_escenario_sin_horizonte_se_guarda_y_recupera(tmp_path, generado):
    fuente = EscenarioGuardado(generado.escenario, None, "sin-horizonte")
    guardar_escenario(tmp_path / "e.json", fuente)
    cargado = cargar_escenario(tmp_path / "e.json")
    assert cargado.horizonte is None and cargado.nombre == "sin-horizonte"


def test_la_salida_es_determinista_y_en_utf8(tmp_path, generado):
    guardar_escenario(tmp_path / "a.json", generado)
    guardar_escenario(tmp_path / "b.json", generado)
    a, b = (json.loads((tmp_path / n).read_text(encoding="utf-8")) for n in ("a.json", "b.json"))
    a.pop("guardado_en"), b.pop("guardado_en")
    assert a == b
    assert not (tmp_path / "a.json").read_bytes().startswith(b"\xef\xbb\xbf")


@pytest.mark.parametrize("cambio, mensaje", [
    (lambda d: d["actividades"][0].update(prioridad=99), "actividades[0].prioridad"),
    (lambda d: d["recursos"][1].pop("capacidad"), "recursos[1].capacidad: falta el campo"),
    (lambda d: d["recursos"][0].update(costo_hora=-5), "recursos[0].costo_hora"),
    (lambda d: d["actividades"][4].update(dependencias=["A999"]), "A999"),
    (lambda d: d["actividades"][0].update(dependencias=["A002"]), "Ciclo"),
    (lambda d: d["actividades"][2].update(fecha_limite="mañana"), "actividades[2].fecha_limite"),
    (lambda d: d["recursos"].append(dict(d["recursos"][0])), "ID duplicado"),
    (lambda d: d.update(version_esquema=99), "versión de esquema"),
    (lambda d: d.update(tipo="ejecucion"), "tipo 'escenario'"),
])
def test_archivo_invalido_se_rechaza_indicando_el_lugar(tmp_path, generado, cambio, mensaje):
    ruta = tmp_path / "e.json"
    guardar_escenario(ruta, generado)
    if "Ciclo" in mensaje:
        _modificar(ruta, lambda d: d["actividades"][1].update(dependencias=["A001"]))
    _modificar(ruta, cambio)
    with pytest.raises(PersistenciaError, match=mensaje.replace("[", r"\[").replace("]", r"\]")):
        cargar_escenario(ruta)


@pytest.mark.parametrize("contenido, mensaje", [
    ('{"tipo": "escenario", "recursos": [', "dañado"),
    ("[1, 2, 3]", "objeto JSON"),
    ("", "dañado"),
])
def test_archivo_danado_da_error_controlado(tmp_path, contenido, mensaje):
    ruta = tmp_path / "e.json"
    ruta.write_text(contenido, encoding="utf-8")
    with pytest.raises(PersistenciaError, match=mensaje):
        cargar_escenario(ruta)


def test_archivo_inexistente_da_error_controlado(tmp_path):
    with pytest.raises(PersistenciaError, match="no existe"):
        cargar_escenario(tmp_path / "nada.json")


def test_acepta_archivos_con_bom_de_windows(tmp_path, generado):
    ruta = tmp_path / "e.json"
    guardar_escenario(ruta, generado)
    ruta.write_bytes(b"\xef\xbb\xbf" + ruta.read_bytes())
    assert cargar_escenario(ruta).escenario == generado.escenario


def test_fallo_al_escribir_conserva_el_archivo_anterior(tmp_path, generado, monkeypatch):
    ruta = tmp_path / "e.json"
    guardar_escenario(ruta, generado)
    original = ruta.read_bytes()

    def fallar(*_):
        raise OSError("disco lleno")
    monkeypatch.setattr(os, "replace", fallar)

    with pytest.raises(PersistenciaError, match="disco lleno"):
        guardar_escenario(ruta, generado)
    assert ruta.read_bytes() == original
    assert [p.name for p in tmp_path.iterdir()] == ["e.json"]


def test_datos_no_serializables_no_crean_archivo(tmp_path):
    with pytest.raises(PersistenciaError):
        escribir_json_atomico(tmp_path / "x.json", {"valor": float("nan")})
    assert not any(tmp_path.iterdir())


def test_listar_escenarios_informa_los_danados_sin_interrumpir(tmp_path, generado):
    guardar_escenario(tmp_path / "bueno.json", generado)
    (tmp_path / "malo.json").write_text("{", encoding="utf-8")
    lista = listar_escenarios(tmp_path)
    assert [(e["archivo"], e["estado"]) for e in lista] == [("bueno.json", "ok"), ("malo.json", "dañado")]
    assert lista[0]["actividades"] == 20


def test_escenario_de_ejemplo_se_carga_y_se_puede_planificar():
    ejemplo = cargar_escenario(RAIZ / "datos" / "escenario_ejemplo.json")
    assert len(ejemplo.escenario.actividades) == 20 and len(ejemplo.escenario.recursos) == 5
    resultado = AlgoritmoBase(ejemplo.escenario, ejemplo.horizonte).ejecutar()
    assert resultado.aptitud.factible and resultado.aptitud.asignadas == 18


# --- Ejecuciones --------------------------------------------------------------

def test_rf10_guardar_cerrar_reabrir_muestra_lo_mismo(tmp_path, corrida):
    fuente, resultado = corrida
    guardada = RepositorioEjecuciones(tmp_path).guardar(registro_de_genetico(resultado, fuente))
    assert guardada.id == "E001"

    # "Cerrar la aplicación": un repositorio nuevo sobre la misma carpeta.
    reabierta = RepositorioEjecuciones(tmp_path).abrir("E001")
    assert reabierta == guardada
    assert reabierta.planificacion() == resultado.planificacion
    assert reabierta.parametros["poblacion"] == 10 and reabierta.semillas == {"algoritmo": 7, "escenario": 2026}
    assert reabierta.metricas["costo"] == resultado.aptitud.costo
    assert len(reabierta.evolucion) == resultado.generaciones_ejecutadas
    assert reabierta.diagnostico["estado"] == "FACTIBLE"
    assert set(reabierta.diagnostico["pendientes"]) == set(resultado.pendientes) == {"A010", "A020"}
    assert reabierta.escenario_guardado().escenario == fuente.escenario


def test_ids_consecutivos_y_sin_sobrescribir(tmp_path, corrida):
    fuente, resultado = corrida
    repositorio = RepositorioEjecuciones(tmp_path)
    base = repositorio.guardar(registro_de_base(resultado.base, fuente))
    genetico = repositorio.guardar(registro_de_genetico(resultado, fuente))
    assert (base.id, genetico.id) == ("E001", "E002")
    assert base.algoritmo == "greedy" and base.semillas["algoritmo"] is None
    with pytest.raises(PersistenciaError, match="ya existe"):
        repositorio.guardar(genetico)
    assert [e["id"] for e in repositorio.listar()] == ["E001", "E002"]


def test_registro_conserva_la_copia_aunque_cambie_el_escenario(tmp_path, corrida):
    fuente, resultado = corrida
    escenario = generar_escenario(ConfiguracionEscenario(tamano="pequeno", semilla=2026))
    registro = registro_de_base(AlgoritmoBase(escenario.escenario, escenario.horizonte).ejecutar(), escenario)
    escenario.escenario.editar_recurso("R002", costo_hora=99_999)
    guardado = RepositorioEjecuciones(tmp_path).guardar(registro)
    recuperado = RepositorioEjecuciones(tmp_path).abrir(guardado.id).escenario_guardado()
    assert recuperado.escenario.recursos["R002"].costo_hora != 99_999


def test_ejecucion_danada_se_lista_y_no_se_abre(tmp_path, corrida):
    fuente, resultado = corrida
    repositorio = RepositorioEjecuciones(tmp_path)
    repositorio.guardar(registro_de_base(resultado.base, fuente))
    (tmp_path / "E002.json").write_text('{"tipo": "ejecucion", "version', encoding="utf-8")

    lista = repositorio.listar()
    assert [(e["id"], e["estado"]) for e in lista] == [("E001", "FACTIBLE"), ("E002", "DAÑADO")]
    with pytest.raises(PersistenciaError, match="dañado"):
        repositorio.abrir("E002")
    assert repositorio.siguiente_id() == "E003"


@pytest.mark.parametrize("cambio, mensaje", [
    (lambda d: d["escenario"]["recursos"][0].update(costo_hora=1), "huella"),
    (lambda d: d["asignaciones"][0].update(recursos_ids=["R999"]), "R999"),
    (lambda d: d["asignaciones"][0].update(actividad_id="A999"), "A999"),
    (lambda d: d.pop("diagnostico"), "diagnostico: falta el campo"),
    (lambda d: d.update(metricas=[]), "metricas"),
])
def test_ejecucion_alterada_o_con_referencias_invalidas_se_rechaza(tmp_path, corrida, cambio, mensaje):
    fuente, resultado = corrida
    RepositorioEjecuciones(tmp_path).guardar(registro_de_genetico(resultado, fuente))
    _modificar(tmp_path / "E001.json", cambio)
    with pytest.raises(PersistenciaError, match=mensaje):
        RepositorioEjecuciones(tmp_path).abrir("E001")


def test_exportar_y_eliminar(tmp_path, corrida):
    fuente, resultado = corrida
    repositorio = RepositorioEjecuciones(tmp_path / "historial")
    guardada = repositorio.guardar(registro_de_genetico(resultado, fuente))

    destino = repositorio.exportar("E001", tmp_path / "exportada.json")
    exportada = RegistroEjecucion.desde_documento(json.loads(destino.read_text(encoding="utf-8")))
    assert exportada == guardada

    repositorio.eliminar("E001")
    assert repositorio.listar() == []
    with pytest.raises(PersistenciaError, match="no existe"):
        repositorio.eliminar("E001")


@pytest.mark.parametrize("ejecucion_id", ["../E001", "E1", "e001", "E001.json", "", None])
def test_ids_invalidos_se_rechazan(tmp_path, ejecucion_id):
    with pytest.raises(PersistenciaError, match="ID de ejecución inválido"):
        RepositorioEjecuciones(tmp_path).abrir(ejecucion_id)


def test_archivo_que_contiene_otro_id_se_rechaza(tmp_path, corrida):
    fuente, resultado = corrida
    repositorio = RepositorioEjecuciones(tmp_path)
    repositorio.guardar(replace(registro_de_base(resultado.base, fuente), id="E005"))
    (tmp_path / "E005.json").rename(tmp_path / "E006.json")
    with pytest.raises(PersistenciaError, match="contiene la ejecución E005"):
        repositorio.abrir("E006")

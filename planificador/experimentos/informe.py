"""Convierte los CSV de los experimentos en las tablas del informe y del artículo.

    python -m planificador.experimentos.informe

Actualiza en docs/resultados_experimentales.md los bloques marcados con
<!-- tabla:nombre --> ... <!-- /tabla -->. El texto fuera de los bloques no se toca.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import Any

from planificador.experimentos.calidad import resumir

ORDEN_TAMANOS = ("pequeno", "mediano", "grande")
NOMBRES = {"pequeno": "Pequeño", "mediano": "Mediano", "grande": "Grande"}
COMUN = ("30", "50")        # población y generaciones comunes a los tres tamaños


@dataclass(frozen=True)
class Tabla:
    encabezado: tuple[str, ...]
    filas: tuple[tuple[str, ...], ...]

    def markdown(self) -> str:
        lineas = ["| " + " | ".join(self.encabezado) + " |",
                  "|" + "|".join("---" for _ in self.encabezado) + "|"]
        lineas += ["| " + " | ".join(fila) + " |" for fila in self.filas]
        return "\n".join(lineas)


def leer_csv(ruta: Path) -> list[dict[str, str]]:
    with ruta.open(encoding="utf-8", newline="") as archivo:
        return list(csv.DictReader(archivo))


def numero(valor: float, decimales: int = 0) -> str:
    """Formato en español: punto de miles y coma decimal."""
    texto = f"{valor:,.{decimales}f}"
    return texto.translate(str.maketrans({",": ".", ".": ","}))


def media_desviacion(filas: Sequence[dict[str, str]], clave: str, decimales: int = 0) -> str:
    media, desviacion = resumir([float(f[clave]) for f in filas])
    return f"{numero(media, decimales)} ± {numero(desviacion, decimales)}"


def _genetico(filas, tamano: str, configuracion: tuple[str, str] = COMUN) -> list[dict[str, str]]:
    return [f for f in filas if f["tamano"] == tamano and f["algoritmo"] == "genetico"
            and (f["poblacion"], f["generaciones_maximas"]) == configuracion]


def _greedy(filas, tamano: str, criterio: str) -> dict[str, str] | None:
    return next((f for f in filas if f["tamano"] == tamano and f["algoritmo"] == "greedy"
                 and f["criterio"] == criterio), None)


def _tamanos(filas) -> list[str]:
    presentes = {f["tamano"] for f in filas}
    return [t for t in ORDEN_TAMANOS if t in presentes]


_COLUMNAS = (("Asignadas", "asignadas", 0), ("Prioridad pendiente", "prioridad_pendiente", 0),
             ("Costo (₡)", "costo", 0), ("Retraso (h)", "horas_retraso", 2),
             ("Retraso ponderado", "retraso_ponderado", 2), ("Tiempo (s)", "segundos", 3))


def tabla_calidad(filas: list[dict[str, str]]) -> Tabla:
    """Inicial (dos criterios) y genético (media ± desviación de las semillas), con los parámetros comunes."""
    salida = []
    for tamano in _tamanos(filas):
        for criterio, nombre in (("prioridad", "Inicial (prioridad)"), ("fecha_limite", "Inicial (fecha límite)")):
            fila = _greedy(filas, tamano, criterio)
            if fila:
                salida.append((NOMBRES[tamano], nombre,
                               *(numero(float(fila[c]), d) for _, c, d in _COLUMNAS)))
        genetico = _genetico(filas, tamano)
        if genetico:
            salida.append((NOMBRES[tamano], f"Genético (n = {len(genetico)})",
                           *(media_desviacion(genetico, c, d) for _, c, d in _COLUMNAS)))
    return Tabla(("Escenario", "Algoritmo", *(n for n, _, _ in _COLUMNAS)), tuple(salida))


def tabla_semillas(filas: list[dict[str, str]]) -> Tabla:
    salida = [
        (NOMBRES[t], f["semilla"], f["asignadas"], f["prioridad_pendiente"], numero(float(f["costo"])),
         numero(float(f["horas_retraso"]), 2), f["generaciones"], f["motivo_parada"].replace("_", " "),
         f["veredicto"], "sí" if f["factible"] == "True" else "no")
        for t in _tamanos(filas) for f in _genetico(filas, t)
    ]
    return Tabla(("Escenario", "Semilla", "Asignadas", "Prioridad pendiente", "Costo (₡)", "Retraso (h)",
                  "Generaciones", "Parada", "Veredicto frente al inicial", "Factible"), tuple(salida))


def tabla_comun(filas: list[dict[str, str]]) -> Tabla:
    """Costo y retraso sobre las actividades asignadas por ambos planes (media de las semillas)."""
    salida = []
    for tamano in _tamanos(filas):
        genetico = _genetico(filas, tamano)
        if genetico:
            salida.append((NOMBRES[tamano], *(media_desviacion(genetico, c, d) for c, d in (
                ("comunes", 1), ("comun_costo_inicial", 0), ("comun_costo_genetico", 0),
                ("comun_retraso_inicial", 2), ("comun_retraso_genetico", 2)))))
    return Tabla(("Escenario", "Actividades comunes", "Costo inicial (₡)", "Costo genético (₡)",
                  "Retraso inicial (h)", "Retraso genético (h)"), tuple(salida))


def tabla_sensibilidad(filas: list[dict[str, str]]) -> Tabla:
    salida = []
    for tamano in _tamanos(filas):
        configuraciones = sorted(
            {(f["poblacion"], f["generaciones_maximas"]) for f in filas
             if f["tamano"] == tamano and f["algoritmo"] == "genetico"},
            key=lambda c: (int(c[0]) * int(c[1])))
        if len(configuraciones) < 2:
            continue
        for poblacion, generaciones in configuraciones:
            grupo = _genetico(filas, tamano, (poblacion, generaciones))
            salida.append((NOMBRES[tamano], f"{poblacion} × {generaciones}", *(
                media_desviacion(grupo, c, d) for c, d in (
                    ("asignadas", 1), ("costo", 0), ("horas_retraso", 2), ("generaciones", 1), ("segundos", 2)))))
    return Tabla(("Escenario", "Población × generaciones", "Asignadas", "Costo (₡)", "Retraso (h)",
                  "Generaciones ejecutadas", "Tiempo (s)"), tuple(salida))


def tabla_excel(filas: list[dict[str, str]]) -> Tabla:
    """Las dos configuraciones registradas en Resultados.xlsx (semilla 2026)."""
    salida = []
    for tamano, configuracion in (("pequeno", COMUN), ("mediano", ("40", "80"))):
        inicial = _greedy(filas, tamano, "prioridad")
        genetico = next((f for f in _genetico(filas, tamano, configuracion) if f["semilla"] == "2026"), None)
        if inicial and genetico:
            for nombre, f in (("Inicial", inicial), ("Genético", genetico)):
                salida.append((NOMBRES[tamano], f"{configuracion[0]} × {configuracion[1]}", nombre,
                               f"{f['asignadas']} / {f['pendientes']}", numero(float(f["costo"])),
                               numero(float(f["horas_retraso"]), 2)))
    return Tabla(("Escenario", "Población × generaciones", "Algoritmo", "Asignadas / pendientes",
                  "Costo (₡)", "Retraso (h)"), tuple(salida))


MIN_VALIDAS = 2         # con menos mediciones válidas no se concluye nada


@dataclass(frozen=True)
class ResumenParalelo:
    """Mediciones válidas de una combinación de carga, tamaño y cantidad de procesos."""

    evaluador: str
    tamano: str
    procesos: int               # 1 es el secuencial
    validas: int
    descartadas: int
    mediana: float | None
    minimo: float | None
    maximo: float | None
    aceleracion: float | None   # mediana de las aceleraciones de cada repetición
    equivalentes: bool
    fallos: int

    @property
    def concluyente(self) -> bool:
        return self.validas >= MIN_VALIDAS

    @property
    def eficiencia(self) -> float | None:
        return None if self.aceleracion is None or self.procesos == 1 else self.aceleracion / self.procesos


def resumen_paralelo(filas: Sequence[dict[str, str]]) -> list[ResumenParalelo]:
    """Descarta las mediciones inválidas (suspensión, batería, CPU incoherente) y resume el resto."""
    salida = []
    claves = dict.fromkeys((f["evaluador"], f["tamano"], int(f["procesos"])) for f in filas)
    for evaluador, tamano, procesos in claves:
        grupo = [f for f in filas if (f["evaluador"], f["tamano"], int(f["procesos"])) == (evaluador, tamano, procesos)]
        validas = [f for f in grupo if f.get("valida", "True") == "True"]
        tiempos = sorted(float(f["segundos"]) for f in validas)
        aceleraciones = sorted(float(f["aceleracion"]) for f in validas if f["aceleracion"])
        salida.append(ResumenParalelo(
            evaluador, tamano, procesos, len(validas), len(grupo) - len(validas),
            median(tiempos) if tiempos else None, tiempos[0] if tiempos else None,
            tiempos[-1] if tiempos else None,
            median(aceleraciones) if aceleraciones and procesos > 1 else None,
            all(f["equivalente"] == "True" for f in validas),
            sum(int(f["fallos"]) for f in validas)))
    return salida


def tabla_paralelo(filas: list[dict[str, str]]) -> Tabla:
    salida = []
    cargas = {"muestra": "Muestra aleatoria", "genetico": "Genético completo"}
    for r in resumen_paralelo(filas):
        if r.mediana is None:
            continue
        concluyente = r.concluyente and (r.procesos == 1 or r.aceleracion is not None)
        salida.append((
            cargas[r.evaluador], NOMBRES[r.tamano],
            "Secuencial" if r.procesos == 1 else f"Paralelo, {r.procesos}",
            f"{r.validas} de {r.validas + r.descartadas}",
            f"{numero(r.mediana, 3)} ({numero(r.minimo, 3)} a {numero(r.maximo, 3)})",
            "—" if r.procesos == 1 else (numero(r.aceleracion, 2) + "×" if concluyente else "no concluyente"),
            "—" if r.procesos == 1 or not concluyente else numero(r.eficiencia * 100) + " %",
            "sí" if r.equivalentes else "no", str(r.fallos)))
    orden = {n: i for i, n in enumerate(ORDEN_TAMANOS)}
    salida.sort(key=lambda f: (list(cargas.values()).index(f[0]), orden[next(k for k, v in NOMBRES.items() if v == f[1])]))
    return Tabla(("Carga", "Escenario", "Modalidad y procesos", "Mediciones válidas", "Mediana en s (mín. a máx.)",
                  "Aceleración", "Eficiencia", "Resultados equivalentes", "Fallos"), tuple(salida))


def tabla_entorno(carpeta: Path) -> Tabla:
    salida = []
    for nombre in ("calidad", "rendimiento"):
        ruta = carpeta / f"entorno_{nombre}.json"
        if not ruta.exists():
            continue
        datos: dict[str, Any] = json.loads(ruta.read_text(encoding="utf-8"))
        energia = {True: "corriente", False: "batería en algún momento", None: "no registrada"}[datos.get("con_corriente")]
        salida.append((nombre.capitalize(), datos["fecha"].replace("T", " "), datos["sistema"],
                       datos["python"], str(datos["procesadores_logicos"]), energia,
                       (datos["commit"] or "desconocido")[:7]))
    return Tabla(("Experimento", "Inicio", "Sistema", "Python", "Procesadores lógicos", "Energía",
                  "Commit base"), tuple(salida))


def generar_tablas(carpeta: Path) -> dict[str, Tabla]:
    """Las tablas disponibles según los archivos presentes en la carpeta de resultados."""
    tablas = {"entorno": tabla_entorno(carpeta)}
    calidad: dict[str, Callable] = {
        "calidad": tabla_calidad, "semillas": tabla_semillas, "comun": tabla_comun,
        "sensibilidad": tabla_sensibilidad, "excel": tabla_excel,
    }
    if (carpeta / "calidad.csv").exists():
        filas = leer_csv(carpeta / "calidad.csv")
        tablas.update({nombre: crear(filas) for nombre, crear in calidad.items()})
    if (carpeta / "paralelo.csv").exists():
        tablas["paralelo"] = tabla_paralelo(leer_csv(carpeta / "paralelo.csv"))
    return tablas


def insertar(texto: str, tablas: dict[str, Tabla]) -> str:
    """Reemplaza el contenido de cada bloque marcado cuya tabla esté disponible."""
    def reemplazo(bloque: re.Match[str]) -> str:
        tabla = tablas.get(bloque["nombre"])
        if tabla is None or not tabla.filas:
            return bloque[0]
        return f"<!-- tabla:{bloque['nombre']} -->\n{tabla.markdown()}\n<!-- /tabla -->"

    patron = r"<!-- tabla:(?P<nombre>\w+) -->.*?<!-- /tabla -->"
    return re.sub(patron, reemplazo, texto, flags=re.DOTALL)


def main() -> None:
    parser = argparse.ArgumentParser(description="Actualiza las tablas del informe de resultados.")
    parser.add_argument("--datos", default="datos/resultados")
    parser.add_argument("--documento", default="docs/resultados_experimentales.md")
    args = parser.parse_args()
    documento = Path(args.documento)
    texto = documento.read_text(encoding="utf-8")
    documento.write_text(insertar(texto, generar_tablas(Path(args.datos))), encoding="utf-8")
    print(f"Tablas actualizadas en {documento}")


if __name__ == "__main__":
    main()

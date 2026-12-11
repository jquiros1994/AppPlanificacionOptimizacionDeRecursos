"""Ejecuta los experimentos y guarda los datos crudos en CSV.

    python -m planificador.experimentos                 # todo (tarda cerca de una hora)
    python -m planificador.experimentos --solo calidad
    python -m planificador.experimentos --rapido        # prueba corta, no sirve para informar

Lleva la protección `if __name__ == "__main__"` porque el rendimiento usa procesos nuevos.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import subprocess
import sys
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Any

from planificador.algoritmos import ConfiguracionGenetica, evaluar_genetico
from planificador.experimentos.calidad import COMUN, experimento_calidad
from planificador.experimentos.rendimiento import experimento_paralelo
from planificador.experimentos.vigilancia import con_corriente, mantener_despierto
from planificador.paralelo.simulacion import evaluar_muestra

TAMANOS = ("pequeno", "mediano", "grande")
SEMILLAS = (2026, 2027, 2028, 2029, 2030)
SEMILLA_ESCENARIO = 2026
# Otras configuraciones para estudiar su efecto (en el grande tardarían demasiado).
SENSIBILIDAD = ((20, 25), (40, 80))
PROCESOS = (2, 4, 8)
EVALUACIONES = 8
# El grande tarda varios minutos por repetición; los otros son rápidos y admiten más.
REPETICIONES = {"pequeno": 5, "mediano": 5, "grande": 3}


def guardar_csv(ruta: Path, filas: list[dict[str, Any]]) -> None:
    columnas = list(dict.fromkeys(clave for fila in filas for clave in fila))
    with ruta.open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.DictWriter(archivo, columnas)
        escritor.writeheader()
        escritor.writerows(filas)


def _git(*argumentos: str) -> str | None:
    try:
        return subprocess.run(("git", *argumentos), capture_output=True, text=True,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def entorno() -> dict[str, Any]:
    """Equipo y versión del código. No incluye nombres de usuario ni del equipo."""
    cambios = _git("status", "--porcelain", "--", "planificador")
    return {
        "fecha": datetime.now().isoformat(timespec="seconds"),
        "sistema": platform.platform(),
        "python": platform.python_version(),
        "procesador": platform.processor(),
        "procesadores_logicos": os.cpu_count(),
        "con_corriente": con_corriente(),
        "commit": _git("rev-parse", "HEAD"),
        "cambios_sin_confirmar_en_planificador": cambios.splitlines() if cambios else [],
        "comando": "python -m planificador.experimentos " + " ".join(sys.argv[1:]),
    }


def calidad(salida: Path, rapido: bool) -> None:
    filas: list[dict[str, Any]] = []
    evolucion: list[dict[str, Any]] = []
    comun = ConfiguracionGenetica(poblacion=6, generaciones=3) if rapido else COMUN
    semillas = SEMILLAS[:2] if rapido else SEMILLAS
    planes = [(tamano, comun) for tamano in (TAMANOS[:1] if rapido else TAMANOS)]
    if not rapido:
        planes += [(tamano, ConfiguracionGenetica(poblacion=p, generaciones=g, paciencia=COMUN.paciencia))
                   for tamano in TAMANOS[:2] for p, g in SENSIBILIDAD]
    for tamano, configuracion in planes:
        # El algoritmo inicial no depende de los parámetros: se registra solo con la configuración común.
        criterios = ("prioridad", "fecha_limite") if configuracion == comun else ()
        nuevas, historial = experimento_calidad(
            tamano, configuracion, semillas, SEMILLA_ESCENARIO, criterios, _aviso)
        filas += nuevas
        evolucion += historial
        # Se guarda tras cada bloque para no perder datos si se interrumpe.
        guardar_csv(salida / "calidad.csv", filas)
        guardar_csv(salida / "evolucion.csv", evolucion)


def rendimiento(salida: Path, rapido: bool) -> None:
    filas: list[dict[str, Any]] = []
    tamanos = TAMANOS[:1] if rapido else TAMANOS
    procesos = (2,) if rapido else PROCESOS
    evaluaciones = 2 if rapido else EVALUACIONES
    comun = ConfiguracionGenetica(poblacion=6, generaciones=3) if rapido else COMUN
    evaluadores = (
        ("muestra", lambda horizonte: evaluar_muestra),
        # partial sí se puede enviar a otros procesos.
        ("genetico", lambda horizonte: partial(evaluar_genetico, horizonte=horizonte, configuracion=comun)),
    )
    for nombre, crear in evaluadores:
        for tamano in tamanos:
            filas += experimento_paralelo(
                tamano, nombre, crear, evaluaciones, procesos, 1 if rapido else REPETICIONES[tamano],
                semilla_escenario=SEMILLA_ESCENARIO, aviso=_aviso)
            guardar_csv(salida / "paralelo.csv", filas)


def _aviso(texto: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {texto}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Experimentos de calidad y rendimiento.")
    parser.add_argument("--solo", choices=("calidad", "rendimiento"))
    parser.add_argument("--salida", default="datos/resultados", help="Carpeta de los CSV")
    parser.add_argument("--rapido", action="store_true", help="Prueba corta para comprobar que funciona")
    parser.add_argument("--permitir-bateria", action="store_true",
                        help="Mide el rendimiento aunque el equipo use batería (las mediciones se descartan)")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    if con_corriente() is False:
        _aviso("Aviso: el equipo usa batería; los tiempos pueden no ser representativos.")
    if args.solo != "calidad" and con_corriente() is False and not args.permitir_bateria and not args.rapido:
        parser.exit(2, "Conecte el equipo a la corriente: con batería los tiempos de rendimiento no son "
                       "comparables. Use --solo calidad, o --permitir-bateria bajo su responsabilidad.\n")
    mantener_despierto(True)
    for nombre, experimento in (("calidad", calidad), ("rendimiento", rendimiento)):
        if args.solo in (None, nombre):
            datos = entorno()
            experimento(salida, args.rapido)
            datos["fin"] = datetime.now().isoformat(timespec="seconds")
            if con_corriente() is False:        # basta con que haya terminado en batería
                datos["con_corriente"] = False
            datos["rapido"] = args.rapido
            (salida / f"entorno_{nombre}.json").write_text(
                json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    mantener_despierto(False)
    _aviso(f"Experimentos terminados. Datos en {salida}")


if __name__ == "__main__":
    main()

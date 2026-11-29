"""Ejecuta el algoritmo inicial y el genético sobre un escenario y los compara (RF-04, RF-05, RF-09)."""

import argparse
import json
from pathlib import Path

from planificador.algoritmos import AlgoritmoGenetico, ConfiguracionGenetica, ResultadoGenetico
from planificador.algoritmos.algoritmo_base import CRITERIOS_ORDEN
from planificador.algoritmos.comparacion import comparar, como_texto, metricas_de_registro
from planificador.algoritmos.resultado import tabla_como_texto
from planificador.dominio import PlanificadorError, ValidacionError
from planificador.persistencia import (
    EscenarioGuardado, cargar_o_generar, registro_de_base, registro_de_genetico,
)


def _paciencia(valor: str) -> int | None:
    return None if valor.lower() == "no" else int(valor)


def _imprimir(resultado: ResultadoGenetico, escenario: EscenarioGuardado, detalle: bool) -> None:
    inicial = registro_de_base(resultado.base, escenario)
    genetico = registro_de_genetico(resultado, escenario)
    comparacion = comparar(
        metricas_de_registro(inicial, "Inicial"), metricas_de_registro(genetico, "Genético"),
    )

    resumen = escenario.resumen()
    print(f"Escenario: {resumen['nombre']} ({resumen['actividades']} actividades, "
          f"{resumen['recursos']} recursos, {resumen['recursos_activos']} activos)")
    print("Parámetros:", json.dumps(resultado.resumen()["parametros"], ensure_ascii=False))
    print(f"Criterio del algoritmo inicial: {resultado.base.descripcion_criterio}")
    print(f"Generaciones ejecutadas: {resultado.generaciones_ejecutadas} ({resultado.motivo_parada})")
    print(f"Tiempo: inicial {resultado.base.segundos:.3f} s, evolución {resultado.segundos_evolucion:.3f} s, "
          f"genético total {resultado.segundos:.3f} s (incluye el cálculo inicial)")
    print()
    print(como_texto(comparacion))
    print()

    diferencia, porcentaje = resultado.ahorro()
    if diferencia > 0:
        texto = f" ({porcentaje:.2f} %)" if porcentaje is not None else ""
        print(f"Ahorro de costo frente al inicial: {diferencia:,.2f}{texto}")
    elif diferencia < 0:
        texto = f" ({abs(porcentaje):.2f} %)" if porcentaje is not None else ""
        print(f"El costo aumentó {-diferencia:,.2f}{texto} frente al inicial.")
    else:
        print("El costo no cambió frente al inicial.")
    print()

    print(f"{'Gen.':>5}{'Mejor':>22}{'Promedio':>22}{'Peor':>22}{'Factibles':>11}")
    for registro in resultado.historial:
        print(f"{registro.generacion:>5}{registro.mejor:>22,.2f}{registro.promedio:>22,.2f}"
              f"{registro.peor:>22,.2f}{registro.factibles:>11}")

    if detalle:
        for titulo, registro in (("Algoritmo inicial", inicial), ("Algoritmo genético", genetico)):
            print()
            print(f"== {titulo}: detalle por actividad ==")
            print(tabla_como_texto(registro.tabla_actividades()))
            for incidencia in registro.diagnostico["conflictos_duros"]:
                print(f"  Conflicto {incidencia['regla']}: {incidencia['mensaje']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Ejecuta el algoritmo inicial y el genético sobre un escenario.")
    parser.add_argument("--tamano", choices=("pequeno", "mediano", "grande"), default="pequeno")
    parser.add_argument("--semilla-escenario", type=int, default=2026)
    parser.add_argument("--escenario", help="Archivo JSON de un escenario guardado (reemplaza a --tamano)")
    parser.add_argument("--criterio", choices=tuple(CRITERIOS_ORDEN), default="prioridad",
                        help="Orden del algoritmo inicial; los empates se resuelven por ID")
    parser.add_argument("--semilla", type=int, default=2026, help="Semilla del algoritmo genético")
    parser.add_argument("--poblacion", type=int, default=30)
    parser.add_argument("--generaciones", type=int, default=50)
    parser.add_argument("--prob-mutacion", type=float, default=0.02)
    parser.add_argument("--prob-cruce", type=float, default=0.9)
    parser.add_argument("--elitismo", type=int, default=2)
    parser.add_argument("--torneo", type=int, default=3)
    parser.add_argument("--paciencia", type=_paciencia, default=15, help="Entero o 'no' para desactivarla")
    parser.add_argument("--detalle", action="store_true", help="Muestra la tabla por actividad y los conflictos")
    parser.add_argument("--json", action="store_true", help="Imprime el resultado completo en JSON")
    parser.add_argument("--salida", help="Guarda el resultado completo en este archivo JSON (UTF-8)")
    args = parser.parse_args()
    try:
        escenario = cargar_o_generar(args.escenario, args.tamano, args.semilla_escenario)
        configuracion = ConfiguracionGenetica(
            poblacion=args.poblacion, generaciones=args.generaciones,
            prob_mutacion=args.prob_mutacion, prob_cruce=args.prob_cruce,
            elitismo=args.elitismo, semilla=args.semilla,
            paciencia=args.paciencia, tamano_torneo=args.torneo,
        )
        resultado = AlgoritmoGenetico(
            escenario.escenario, configuracion, escenario.horizonte, args.criterio,
        ).ejecutar()
    except ValidacionError as error:
        parser.error(str(error))
    except PlanificadorError as error:
        parser.exit(2, f"Error: {error}\n")

    if args.json or args.salida:
        inicial = registro_de_base(resultado.base, escenario)
        genetico = registro_de_genetico(resultado, escenario)
        comparacion = comparar(metricas_de_registro(inicial, "Inicial"), metricas_de_registro(genetico, "Genético"))
        datos = {
            **resultado.resumen(),
            "escenario": escenario.resumen(),
            "criterio_inicial": resultado.base.criterio,
            "tabla_inicial": [f.a_dict() for f in inicial.tabla_actividades()],
            "tabla_genetico": [f.a_dict() for f in genetico.tabla_actividades()],
            "comparacion": comparacion.a_dict(),
        }
        if args.salida:
            guardar_json(args.salida, datos)
            print(f"Resultado guardado en {args.salida}")
        else:
            print(json.dumps(datos, ensure_ascii=False, indent=2))
    else:
        _imprimir(resultado, escenario, args.detalle)


def guardar_json(ruta: str, datos: object) -> None:
    """UTF-8 sin BOM, independiente de la consola (en PowerShell 5.1, '>' escribe UTF-16)."""
    Path(ruta).write_text(json.dumps(datos, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

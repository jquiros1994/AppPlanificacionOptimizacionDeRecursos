import argparse
from dataclasses import asdict
from functools import partial
import json
from pathlib import Path

from planificador.algoritmos import ConfiguracionGenetica, evaluar_genetico
from planificador.dominio import PlanificadorError, ValidacionError
from planificador.paralelo import ConfiguracionParalela, comparar_ejecuciones
from planificador.paralelo.simulacion import evaluar_muestra
from planificador.persistencia import cargar_o_generar


def main() -> None:
    parser = argparse.ArgumentParser(description="Compara evaluaciones secuenciales y paralelas.")
    parser.add_argument("--tamano", choices=("pequeno", "mediano", "grande"), default="pequeno")
    parser.add_argument("--semilla", type=int, default=2026)
    parser.add_argument("--escenario", help="Archivo JSON de un escenario guardado (reemplaza a --tamano)")
    parser.add_argument("--evaluador", choices=("muestra", "genetico"), default="muestra",
                        help="muestra: plan aleatorio evaluado con el motor. genetico: el algoritmo "
                             "genético completo, con el horizonte del escenario")
    parser.add_argument("--poblacion", type=int, default=20, help="Solo con --evaluador genetico")
    parser.add_argument("--generaciones", type=int, default=20, help="Solo con --evaluador genetico")
    parser.add_argument("--evaluaciones", type=int, default=4)
    parser.add_argument("--procesos", type=int, default=2)
    parser.add_argument("--detalle", action="store_true", help="Incluye resultados y fallos de cada evaluación")
    parser.add_argument("--salida", help="Guarda el JSON en este archivo (UTF-8) en lugar de imprimirlo")
    args = parser.parse_args()
    try:
        escenario = cargar_o_generar(args.escenario, args.tamano, args.semilla)
        configuracion = ConfiguracionParalela(args.evaluaciones, args.procesos, args.semilla)
        if args.evaluador == "genetico":
            # partial sí se puede enviar a otros procesos; una lambda no.
            evaluador = partial(
                evaluar_genetico, horizonte=escenario.horizonte,
                configuracion=ConfiguracionGenetica(poblacion=args.poblacion, generaciones=args.generaciones),
            )
        else:
            evaluador = evaluar_muestra
    except ValidacionError as error:
        parser.error(str(error))
    except PlanificadorError as error:
        parser.exit(2, f"Error: {error}\n")
    comparacion = comparar_ejecuciones(escenario.escenario, configuracion, evaluador)
    salida = {
        "escenario": escenario.resumen(),
        "evaluador": args.evaluador,
        "comparacion": comparacion.resumen(),
    }
    if args.detalle:
        salida["secuencial"] = asdict(comparacion.secuencial)
        salida["paralelo"] = asdict(comparacion.paralelo)
    texto = json.dumps(salida, ensure_ascii=False, indent=2)
    if args.salida:
        # UTF-8 sin BOM, independiente de la consola (en PowerShell 5.1, '>' escribe UTF-16).
        Path(args.salida).write_text(texto + "\n", encoding="utf-8")
        print(f"Resultado guardado en {args.salida}")
    else:
        print(texto)
    if comparacion.aceleracion is None:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

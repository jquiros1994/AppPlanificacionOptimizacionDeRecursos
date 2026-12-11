# Evidencia de las pruebas

| Intérprete | Resultado | Salida completa |
|---|---|---|
| Python 3.14.4 | 403 pruebas, todas pasan | [pytest-3.14.txt](evidencias/pytest-3.14.txt) |
| Python 3.12 | 403 pruebas, todas pasan | [pytest-3.12.txt](evidencias/pytest-3.12.txt) |

Ejecutadas el 29-11-2026 en Windows 11, sobre el commit `5124b96` más el módulo
`experimentos` y sus pruebas.

## Repetir

```powershell
uv run python -m pytest -v
uv run --isolated --python 3.12 python -m pytest -v
```

## Cobertura por área

| Área | Archivos | Pruebas |
|---|---|---|
| Dominio y validación de datos (RF-01, RF-02) | `test_validacion_dominio`, `test_escenario`, `test_recurso`, `test_actividad`, `test_intervalo`, `test_enums_excepciones`, `test_asignacion_planificacion`, `test_dominio` | 113 |
| Reglas y factibilidad (RF-03) | `test_motor_reglas`, `test_validacion` | 42 |
| Algoritmos y optimización del decodificador (RF-04, RF-05) | `test_genetico`, `test_rendimiento` | 40 |
| Funcional (RF-06) | `test_funcional` | 13 |
| Paralelo (RF-07) | `test_paralelo` | 15 |
| Generador de escenarios (RF-08) | `test_generador_escenarios` | 25 |
| Comparación (RF-09) | `test_comparacion` | 31 |
| Persistencia (RF-10) | `test_persistencia` | 38 |
| Consola y demostración (RF-11) | `test_consola` | 75 |
| Cifras de referencia | `test_regresion` | 2 |
| Experimentos del informe | `test_experimentos` | 9 |
| **Total** | | **403** |

Las pruebas incluyen casos inválidos, límites e integración. La consola se prueba con
respuestas programadas: falta un recorrido manual en una terminal antes de la defensa.

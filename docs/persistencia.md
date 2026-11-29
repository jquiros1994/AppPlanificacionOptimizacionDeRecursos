# Persistencia de escenarios y ejecuciones

Implementa la carga y el guardado de RF-08 y el historial de RF-10 en
`planificador/persistencia`. El formato es JSON en UTF-8.

## Uso

```python
from planificador.escenarios import ConfiguracionEscenario, generar_escenario
from planificador.algoritmos import AlgoritmoGenetico, ConfiguracionGenetica
from planificador.persistencia import (
    EscenarioGuardado, RepositorioEjecuciones, cargar_escenario, guardar_escenario,
    registro_de_genetico,
)

generado = generar_escenario(ConfiguracionEscenario(tamano="mediano", semilla=2026))
guardar_escenario("datos/escenarios/mediano.json", generado)
activo = cargar_escenario("datos/escenarios/mediano.json")   # EscenarioGuardado

resultado = AlgoritmoGenetico(activo.escenario, ConfiguracionGenetica(), activo.horizonte).ejecutar()
historial = RepositorioEjecuciones()                          # datos/ejecuciones/
registro = historial.guardar(registro_de_genetico(resultado, activo))   # registro.id == "E001"

historial.listar()                 # resúmenes; los archivos dañados aparecen como DAÑADO
historial.abrir("E001")            # exactamente lo guardado, sin recalcular
historial.exportar("E001", "e001.json")
historial.eliminar("E001")         # la interfaz pide la confirmación antes
```

`EscenarioGuardado` reúne el escenario, el horizonte, un nombre y los metadatos de
origen. Es lo que reciben los algoritmos, tanto si el escenario se generó como si se
cargó de un archivo: `EscenarioGuardado.desde_generado(generado)`.

## Archivo de escenario

```json
{
  "tipo": "escenario",
  "version_esquema": 1,
  "nombre": "ejemplo-pequeno-2026",
  "guardado_en": "2026-11-27T23:04:15",
  "metadatos": {"origen": "generador", "tamano": "pequeno", "semilla": 2026, "...": "..."},
  "huella": "b0c4…",
  "horizonte": {"inicio": "2026-11-02T08:00:00", "fin": "2026-11-06T17:00:00"},
  "recursos": [
    {"id": "R001", "nombre": "Recurso 001", "tipo": "humano", "capacidad": 1,
     "costo_hora": 1000.0, "habilidades": ["calibracion"],
     "disponibilidad": [{"inicio": "2026-11-02T08:00:00", "fin": "2026-11-02T14:00:00"}],
     "estado": "activo"}
  ],
  "actividades": [
    {"id": "A001", "descripcion": "Servicio 001", "duracion_horas": 2.0, "prioridad": "baja",
     "inicio_permitido": "2026-11-02T09:00:00", "fecha_limite": "2026-11-02T11:00:00",
     "habilidades_requeridas": ["calibracion"], "cantidad_recursos": 1,
     "dependencias": [], "estado": "pendiente"}
  ]
}
```

| Campo | Valores |
|---|---|
| `tipo` de recurso | `humano`, `equipo`, `unidad_operativa` |
| `estado` de recurso | `activo`, `inactivo` |
| `prioridad` | `baja`, `media`, `alta`, `critica` (también se aceptan 1 a 4) |
| `estado` de actividad | `pendiente`, `asignada`, `completada`, `cancelada` |
| Fechas | ISO 8601, hora local sin zona horaria |
| `horizonte` | Intervalo o `null` |

`datos/escenario_ejemplo.json` es un ejemplo completo: el escenario pequeño con semilla 2026.

## Validaciones al cargar

Los datos pasan por los mismos constructores que se usan al registrar entidades
(RF-01 y RF-02). Un archivo no puede introducir datos que la interfaz rechazaría.

- Tipo de archivo y `version_esquema` compatibles.
- Todos los campos presentes y con el tipo correcto.
- Valores válidos: capacidad entera ≥ 1, costo finito ≥ 0, duración > 0, enums permitidos,
  inicio anterior al fin, etc.
- IDs únicos, dependencias existentes y sin ciclos. Las actividades pueden aparecer en
  cualquier orden.

Ante cualquier error se lanza `PersistenciaError` con la ruta, el lugar y el motivo,
por ejemplo `e.json: actividades[0].prioridad: valor no permitido 99; use 1, 2, 3, 4`.
`cargar_escenario` no devuelve nada en ese caso, así que el escenario activo de quien
llama no se reemplaza. Se aceptan archivos con BOM, como los que guardan algunos
editores de Windows.

## Archivo de ejecución

`datos/ejecuciones/E001.json`, `E002.json`… Contiene lo que pide RF-10:

| Campo | Contenido |
|---|---|
| `id`, `fecha`, `algoritmo` | `E001`, fecha local, `greedy` o `genetico` |
| `parametros` | Configuración del genético y criterio de orden del algoritmo inicial (`criterio_orden`) |
| `semillas` | `{"algoritmo": 2026, "escenario": 2026}` |
| `escenario` | **Copia completa** del escenario, con su `huella` |
| `asignaciones` | Actividad, recursos, inicio y fin |
| `metricas` | Aptitud, costo, retraso, asignadas, pendientes, factibilidad; en el genético también generaciones, motivo de parada y métricas del greedy de partida |
| `diagnostico` | Veredicto del motor (`FACTIBLE` o `NO FACTIBLE`), conflictos duros con IDs e intervalos, pendientes, violaciones por regla y retrasos |
| `pendientes` | Motivo de cada actividad sin asignar |
| `evolucion` | Mejor, promedio y peor aptitud por generación |
| `tiempos` | Segundos de cómputo |

**Por qué una copia del escenario:** reabrir una ejecución debe mostrar exactamente lo
calculado, aunque el escenario se haya editado después. Por ejemplo, RF-01 permite
desactivar un recurso que una planificación existente conserva como referencia histórica.

Al abrir una ejecución se comprueba además que la huella del escenario coincida (si no,
el archivo fue alterado) y que cada asignación referencie actividades y recursos que
existen en la copia. La huella sirve también para la comparación de RF-09: dos ejecuciones
son comparables si comparten la huella.

## Consistencia

- **Escritura atómica:** se escribe un temporal en la misma carpeta y se renombra al final.
  Un fallo deja intacto el archivo anterior y no quedan archivos a medias.
- Un ID existente nunca se sobrescribe. El siguiente ID es el mayor existente + 1.
- Solo se aceptan IDs con el formato `E001`, lo que impide rutas como `../archivo`.
- Las carpetas `datos/escenarios/` y `datos/ejecuciones/` no se versionan (`.gitignore`).

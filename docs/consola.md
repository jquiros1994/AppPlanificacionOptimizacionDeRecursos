# Consola (menú principal)

Implementa RF-11 y da acceso a RF-01 a RF-10 desde un solo menú.

## Iniciar

```powershell
uv run python -m planificador        # con pip: python -m planificador
```

Se ejecuta desde la raíz del repositorio. Los datos de trabajo se guardan en `datos/`:
los escenarios en `datos/escenarios/` y el historial en `datos/ejecuciones/`.
`datos/escenario_ejemplo.json` aparece en la lista al cargar un escenario.

## Cómo se maneja

- Cada menú es una lista numerada. `0` vuelve al menú anterior o sale.
- Los campos se validan al ingresarlos. Si uno es inválido, la consola muestra el campo y
  el motivo (`capacidad: debe ser un entero mayor o igual a 1`) y vuelve a preguntar **solo ese
  campo**. Nada se guarda hasta que todos los datos son válidos.
- **Enter** conserva el valor entre corchetes, por ejemplo `Población [30]`.
- Escribir **`cancelar`** en cualquier pregunta abandona la operación sin guardar nada.
- Fechas: `AAAA-MM-DD HH:MM`. Listas (habilidades, dependencias): separadas por comas;
  `-` significa ninguna.
- Un error nunca cierra el programa: se muestra como `Error: ...` y se vuelve al menú.
  `Ctrl+C` interrumpe la operación en curso y vuelve al menú principal.
- Cada operación informa su inicio (`Procesando: ...`), su resultado y los errores. No se
  muestra «terminado» si el proceso falló. El genético muestra el avance por generación.
- El menú principal indica el escenario activo y si tiene cambios sin guardar. Antes de
  reemplazarlo o salir, pide confirmación.

## Opciones

| Opción | Requisito | Qué hace |
|---|---|---|
| Escenarios | RF-08 | Generar (tamaño y semilla), crear uno vacío, cargar, guardar y ver el resumen |
| Recursos | RF-01 | Listar, nuevo, editar, desactivar y consultar |
| Actividades | RF-02 | Listar, nueva, editar, eliminar pendiente y ver detalle |
| Ejecutar algoritmo inicial | RF-04 | Pide el criterio de orden; muestra la tabla por actividad, los totales y los motivos de los pendientes |
| Optimización genética | RF-05 | Pide y valida los parámetros; muestra el resultado, la comparación con el inicial y la evolución |
| Validar planificación | RF-03 | Valida una ejecución guardada contra su escenario; no modifica nada |
| Comparación de resultados | RF-09 | Compara dos ejecuciones; advierte si no usaron los mismos datos |
| Análisis funcional | RF-06 | Métricas del escenario activo o de una ejecución, y las tres equivalencias funcional/imperativa |
| Procesamiento paralelo | RF-07 | Ejecuta en secuencial, en paralelo o compara las dos |
| Historial y persistencia | RF-10 | Listar, abrir, exportar y eliminar con confirmación; «Ejecutar de nuevo» |

Detalles que conviene conocer:

- **Sin escenario:** las opciones que lo necesitan responden `Debe cargar o generar un escenario`.
- **Identificadores:** cada ejecución se guarda sola y la consola muestra su ID (`E001`,
  `E002`…). El genético guarda su ejecución y la compara con el algoritmo inicial ya guardado
  para los mismos datos y criterio; si no existe, guarda también el inicial.
- **Validar** usa la copia del escenario guardada en la ejecución, así que su resultado no
  depende de ediciones posteriores. Muestra el estado, las incidencias con regla, actividad,
  recurso, descripción e intervalo, las pendientes y los retrasos en apartados separados.
- **Abrir una ejecución** muestra lo guardado sin recalcular. Después ofrece
  «Ejecutar de nuevo»: repite con los mismos datos, parámetros y semilla, guarda una ejecución
  nueva e indica si es reproducible.
- **Un archivo dañado** aparece como `DAÑADO` en el historial; al abrirlo se muestra un error
  controlado.
- **Editar recursos y actividades** valida de nuevo todos los campos. Si una dependencia
  nueva no existe o forma un ciclo, muestra la cadena (`A002 → A005 → A002`) y deja el
  escenario intacto.
- **Escenarios grandes:** el genético avisa que puede tardar. Con los valores por defecto, el grande (500 actividades) tarda cerca de un minuto.

## Demostración mínima (RF-11)

La secuencia de ocho pasos, con las opciones del menú:

1. **Escenarios** > Cargar > `datos/escenario_ejemplo.json` (o Generar).
2. **Recursos** > Listar, y **Actividades** > Listar o Ver detalle.
3. **Ejecutar algoritmo inicial**.
4. **Validar planificación** > `E001`.
5. **Optimización genética** (Enter acepta los valores por defecto).
6. **Comparación de resultados** > `E001` y `E002`.
7. **Procesamiento paralelo** > muestra > Comparar secuencial y paralelo.
8. **Escenarios** > Guardar; salir, volver a abrir el programa y usar **Historial** > Abrir `E002`.

`tests/test_consola.py` ejecuta esta secuencia completa con un guion de respuestas.

## Procesamiento paralelo en Windows

El paralelo usa procesos nuevos (`spawn`), que vuelven a importar el programa principal.
Por eso `planificador/__main__.py` tiene la protección `if __name__ == "__main__"`: sin ella,
cada proceso abriría otro menú. Un script propio que llame a `Consola` o a `comparar_ejecuciones`
debe llevar la misma protección.

## Probar la consola

`Consola` recibe la entrada, la salida y la carpeta de datos, así que se prueba sin teclado:

```python
respuestas = iter(["1", "1", "1", "", "0", "4", "1", "0"])
Consola(lambda pregunta: next(respuestas), print, "datos").ejecutar()
```

## Estructura

| Módulo | Responsabilidad |
|---|---|
| `consola.py` | Menú principal |
| `contexto.py` | Escenario activo, historial y entrada/salida |
| `entrada.py` | Conversores de texto a valores validados |
| `formularios.py` | Formularios con reintento por campo |
| `formato.py` | Tablas, detalles e informe de validación |
| `menu_escenarios.py`, `menu_datos.py`, `menu_ejecucion.py`, `menu_analisis.py`, `menu_historial.py` | Un menú por área |

La interfaz solo llama a los demás módulos: las reglas y los algoritmos no dependen de ella.

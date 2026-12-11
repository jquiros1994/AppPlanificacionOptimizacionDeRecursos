"""Genera el artículo en PDF (formato de dos columnas, estilo IEEE) desde articulo.md.

    uv run --with reportlab python docs/articulo/generar.py

El texto se edita en articulo.md. Las tablas y figuras se calculan con los CSV de
datos/resultados, así que se actualizan al repetir los experimentos. Lo marcado como
pendiente aparece en rojo en el PDF.

Formato que se reconoce: encabezado entre ---, "## sección", "### subsección", párrafos,
listas con "- ", bloques ```, *cursiva*, subíndices como p_a y las marcas
{{tabla:nombre|título}}, {{figura:nombre|título}}, {{ref:nombre}} (número de esa tabla o
figura), {{ecuacion|texto}} y {{pendiente|texto}}.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from xml.sax.saxutils import escape

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate, CondPageBreak, Frame, FrameBreak, KeepTogether, NextPageTemplate, PageTemplate,
    Paragraph, Preformatted, Spacer, Table, TableStyle,
)

from planificador.experimentos.calidad import COMUN, escenario_de_experimento, resumir
from planificador.experimentos.informe import (
    NOMBRES, ORDEN_TAMANOS, leer_csv, numero, resumen_paralelo,
)
from planificador.algoritmos.evaluador_aptitud import EvaluadorAptitud

FUENTE_MD = Path(__file__).with_name("articulo.md")
SALIDA = RAIZ / "docs" / "articulo_cientifico.pdf"
DATOS = RAIZ / "datos" / "resultados"

MARGEN_X, MARGEN_SUP, MARGEN_INF, SEPARACION = 0.67 * inch, 0.75 * inch, 0.9 * inch, 0.25 * inch
ANCHO, ALTO = letter
ANCHO_COLUMNA = (ANCHO - 2 * MARGEN_X - SEPARACION) / 2
COLORES = (colors.HexColor("#1f4e79"), colors.HexColor("#c55a11"), colors.HexColor("#548235"),
           colors.HexColor("#7030a0"), colors.HexColor("#7f7f7f"))
ROMANOS = ("I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII")


def registrar_fuentes() -> None:
    """Times New Roman y Consolas de Windows: incluyen ₡ y los símbolos matemáticos usados."""
    carpeta = Path("C:/Windows/Fonts")
    archivos = {"Texto": "times.ttf", "Texto-Negrita": "timesbd.ttf", "Texto-Cursiva": "timesi.ttf",
                "Texto-NegritaCursiva": "timesbi.ttf", "Codigo": "consola.ttf"}
    faltan = [f for f in archivos.values() if not (carpeta / f).exists()]
    if faltan:
        raise SystemExit(f"Faltan fuentes en {carpeta}: {', '.join(faltan)}. Genere el PDF en Windows.")
    for nombre, archivo in archivos.items():
        pdfmetrics.registerFont(TTFont(nombre, str(carpeta / archivo)))
    pdfmetrics.registerFontFamily("Texto", normal="Texto", bold="Texto-Negrita",
                                  italic="Texto-Cursiva", boldItalic="Texto-NegritaCursiva")


def estilos() -> dict[str, ParagraphStyle]:
    base = ParagraphStyle("texto", fontName="Texto", fontSize=10, leading=11.8,
                          alignment=TA_JUSTIFY, firstLineIndent=12, spaceAfter=2)
    nuevo = lambda nombre, **kw: ParagraphStyle(nombre, parent=base, **kw)
    return {
        "texto": base,
        "titulo": nuevo("titulo", fontSize=22, leading=26, alignment=TA_CENTER, firstLineIndent=0),
        "autor": nuevo("autor", fontSize=10.5, leading=13, alignment=TA_CENTER, firstLineIndent=0),
        "resumen": nuevo("resumen", fontName="Texto-Negrita", fontSize=9, leading=10.4, firstLineIndent=10),
        "seccion": nuevo("seccion", alignment=TA_CENTER, firstLineIndent=0, spaceBefore=8,
                         spaceAfter=4, keepWithNext=1),
        "subseccion": nuevo("subseccion", fontName="Texto-Cursiva", alignment=TA_LEFT,
                            firstLineIndent=0, spaceBefore=5, spaceAfter=2, keepWithNext=1),
        "lista": nuevo("lista", leftIndent=14, firstLineIndent=-9, alignment=TA_LEFT),
        "ecuacion": nuevo("ecuacion", alignment=TA_CENTER, firstLineIndent=0, spaceBefore=4, spaceAfter=5),
        "codigo": ParagraphStyle("codigo", fontName="Codigo", fontSize=7.2, leading=8.6,
                                 leftIndent=4, spaceBefore=3, spaceAfter=5),
        "leyenda": nuevo("leyenda", fontSize=8, leading=9.4, alignment=TA_CENTER, firstLineIndent=0),
        "celda": nuevo("celda", fontSize=7.4, leading=8.6, alignment=TA_CENTER, firstLineIndent=0, spaceAfter=0),
        "referencia": nuevo("referencia", fontSize=8, leading=9.4, leftIndent=18, firstLineIndent=-18),
        "pendiente": nuevo("pendiente", textColor=colors.red, firstLineIndent=0, spaceBefore=3,
                           borderColor=colors.red, borderWidth=0.7, borderPadding=3, spaceAfter=8),
    }


def en_linea(texto: str) -> str:
    texto = escape(texto)
    texto = re.sub(r"\b([A-Za-z])_(max|[a-z])\b", r"<i>\1</i><sub>\2</sub>", texto)
    texto = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", texto)
    return re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<i>\1</i>", texto)


# --- Tablas ------------------------------------------------------------------------------

def _tabla(encabezado, filas, anchos, estilo) -> Table:
    celdas = [[Paragraph(escape(str(c)), estilo["celda"]) for c in fila] for fila in (encabezado, *filas)]
    tabla = Table(celdas, colWidths=[a * ANCHO_COLUMNA for a in anchos], repeatRows=1)
    tabla.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (-1, 0), 0.8, colors.black),
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, colors.black),
        ("LINEBELOW", (0, -1), (-1, -1), 0.8, colors.black),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 1.5), ("RIGHTPADDING", (0, 0), (-1, -1), 1.5),
        ("TOPPADDING", (0, 0), (-1, -1), 1), ("BOTTOMPADDING", (0, 0), (-1, -1), 1.5),
    ]))
    return tabla


def _genetico(filas, tamano, poblacion="30", generaciones="50"):
    return [f for f in filas if f["tamano"] == tamano and f["algoritmo"] == "genetico"
            and f["poblacion"] == poblacion and f["generaciones_maximas"] == generaciones]


def _pm(filas, clave, decimales=0) -> str:
    media, desviacion = resumir([float(f[clave]) for f in filas])
    if desviacion == 0:
        return numero(media, decimales)
    return f"{numero(media, decimales)} ± {numero(desviacion, decimales)}"


def datos_tabla(nombre: str):
    """(encabezado, filas, anchos relativos a la columna) o None si aún no hay datos."""
    if nombre == "escenarios":
        filas = []
        for tamano in ORDEN_TAMANOS:
            r = escenario_de_experimento(tamano, 2026).resumen()
            filas.append((NOMBRES[tamano], r["actividades"], f"{r['recursos']} ({r['recursos_activos']})",
                          r["dependencias"]))
        return ("Escenario", "Actividades", "Recursos (activos)", "Dependencias"), filas, (0.28, 0.22, 0.28, 0.22)

    if nombre == "paralelo":
        ruta = DATOS / "paralelo.csv"
        if not ruta.exists():
            return None
        resumenes = [r for r in resumen_paralelo(leer_csv(ruta)) if r.evaluador == "genetico" and r.mediana]
        secuenciales = {r.tamano: r for r in resumenes if r.procesos == 1}
        filas = []
        for r in sorted(resumenes, key=lambda r: (ORDEN_TAMANOS.index(r.tamano), r.procesos)):
            if r.procesos == 1:
                continue
            ok = r.concluyente and r.aceleracion is not None and r.tamano in secuenciales
            filas.append((NOMBRES[r.tamano], r.procesos, f"{r.validas}/{r.validas + r.descartadas}",
                          numero(secuenciales[r.tamano].mediana, 1) if r.tamano in secuenciales else "—",
                          numero(r.mediana, 1), numero(r.aceleracion, 2) + "×" if ok else "n. c.",
                          numero(r.eficiencia * 100) + " %" if ok else "n. c."))
        return (("Escenario", "Proc.", "Válidas", "Secuencial (s)", "Paralelo (s)", "Aceleración", "Eficiencia"),
                filas, (0.17, 0.09, 0.12, 0.19, 0.17, 0.14, 0.12))

    if nombre == "reglas":
        filas = [
            ("Referencias", "REFERENCIA_ACTIVIDAD, REFERENCIA_RECURSO"),
            ("Habilidades", "HABILIDADES"),
            ("Recurso activo", "RECURSO_INACTIVO"),
            ("Disponibilidad", "DISPONIBILIDAD"),
            ("Capacidad", "CAPACIDAD"),
            ("Cantidad", "CANTIDAD_RECURSOS"),
            ("Dependencias", "DEPENDENCIAS, DEPENDENCIA_SIN_ASIGNACION, DEPENDENCIA_CANCELADA"),
            ("Inicio permitido", "INICIO_PERMITIDO"),
            ("Integridad", "ASIGNACION_DUPLICADA, DURACION_INCORRECTA, ESTADO_NO_PLANIFICABLE"),
        ]
        return ("Restricción", "Códigos de incidencia"), filas, (0.27, 0.73)

    if nombre == "parametros":
        c = COMUN
        filas = [("Población", c.poblacion, "20 y 40"), ("Generaciones máximas", c.generaciones, "25 y 80"),
                 ("Paciencia", c.paciencia, "—"), ("Probabilidad de cruce", numero(c.prob_cruce, 2), "—"),
                 ("Probabilidad de mutación por gen", numero(c.prob_mutacion, 2), "—"),
                 ("Elitismo", c.elitismo, "—"), ("Tamaño del torneo", c.tamano_torneo, "—"),
                 ("Semillas", "2026 a 2030", "iguales")]
        return ("Parámetro", "Valor común", "Sensibilidad"), filas, (0.5, 0.27, 0.23)

    datos = leer_csv(DATOS / "calidad.csv")
    greedy = {(f["tamano"], f["criterio"]): f for f in datos if f["algoritmo"] == "greedy"}

    if nombre == "calidad":
        filas = []
        for tamano in ORDEN_TAMANOS:
            for criterio, etiqueta in (("prioridad", "Prioridad"), ("fecha_limite", "Fecha lím.")):
                f = [greedy[tamano, criterio]]
                filas.append((NOMBRES[tamano], etiqueta, _pm(f, "asignadas"), _pm(f, "prioridad_pendiente"),
                              _pm(f, "costo"), _pm(f, "horas_retraso", 1)))
            f = _genetico(datos, tamano)
            filas.append((NOMBRES[tamano], "Genético", _pm(f, "asignadas"), _pm(f, "prioridad_pendiente"),
                          _pm(f, "costo"), _pm(f, "horas_retraso", 1)))
        return (("Escen.", "Algoritmo", "Asig.", "Prior. pend.", "Costo (₡)", "Retraso (h)"),
                filas, (0.14, 0.17, 0.11, 0.13, 0.25, 0.20))

    if nombre == "comun":
        filas = []
        for tamano in ORDEN_TAMANOS:
            f = _genetico(datos, tamano)
            filas.append((NOMBRES[tamano], _pm(f, "comun_costo_inicial"), _pm(f, "comun_costo_genetico"),
                          _pm(f, "comun_retraso_inicial", 1), _pm(f, "comun_retraso_genetico", 1)))
        return (("Escen.", "Costo inicial", "Costo genético", "Retraso inicial", "Retraso genético"),
                filas, (0.14, 0.23, 0.25, 0.19, 0.19))

    if nombre == "sensibilidad":
        filas = []
        for poblacion, generaciones in (("20", "25"), ("30", "50"), ("40", "80")):
            f = _genetico(datos, "mediano", poblacion, generaciones)
            filas.append((f"{poblacion} × {generaciones}", _pm(f, "costo"), _pm(f, "horas_retraso", 2),
                          _pm(f, "generaciones", 1), _pm(f, "segundos", 1)))
        return (("Pob. × gen.", "Costo (₡)", "Retraso (h)", "Gen. ejec.", "Tiempo (s)"),
                filas, (0.17, 0.27, 0.22, 0.17, 0.17))

    if nombre == "tiempos":
        filas = []
        for tamano in ORDEN_TAMANOS:
            filas.append((NOMBRES[tamano],
                          numero(float(greedy[tamano, "prioridad"]["segundos"]), 3),
                          numero(float(greedy[tamano, "fecha_limite"]["segundos"]), 3),
                          _pm(_genetico(datos, tamano), "segundos", 2)))
        return (("Escenario", "Inicial (prioridad)", "Inicial (fecha límite)", "Genético 30 × 50"),
                filas, (0.22, 0.24, 0.26, 0.28))
    raise ValueError(f"tabla desconocida: {nombre}")


# --- Figuras -----------------------------------------------------------------------------

def figura_arquitectura() -> Drawing:
    d = Drawing(ANCHO_COLUMNA, 150)

    def caja(x, y, ancho, texto):
        d.add(Rect(x, y, ancho, 20, fillColor=colors.HexColor("#eef3f8"), strokeColor=COLORES[0], strokeWidth=0.8))
        d.add(String(x + ancho / 2, y + 7, texto, fontName="Texto", fontSize=7.6, textAnchor="middle"))

    caja(0, 126, ANCHO_COLUMNA, "interfaz (menú de consola)")
    nombres = ("algoritmos", "paralelo", "funcional", "persistencia", "escenarios")
    ancho = (ANCHO_COLUMNA - 4 * 4) / 5
    for i, nombre in enumerate(nombres):
        caja(i * (ancho + 4), 84, ancho, nombre)
    caja(0, 42, ANCHO_COLUMNA, "reglas (motor declarativo de restricciones)")
    caja(0, 0, ANCHO_COLUMNA, "dominio (entidades, invariantes y validadores)")
    for y in (112, 70, 28):
        d.add(Line(ANCHO_COLUMNA / 2, y + 9, ANCHO_COLUMNA / 2, y - 4, strokeColor=colors.black, strokeWidth=0.8))
        d.add(Line(ANCHO_COLUMNA / 2, y - 4, ANCHO_COLUMNA / 2 - 3, y + 1, strokeWidth=0.8))
        d.add(Line(ANCHO_COLUMNA / 2, y - 4, ANCHO_COLUMNA / 2 + 3, y + 1, strokeWidth=0.8))
    return d


def _lineas(series, etiquetas, eje_x, eje_y, formato_y="%.2f") -> Drawing:
    d = Drawing(ANCHO_COLUMNA, 150)
    grafico = LinePlot()
    grafico.x, grafico.y, grafico.width, grafico.height = 36, 36, ANCHO_COLUMNA - 46, 94
    grafico.data = series
    for i in range(len(series)):
        grafico.lines[i].strokeColor = COLORES[i % len(COLORES)]
        grafico.lines[i].strokeWidth = 0.9
    valores = [y for serie in series for _, y in serie]
    margen = (max(valores) - min(valores)) * 0.08 or 1
    grafico.yValueAxis.valueMin = min(valores) - margen
    grafico.yValueAxis.valueMax = max(valores) + margen
    grafico.yValueAxis.labelTextFormat = formato_y
    for eje in (grafico.xValueAxis, grafico.yValueAxis):
        eje.labels.fontName, eje.labels.fontSize = "Texto", 7
    d.add(grafico)
    d.add(String(36 + grafico.width / 2, 16, eje_x, fontName="Texto", fontSize=7.5, textAnchor="middle"))
    d.add(String(2, 138, eje_y, fontName="Texto", fontSize=7.5))
    paso = (ANCHO_COLUMNA - 36) / max(len(etiquetas), 1)
    for i, etiqueta in enumerate(etiquetas):
        x = 36 + i * paso
        d.add(Line(x, 6, x + 10, 6, strokeColor=COLORES[i % len(COLORES)], strokeWidth=1.8))
        d.add(String(x + 13, 3.5, etiqueta, fontName="Texto", fontSize=7))
    return d


def figura_convergencia(tamano: str) -> Drawing:
    """La penalización por pendientes separa las dos partes de la aptitud: F = P·prioridad + resto."""
    guardado = escenario_de_experimento(tamano, 2026)
    penalizacion = EvaluadorAptitud(guardado.escenario, guardado.horizonte).penalizacion_pendiente
    filas = [f for f in leer_csv(DATOS / "evolucion.csv") if f["tamano"] == tamano
             and f["poblacion"] == "30" and f["generaciones_maximas"] == "50"]
    semillas = sorted({f["semilla"] for f in filas})
    series = []
    for semilla in semillas:
        puntos = []
        for f in (f for f in filas if f["semilla"] == semilla):
            valor = float(f["mejor_historico"])
            pendiente = int(valor // penalizacion)
            y = pendiente if tamano == "grande" else (valor - pendiente * penalizacion) / 1e6
            puntos.append((int(f["generacion"]), y))
        series.append(puntos)
    eje_y = "Prioridad pendiente" if tamano == "grande" else "Costo + retraso ponderado (millones)"
    return _lineas(series, semillas, "Generación", eje_y, "%.0f" if tamano == "grande" else "%.2f")


def figura_aceleracion() -> Drawing | None:
    ruta = DATOS / "paralelo.csv"
    if not ruta.exists():
        return None
    resumenes = [r for r in resumen_paralelo(leer_csv(ruta))
                 if r.evaluador == "genetico" and r.procesos > 1 and r.concluyente and r.aceleracion]
    tamanos = [t for t in ORDEN_TAMANOS if any(r.tamano == t for r in resumenes)]
    if not tamanos:
        return None
    series = [[(r.procesos, r.aceleracion) for r in sorted(resumenes, key=lambda r: r.procesos)
               if r.tamano == tamano] for tamano in tamanos]
    return _lineas(series, [NOMBRES[t] for t in tamanos], "Procesos", "Aceleración (mediana)", "%.1f")


def figura(nombre: str) -> Drawing | None:
    if nombre == "arquitectura":
        return figura_arquitectura()
    if nombre == "aceleracion":
        return figura_aceleracion()
    return figura_convergencia(nombre.removeprefix("convergencia_"))


# --- Documento ---------------------------------------------------------------------------

def leer_fuente() -> tuple[dict[str, str], str]:
    _, cabecera, cuerpo = FUENTE_MD.read_text(encoding="utf-8").split("---\n", 2)
    datos = dict(linea.split(": ", 1) for linea in cabecera.strip().splitlines())
    return datos, cuerpo


def resolver_referencias(cuerpo: str) -> str:
    """Sustituye {{ref:nombre}} por el número de la tabla (romano) o de la figura."""
    numeros = {}
    for tipo in ("tabla", "figura"):
        nombres = re.findall(r"\{\{" + tipo + r":(\w+)\|", cuerpo)
        numeros.update({n: ROMANOS[i] if tipo == "tabla" else str(i + 1) for i, n in enumerate(nombres)})
    return re.sub(r"\{\{ref:(\w+)\}\}", lambda m: numeros[m[1]], cuerpo)


def construir_historia(estilo) -> list:
    datos, cuerpo = leer_fuente()
    cuerpo = resolver_referencias(cuerpo)
    historia: list = [
        Paragraph(escape(datos["titulo"]), estilo["titulo"]), Spacer(1, 8),
        *(Paragraph(escape(datos[c]), estilo["autor"]) for c in ("autores", "afiliacion", "curso", "correo")),
        NextPageTemplate("columnas"), FrameBreak(),
    ]
    contadores = {"seccion": 0, "subseccion": 0, "tabla": 0, "figura": 0}
    en_referencias = False
    bloques = re.split(r"(```.*?```)", cuerpo, flags=re.DOTALL)
    for bloque in bloques:
        if bloque.startswith("```"):
            historia.append(Preformatted(bloque.strip("`").strip("\n"), estilo["codigo"]))
            continue
        for parte in re.split(r"\n\s*\n", bloque):
            parte = parte.strip()
            if not parte:
                continue
            marca = re.fullmatch(r"\{\{(tabla|figura):(\w+)\|(.+?)\}\}", parte)
            if parte.startswith("### "):
                letra = "ABCDEFGHIJKL"[contadores["subseccion"]]
                contadores["subseccion"] += 1
                # Justo después del título de sección no se corta: quedaría huérfano.
                tras_seccion = getattr(historia[-1], "style", None) is estilo["seccion"]
                historia += [] if tras_seccion else [CondPageBreak(50)]
                historia.append(Paragraph(f"{letra}. {en_linea(parte[4:])}", estilo["subseccion"]))
            elif parte.startswith("## "):
                titulo = parte[3:]
                en_referencias = titulo == "Referencias"
                if en_referencias:
                    etiqueta = titulo.upper()
                else:
                    etiqueta = f"{ROMANOS[contadores['seccion']]}. {titulo.upper()}"
                    contadores["seccion"] += 1
                contadores["subseccion"] = 0
                historia += [CondPageBreak(100), Paragraph(escape(etiqueta), estilo["seccion"])]
            elif marca and marca[1] == "tabla":
                contadores["tabla"] += 1
                rotulo = Paragraph(f"TABLA {ROMANOS[contadores['tabla'] - 1]}<br/>{en_linea(marca[3])}", estilo["leyenda"])
                contenido = datos_tabla(marca[2])
                cuerpo_tabla = (_tabla(*contenido, estilo) if contenido
                                else Paragraph("PENDIENTE: faltan las mediciones.", estilo["pendiente"]))
                historia.append(KeepTogether([Spacer(1, 4), rotulo, Spacer(1, 3), cuerpo_tabla, Spacer(1, 7)]))
            elif marca:
                contadores["figura"] += 1
                dibujo = figura(marca[2]) or Paragraph("PENDIENTE: faltan las mediciones.", estilo["pendiente"])
                rotulo = Paragraph(f"Fig. {contadores['figura']}. {en_linea(marca[3])}", estilo["leyenda"])
                historia.append(KeepTogether([Spacer(1, 4), dibujo, Spacer(1, 3), rotulo, Spacer(1, 7)]))
            elif parte.startswith("{{ecuacion|"):
                historia.append(Paragraph(en_linea(parte[len("{{ecuacion|"):-2]), estilo["ecuacion"]))
            elif parte.startswith("{{pendiente|"):
                historia.append(Paragraph("PENDIENTE: " + en_linea(parte[len("{{pendiente|"):-2]), estilo["pendiente"]))
            elif parte.startswith("*Resumen*") or parte.startswith("*Palabras clave*"):
                historia.append(Paragraph(en_linea(parte), estilo["resumen"]))
            elif parte.startswith("- "):
                historia += [Paragraph("• " + en_linea(linea[2:]), estilo["lista"]) for linea in parte.splitlines()]
            else:
                texto = en_linea(" ".join(parte.splitlines()))
                historia.append(Paragraph(texto, estilo["referencia" if en_referencias else "texto"]))
    return historia


def generar(salida: Path = SALIDA) -> None:
    registrar_fuentes()
    alto_util = ALTO - MARGEN_SUP - MARGEN_INF
    alto_titulo = 1.75 * inch
    margenes = dict(leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)

    def columnas(alto, prefijo):
        return [Frame(MARGEN_X + i * (ANCHO_COLUMNA + SEPARACION), MARGEN_INF, ANCHO_COLUMNA, alto,
                      id=f"{prefijo}{i}", **margenes) for i in range(2)]

    def numerar(lienzo, documento):
        lienzo.setFont("Texto", 8)
        lienzo.drawCentredString(ANCHO / 2, MARGEN_INF / 2, str(documento.page))

    portada = Frame(MARGEN_X, ALTO - MARGEN_SUP - alto_titulo, ANCHO - 2 * MARGEN_X, alto_titulo,
                    id="titulo", **margenes)
    documento = BaseDocTemplate(str(salida), pagesize=letter, title=leer_fuente()[0]["titulo"])
    documento.addPageTemplates([
        PageTemplate("primera", [portada, *columnas(alto_util - alto_titulo, "p")], onPage=numerar),
        PageTemplate("columnas", columnas(alto_util, "c"), onPage=numerar),
    ])
    documento.build(construir_historia(estilos()))
    print(f"Artículo generado en {salida} ({documento.page} páginas)")


if __name__ == "__main__":
    generar()

"""Generador reproducible del Documento Técnico de FLAImage en formato Word (.docx) y PDF (.pdf).

Garantiza una extensión controlada entre 5 y 8 páginas e incluye:
- Portada con el Imagotipo oficial de FLAImage
- Alcance, arquitectura, tecnologías vigentes, flujo de IA, costes y tokens
- Seguridad criptográfica (AES-256-GCM, PBKDF2, SHA-256), privacidad y gobernanza
- Limitaciones, política de uso ético y bibliografía con citas formales
"""

from __future__ import annotations

from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    Image as RLImage,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
DOCS_DIR = ROOT_DIR / "docs"
ASSETS_DIR = ROOT_DIR / "assets"
IMAGOTIPO_PATH = ASSETS_DIR / "imagotipo.jpg"
ARCH_IMG_PATH = DOCS_DIR / "architecture_diagram.png"
DOCX_OUT = DOCS_DIR / "FLAImage_Documento_Tecnico.docx"
PDF_OUT = DOCS_DIR / "FLAImage_Documento_Tecnico.pdf"


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default(size=size)


def create_architecture_diagram(output_path: Path) -> None:
    """Genera un diagrama visual limpio de la arquitectura de FLAImage."""
    w, h = 1400, 620
    img = Image.new("RGB", (w, h), (248, 250, 252))
    draw = ImageDraw.Draw(img)
    font_header = _load_font(22, bold=True)
    font_box_title = _load_font(17, bold=True)
    font_box_body = _load_font(15, bold=False)

    # Título
    draw.rectangle((0, 0, w, 64), fill=(15, 23, 42))
    draw.text((32, 18), "ARQUITECTURA DE FLAIMAGE · FLUJO SEGURO DE GENERACION Y APROBACION", fill=(56, 189, 248), font=font_header)

    boxes = [
        (32, 110, 272, 300, (224, 242, 254), (2, 132, 199), "1. INTERFAZ WEB\n(Streamlit UI)", "Login PBKDF2-SHA256\nRoles Usuario/Aprobador\nChat tipo ChatGPT\nEstilos y Galeria"),
        (312, 110, 552, 300, (254, 243, 199), (217, 119, 6), "2. MODERACION ETICA\n(2 Capas)", "Reglas locales\nOpenAI API gratuita\n(omni-moderation-latest)\nBloqueo preventivo"),
        (592, 110, 842, 300, (237, 233, 254), (109, 40, 217), "3. ASISTENTE CLAUDE\n(OpenRouter API)", "Correccion ortografica\nTraduccion tecnica EN\nAmpliacion de ideas\nConteo exacto tokens"),
        (882, 110, 1132, 300, (220, 252, 231), (5, 150, 105), "4. STABLE DIFFUSION\n(Stability AI / HF)", "SD 3.5 Large / Medium\nStable Image Core\nAnime, Acuarela, Lapiz,\n3D y Editorial"),
        (1172, 110, 1372, 300, (241, 245, 249), (51, 65, 85), "5. CIFRADO\nAES-256-GCM", "Nonce 12B unico\nEtiqueta AEAD\nHuella SHA-256\nAlmacen seguro"),
    ]

    for x1, y1, x2, y2, fill, stroke, title, body in boxes:
        draw.rounded_rectangle((x1, y1, x2, y2), radius=14, fill=fill, outline=stroke, width=3)
        draw.text((x1 + 14, y1 + 14), title, fill=(15, 23, 42), font=font_box_title)
        draw.line((x1 + 12, y1 + 64, x2 - 12, y1 + 64), fill=stroke, width=2)
        draw.text((x1 + 14, y1 + 76), body, fill=(30, 41, 59), font=font_box_body)

    # Flechas horizontales
    arrows = [(272, 312), (552, 592), (842, 882), (1132, 1172)]
    for ax1, ax2 in arrows:
        draw.line((ax1 + 4, 205, ax2 - 6, 205), fill=(71, 85, 105), width=3)
        draw.polygon([(ax2 - 6, 198), (ax2, 205), (ax2 - 6, 212)], fill=(71, 85, 105))

    # Capa inferior de persistencia y gobernanza
    draw.rounded_rectangle((32, 365, 675, 575), radius=16, fill=(239, 246, 255), outline=(37, 99, 235), width=3)
    draw.text((54, 384), "6. PERSISTENCIA DUAL: SQLITE LOCAL (WAL) + TURSO (LIBSQL)", fill=(30, 58, 138), font=font_box_title)
    draw.text(
        (54, 424),
        "• users: autenticacion y rol (Usuario / Aprobador)\n"
        "• images: estado (pending/approved/rejected), blob AES-256-GCM y SHA-256\n"
        "• usage_logs / audit_logs: tokens LLM, creditos SD, coste y auditoria",
        fill=(30, 41, 59),
        font=font_box_body,
    )

    draw.rounded_rectangle((715, 365, 1372, 575), radius=16, fill=(236, 253, 245), outline=(16, 185, 129), width=3)
    draw.text((738, 384), "7. GOBERNANZA HUMAN-IN-THE-LOOP Y GALERIA APROBADA", fill=(6, 95, 70), font=font_box_title)
    draw.text(
        (738, 424),
        "• Toda pieza generada nace en estado 'pending' para revision humana.\n"
        "• El Aprobador revisa prompt, moderacion y coste antes de aprobar.\n"
        "• La Galeria descifra en memoria verificando etiqueta GCM y SHA-256.",
        fill=(30, 41, 59),
        font=font_box_body,
    )

    # Conectores verticales
    draw.line((1272, 300, 1272, 365), fill=(71, 85, 105), width=3)
    draw.line((432, 300, 432, 365), fill=(71, 85, 105), width=3)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(output_path, format="PNG")


SECTIONS: list[tuple[str, list[str]]] = [
    (
        "1. Resumen Ejecutivo y Nombre de la Aplicación",
        [
            "FLAImage es una aplicación web diseñada para una microempresa de diseño gráfico que integra modelos de inteligencia artificial generativa de última generación bajo un marco de seguridad, trazabilidad y gobernanza empresarial. Su propósito principal consiste en permitir a los diseñadores transformar descripciones en lenguaje natural en piezas visuales de alta calidad mediante Stable Diffusion, manteniendo un flujo de supervisión humana previo a la publicación corporativa.",
            "El proyecto ha sido concebido con un enfoque formativo y profesional propio de un Máster en Inteligencia Artificial, sustituyendo la dependencia exclusiva de infraestructura propietaria (como Amazon Bedrock en el enunciado base) por una arquitectura modular, portable, auditable y económicamente transparente. Asimismo, la plataforma incorpora el imagotipo corporativo de FLAImage y una interfaz conversacional inspirada en asistentes modernos como ChatGPT y Gemini.",
        ],
    ),
    (
        "2. Alcances Funcionales y Roles del Sistema",
        [
            "El alcance funcional cubre el ciclo completo de ideación, optimización de prompts, moderación ética, generación visual, cifrado en reposo, control de consumo y aprobación final. El sistema inicia obligatoriamente en una pantalla de autenticación con inicio de sesión y registro sujeto a la aceptación explícita de la Política de Uso Ético.",
            "Para operar en entornos multiusuario concurrentes, FLAImage define dos roles diferenciados: el rol Usuario (diseñador gráfico), habilitado para redactar prompts, utilizar el asistente Claude, generar imágenes, aplicar al menos tres variaciones estilísticas predeterminadas (Anime, Acuarela, Estilo Lápiz, además de Fotorrealismo Editorial y Arte Digital 3D) y consultar la galería aprobada; y el rol Aprobador (director creativo), encargado de revisar la cola de imágenes pendientes, aprobarlas o rechazarlas con observaciones y auditar métricas globales de costes y seguridad.",
        ],
    ),
    (
        "3. Arquitectura Técnica y Tecnologías Utilizadas",
        [
            "FLAImage adopta una arquitectura modular en Python organizada por capas de responsabilidad: presentación web con Streamlit (app.py y src/ui_styles.py), lógica de identidad y negocio (src/auth.py), persistencia relacional dual (src/db.py), criptografía autenticada (src/crypto_utils.py), moderación preventiva (src/moderation.py), ingeniería de prompts con Claude (src/llm_claude.py) y generación visual con Stable Diffusion (src/sd_client.py).",
            "Para la base de datos se ha seleccionado SQLite en modo Write-Ahead Logging (WAL) en desarrollo local, complementado con compatibilidad nativa hacia Turso (libSQL) en despliegue en la nube. Esta decisión permite aprender SQL relacional estándar de SQLite evitando la pérdida de datos en contenedores efímeros (como Streamlit Community Cloud) y los bloqueos de escritura concurrente ('database is locked') cuando varios diseñadores operan simultáneamente.",
        ],
    ),
    (
        "4. Uso e Implementación de Inteligencia Artificial",
        [
            "La capa de IA de FLAImage combina tres capacidades complementarias. En primer lugar, integra modelos Anthropic Claude (como Claude Haiku 4.5 y Claude Sonnet 4.5) a través de la API unificada de OpenRouter para corregir ortografía, traducir ideas del español al inglés técnico, ampliar descripciones visuales (iluminación, composición, lente y materiales) y proponer tres direcciones creativas antes de generar.",
            "En segundo lugar, la generación visual se apoya en modelos de difusión latente y rectificada de la familia Stable Diffusion (SD 3.5 Large, Large Turbo, Medium, SDXL y Stable Image Core) y FLUX (Black Forest Labs vía OpenRouter). Cabe destacar que Stability AI retiró sus endpoints directos de imagen en api.stability.ai el 10 de diciembre de 2026, transfiriendo su compatibilidad v2beta a Comfy Platform (stability.comfy.org), por lo que FLAImage soporta tanto esa ruta como Hugging Face Inference, OpenRouter FLUX y OpenAI GPT Image.",
        ],
    ),
    (
        "5. Estimación de Costes, Tokens y Transparencia de Consumo",
        [
            "Uno de los pilares didácticos de FLAImage es la medición transparente de consumo tras cada generación, notificando al usuario los tokens utilizados y su equivalente económico. Es importante distinguir que los modelos de lenguaje (Claude) facturan por millón de tokens de entrada y salida, mientras que Stable Diffusion en la API de Stability AI factura una tarifa fija en créditos por imagen ($0.01 USD por crédito) independientemente de la longitud del prompt.",
            "Para garantizar la trazabilidad contable de la microempresa, cada llamada a OpenRouter captura el objeto usage real (prompt_tokens, completion_tokens, total_tokens y usage.cost) y cada generación gráfica registra los créditos y el coste USD asociado en la tabla usage_logs. De este modo, tanto el diseñador como el aprobador disponen de métricas individuales y globales en tiempo real.",
        ],
    ),
    (
        "6. Seguridad de Datos, Cifrado e Integridad",
        [
            "Cada imagen generada por Stable Diffusion se cifra antes de persistirse mediante cifrado autenticado AEAD AES-256-GCM (NIST SP 800-38D) utilizando la librería cryptography de Python. Para cada archivo se genera un nonce criptográfico aleatorio de 12 bytes y se vinculan el identificador del usuario y de la imagen como Datos Asociados Autenticados (AAD), almacenando además la huella SHA-256 de la imagen original.",
            "Al visualizar piezas en la galería o en la cola de revisión, el sistema descifra los bytes en memoria y valida simultáneamente la etiqueta de autenticación GCM (lanzando InvalidTag ante cualquier alteración) y el hash SHA-256. Por su parte, las contraseñas de usuario se protegen con PBKDF2-HMAC-SHA256 de 600.000 iteraciones y salt único de 16 bytes siguiendo las recomendaciones de OWASP, sin almacenar claves en texto plano.",
        ],
    ),
    (
        "7. Moderación de Contenido, Privacidad y Políticas Éticas",
        [
            "FLAImage implementa un sistema de filtrado preventivo en dos niveles antes de invocar la generación de imágenes: primero un filtro determinista local para bloqueo inmediato de términos asociados a explotación de menores, violencia extrema, autolesiones, fraude documental o discurso de odio; y segundo, el endpoint gratuito omni-moderation-latest de OpenAI para análisis semántico multilingüe tanto sobre el prompt original como sobre el prompt enriquecido por Claude.",
            "En materia de privacidad y cumplimiento normativo (RGPD y Reglamento Europeo de IA 2024/1689), la aplicación aplica el principio de minimización de datos, registra eventos críticos en audit_logs, exige la aceptación de la Política de Uso Ético corporativa durante el alta de usuarios e impone supervisión humana obligatoria (Human-in-the-Loop) mediante el rol Aprobador antes de cualquier difusión en galería.",
        ],
    ),
    (
        "8. Gobernanza, Limitaciones Técnicas y Evolución Futura",
        [
            "La gobernanza de FLAImage se articula mediante separación de funciones (Segregation of Duties): quien solicita o genera una pieza no puede autoaprobarla para la galería corporativa final, salvo que disponga de privilegios explícitos de revisión auditados en la base de datos. Asimismo, las claves de API se aislan en variables de entorno o en Streamlit Secrets, excluyéndose del control de versiones.",
            "Entre las limitaciones actuales destacan la dependencia de conectividad externa hacia los proveedores de inferencia (OpenRouter, Stability AI / Hugging Face y OpenAI), la ausencia de generación local por GPU dedicada en entornos sin tarjeta gráfica y el límite de almacenamiento de archivos cifrados dentro de bases de datos serverless cuando el volumen supere varios gigabytes. Como evolución futura se contempla migrar los blobs cifrados a almacenamiento de objetos S3/Cloudflare R2 manteniendo los metadatos en Turso/PostgreSQL.",
        ],
    ),
    (
        "9. Despliegue en Producción y Operación Multiusuario",
        [
            "Para publicar FLAImage con un enlace web accesible desde cualquier navegador, la aplicación está preparada para desplegarse en Streamlit Community Cloud conectada a un repositorio Git y respaldada por Turso (libSQL). Al utilizar Turso en lugar de un archivo SQLite local en disco efímero, tanto las cuentas de usuario como las imágenes cifradas y los registros de auditoría persisten ante reinicios o actualizaciones del contenedor.",
            "Desde el punto de vista didáctico, el código separa claramente el adaptador de base de datos (DatabaseClient) y las utilidades criptográficas, permitiendo al equipo de diseño probar el sistema íntegramente en local con SQLite y dar el salto a la nube modificando únicamente las variables TURSO_URL y TURSO_AUTH_TOKEN.",
        ],
    ),
]

ROLES_STYLES_TABLE_DATA = [
    ["Dimensión", "Elemento en FLAImage", "Comportamiento y Regla de Negocio"],
    ["Rol Usuario", "Diseñador gráfico", "Genera imágenes, consulta a Claude, aplica variaciones y ve la galería aprobada."],
    ["Rol Aprobador", "Director creativo / revisor", "Revisa cola 'pending', aprueba/rechaza con notas, ve auditoría y métricas globales."],
    ["Estilo 1", "Anime", "Ilustración anime moderna con sombreado cel y preset 'anime' en Stability AI."],
    ["Estilo 2", "Acuarela", "Pintura artesanal sobre papel texturizado con veladuras y pigmento orgánico."],
    ["Estilo 3", "Estilo Lápiz", "Boceto en grafito monocromo con achurados y preset 'line-art' en Stability AI."],
    ["Estilos 4 y 5", "Fotorrealismo / Arte 3D", "Opciones complementarias para campañas editoriales y renders corporativos."],
]

TECH_TABLE_DATA = [
    ["Capa", "Tecnología / Servicio", "Función en FLAImage", "Vigencia / Justificación"],
    ["Frontend Web", "Streamlit + CSS personalizado", "Login, chat tipo ChatGPT, galería y panel Aprobador", "Vigente; rápido desarrollo en Python"],
    ["Asistente LLM", "Claude 4.5 (vía OpenRouter)", "Corrección, traducción y ampliación de prompts", "API unificada con conteo exacto de tokens"],
    ["Generación IA", "Stable Diffusion 3.5 / FLUX", "Síntesis visual (Comfy/Stability, HF Inference, OpenRouter)", "Soporta migración post-10/12/2026 y FLUX"],
    ["Moderación", "OpenAI omni-moderation-latest", "Filtrado ético previo multilingüe gratuito ($0)", "Gratis vía API OpenAI + reglas locales"],
    ["Base de Datos", "SQLite (WAL) + Turso libSQL", "Usuarios, roles, imágenes, costes y auditoría", "SQL estándar SQLite sin bloqueos en nube"],
    ["Criptografía", "AES-256-GCM + PBKDF2-SHA256", "Cifrado autenticado de imágenes y contraseñas", "Estándar NIST / OWASP en librería cryptography"],
]

COST_TABLE_DATA = [
    ["Componente / Modelo", "Unidad de Facturación", "Coste Referencia (USD)", "Ejemplo de Uso Típico"],
    ["Claude Haiku 4.5 (OpenRouter)", "Por 1M tokens (In / Out)", "$0.10 / $0.50", "~450 tokens (~$0.0001 USD / consulta)"],
    ["Claude Sonnet 4.5 (OpenRouter)", "Por 1M tokens (In / Out)", "$3.00 / $15.00", "~500 tokens (~$0.0045 USD / consulta)"],
    ["Stable Image Core (Stability)", "Fijo por imagen (3 créditos)", "$0.030 / imagen", "Bocetos rápidos y variaciones de estilo"],
    ["SD 3.5 Medium (Stability)", "Fijo por imagen (3.5 créditos)", "$0.035 / imagen", "Balance calidad/coste para diseño gráfico"],
    ["SD 3.5 Large (Stability)", "Fijo por imagen (6.5 créditos)", "$0.065 / imagen", "Piezas finales de alta complejidad"],
    ["OpenAI omni-moderation-latest", "Por petición API", "$0.000 (Gratuito)", "100% gratuito en todas las validaciones"],
]

BIBLIOGRAPHY: list[str] = [
    "[1] Rombach, R., Blattmann, A., Lorenz, D., Esser, P., & Ommer, B. (2022). High-Resolution Image Synthesis with Latent Diffusion Models. IEEE/CVF Conference on Computer Vision and Pattern Recognition (CVPR), pp. 10684-10695.",
    "[2] Stability AI. (2025-2026). Stability AI Developer Platform — Stable Image & SD 3.5 API Reference (v2beta). https://platform.stability.ai/docs/api-reference",
    "[3] Anthropic. (2025-2026). Claude Model Family & Prompt Engineering Guide. https://docs.anthropic.com/",
    "[4] OpenRouter. (2026). Unified LLM & Image Generation API Documentation and Usage Accounting. https://openrouter.ai/docs",
    "[5] OpenAI. (2025-2026). Moderation Guide & omni-moderation-latest Endpoint Documentation. https://platform.openai.com/docs/guides/moderation",
    "[6] National Institute of Standards and Technology (NIST). (2023). Artificial Intelligence Risk Management Framework (AI RMF 1.0). NIST AI 100-1.",
    "[7] National Institute of Standards and Technology (NIST). (2007). Recommendation for Block Cipher Modes of Operation: Galois/Counter Mode (GCM) and GMAC. NIST SP 800-38D.",
    "[8] OWASP Foundation. (2025). Password Storage Cheat Sheet (PBKDF2-HMAC-SHA256 Guidelines). https://cheatsheetseries.owasp.org/",
    "[9] Unión Europea. (2024). Reglamento (UE) 2024/1689 (Ley de Inteligencia Artificial / AI Act) y Reglamento (UE) 2016/679 (RGPD).",
    "[10] Turso & Streamlit. (2026). libSQL Edge SQLite Documentation & Streamlit Community Cloud Architecture. https://docs.turso.tech/ | https://docs.streamlit.io/",
]


def _add_docx_table(doc: Document, rows: list[list[str]]) -> None:
    table = doc.add_table(rows=len(rows), cols=len(rows[0]))
    table.style = "Table Grid"
    for r_idx, row in enumerate(rows):
        for c_idx, val in enumerate(row):
            cell = table.cell(r_idx, c_idx)
            cell.text = ""
            p = cell.paragraphs[0]
            run = p.add_run(val)
            run.font.name = "Calibri"
            run.font.size = Pt(9.5)
            if r_idx == 0:
                run.bold = True
                run.font.color.rgb = RGBColor(15, 23, 42)


def generate_docx() -> None:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    style.paragraph_format.space_after = Pt(6)
    style.paragraph_format.line_spacing = 1.18

    # Portada
    if IMAGOTIPO_PATH.exists():
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.add_run().add_picture(str(IMAGOTIPO_PATH), width=Inches(3.6))

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run("DOCUMENTO TÉCNICO Y DE GOBERNANZA DE IA\nAplicación Web FLAImage")
    r_title.bold = True
    r_title.font.size = Pt(20)
    r_title.font.color.rgb = RGBColor(15, 23, 42)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_sub = p_sub.add_run(
        "Generación de Imágenes con Stable Diffusion, Ingeniería de Prompts con Claude,\n"
        "Cifrado Autenticado AES-256-GCM y Supervisión Human-in-the-Loop\n\n"
        "Proyecto de Máster en Inteligencia Artificial · Microempresa de Diseño Gráfico"
    )
    r_sub.font.size = Pt(11.5)
    r_sub.font.color.rgb = RGBColor(71, 85, 105)

    # Ficha resumen en portada
    meta_rows = [
        ["Atributo del Proyecto", "Especificación"],
        ["Nombre de la Aplicación", "FLAImage — Design Studio · AI Lab"],
        ["Modelos de IA Integrados", "Stable Diffusion 3.5 / Core (Stability AI / HF) + Claude 4.5 (OpenRouter)"],
        ["Moderación de Seguridad", "OpenAI omni-moderation-latest (gratuito) + Reglas Éticas Locales"],
        ["Seguridad Criptográfica", "AES-256-GCM (imágenes) + SHA-256 (integridad) + PBKDF2-SHA256 (usuarios)"],
        ["Base de Datos", "SQLite (modo WAL) en local + Turso (libSQL) para concurrencia en la nube"],
    ]
    _add_docx_table(doc, meta_rows)
    doc.add_page_break()

    # Secciones principales + diagrama + tablas
    for idx, (heading, paragraphs) in enumerate(SECTIONS):
        h = doc.add_heading(heading, level=1)
        for run in h.runs:
            run.font.color.rgb = RGBColor(15, 23, 42)
        for text in paragraphs:
            doc.add_paragraph(text)

        if idx == 1:
            _add_docx_table(doc, ROLES_STYLES_TABLE_DATA)
            doc.add_paragraph()

        if idx == 2 and ARCH_IMG_PATH.exists():
            doc.add_paragraph().add_run().add_picture(str(ARCH_IMG_PATH), width=Inches(6.3))
            cap = doc.add_paragraph("Figura 1. Arquitectura modular de FLAImage, flujo de moderación, cifrado y aprobación.")
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cap.runs[0].italic = True
            cap.runs[0].font.size = Pt(9.5)
            _add_docx_table(doc, TECH_TABLE_DATA)
            doc.add_paragraph()

        if idx == 4:
            _add_docx_table(doc, COST_TABLE_DATA)
            doc.add_paragraph()

    doc.add_heading("10. Bibliografía y Referencias Normativas", level=1)
    for ref in BIBLIOGRAPHY:
        p = doc.add_paragraph(ref)
        p.paragraph_format.left_indent = Inches(0.25)
        p.paragraph_format.space_after = Pt(4)
        p.runs[0].font.size = Pt(10)

    DOCX_OUT.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(DOCX_OUT))


def _rl_table(rows: list[list[str]], col_widths: list[float]) -> Table:
    styles = getSampleStyleSheet()
    cell_style = ParagraphStyle(
        "Cell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#1E293B"),
    )
    head_style = ParagraphStyle(
        "CellHead",
        parent=cell_style,
        fontName="Helvetica-Bold",
        textColor=colors.white,
    )
    formatted = []
    for r_i, row in enumerate(rows):
        formatted.append([Paragraph(c, head_style if r_i == 0 else cell_style) for c in row])

    tbl = Table(formatted, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return tbl


def _draw_page_footer(canvas, doc) -> None:
    canvas.saveState()
    canvas.setFont("Helvetica", 8.5)
    canvas.setFillColor(colors.HexColor("#64748B"))
    canvas.drawString(1.8 * cm, 1.2 * cm, "FLAImage · Documento Técnico y Gobernanza de IA (Máster en IA)")
    canvas.drawRightString(A4[0] - 1.8 * cm, 1.2 * cm, f"Página {doc.page}")
    canvas.restoreState()


def generate_pdf() -> int:
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CoverTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=21,
        leading=26,
        alignment=1,
        textColor=colors.HexColor("#0F172A"),
    )
    sub_style = ParagraphStyle(
        "CoverSub",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=11,
        leading=15,
        alignment=1,
        textColor=colors.HexColor("#475569"),
    )
    h1_style = ParagraphStyle(
        "SecHead",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=13.5,
        leading=17,
        spaceBefore=10,
        spaceAfter=5,
        textColor=colors.HexColor("#0F172A"),
    )
    body_style = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10.2,
        leading=14.6,
        spaceAfter=7,
        alignment=4,  # justified
        textColor=colors.HexColor("#1E293B"),
    )
    cap_style = ParagraphStyle(
        "Caption",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=8.8,
        alignment=1,
        textColor=colors.HexColor("#475569"),
        spaceAfter=8,
    )
    bib_style = ParagraphStyle(
        "Bib",
        parent=body_style,
        fontSize=9.2,
        leading=13,
        leftIndent=14,
        spaceAfter=4,
        alignment=0,
    )

    story = []
    story.append(Spacer(1, 1.0 * cm))
    if IMAGOTIPO_PATH.exists():
        im = RLImage(str(IMAGOTIPO_PATH), width=9.5 * cm, height=5.3 * cm)
        im.hAlign = "CENTER"
        story.append(im)
        story.append(Spacer(1, 0.8 * cm))

    story.append(Paragraph("DOCUMENTO TÉCNICO Y DE GOBERNANZA DE IA<br/>Aplicación Web FLAImage", title_style))
    story.append(Spacer(1, 0.4 * cm))
    story.append(
        Paragraph(
            "Generación de Imágenes con Stable Diffusion, Ingeniería de Prompts con Claude,<br/>"
            "Cifrado Autenticado AES-256-GCM y Supervisión Human-in-the-Loop<br/><br/>"
            "Proyecto de Máster en Inteligencia Artificial · Microempresa de Diseño Gráfico",
            sub_style,
        )
    )
    story.append(Spacer(1, 1.0 * cm))

    meta_rows = [
        ["Atributo del Proyecto", "Especificación Técnica"],
        ["Nombre de la Aplicación", "FLAImage — Design Studio · AI Lab"],
        ["Modelos de IA Integrados", "Stable Diffusion 3.5 / Core (Stability AI / HF) + Claude 4.5 (OpenRouter)"],
        ["Moderación de Seguridad", "OpenAI omni-moderation-latest (gratuito) + Filtro Ético Local"],
        ["Seguridad Criptográfica", "AES-256-GCM (imágenes) + SHA-256 (integridad) + PBKDF2-SHA256 (usuarios)"],
        ["Base de Datos", "SQLite (modo WAL) local + Turso (libSQL) para despliegue multiusuario"],
    ]
    story.append(_rl_table(meta_rows, [5.2 * cm, 11.8 * cm]))
    story.append(PageBreak())

    for idx, (heading, paragraphs) in enumerate(SECTIONS):
        story.append(Paragraph(heading, h1_style))
        for text in paragraphs:
            story.append(Paragraph(text, body_style))

        if idx == 1:
            story.append(Spacer(1, 0.2 * cm))
            story.append(_rl_table(ROLES_STYLES_TABLE_DATA, [3.2 * cm, 4.4 * cm, 9.4 * cm]))
            story.append(Spacer(1, 0.3 * cm))

        if idx == 2 and ARCH_IMG_PATH.exists():
            story.append(Spacer(1, 0.25 * cm))
            diag = RLImage(str(ARCH_IMG_PATH), width=17.0 * cm, height=7.5 * cm)
            diag.hAlign = "CENTER"
            story.append(diag)
            story.append(Paragraph("Figura 1. Arquitectura modular de FLAImage, flujo de moderación, cifrado y aprobación.", cap_style))
            story.append(_rl_table(TECH_TABLE_DATA, [2.8 * cm, 4.4 * cm, 5.4 * cm, 4.4 * cm]))
            story.append(Spacer(1, 0.3 * cm))

        if idx == 4:
            story.append(Spacer(1, 0.2 * cm))
            story.append(_rl_table(COST_TABLE_DATA, [4.6 * cm, 3.8 * cm, 3.5 * cm, 5.1 * cm]))
            story.append(Spacer(1, 0.3 * cm))

    story.append(Paragraph("10. Bibliografía y Referencias Normativas", h1_style))
    for ref in BIBLIOGRAPHY:
        story.append(Paragraph(ref, bib_style))

    PDF_OUT.parent.mkdir(parents=True, exist_ok=True)
    pdf_doc = SimpleDocTemplate(
        str(PDF_OUT),
        pagesize=A4,
        leftMargin=2.0 * cm,
        rightMargin=2.0 * cm,
        topMargin=2.0 * cm,
        bottomMargin=2.0 * cm,
        title="FLAImage - Documento Técnico",
        author="FLAImage Design Studio",
    )
    pdf_doc.build(story, onFirstPage=_draw_page_footer, onLaterPages=_draw_page_footer)

    reader = PdfReader(str(PDF_OUT))
    return len(reader.pages)


def main() -> None:
    create_architecture_diagram(ARCH_IMG_PATH)
    generate_docx()
    pages = generate_pdf()
    print(f"DOCX generado: {DOCX_OUT}")
    print(f"PDF generado:  {PDF_OUT} ({pages} páginas)")
    if not (5 <= pages <= 8):
        raise RuntimeError(f"El PDF tiene {pages} páginas, fuera del rango exigido (5 a 8).")


if __name__ == "__main__":
    main()

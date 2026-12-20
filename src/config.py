"""Configuración central, modelos, estilos predeterminados y política ética de FLAImage."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
ENCRYPTED_STORAGE_DIR = BASE_DIR / "encrypted_storage"
ASSETS_DIR = BASE_DIR / "assets"

load_dotenv(BASE_DIR / ".env")

APP_NAME = "FLAImage"
APP_TAGLINE = "Estudio Creativo con IA Generativa y Gobernanza Ética"

ROLES = ("Usuario", "Aprobador")


def get_secret(key: str, default: str = "") -> str:
    """Obtiene una clave desde variables de entorno o `st.secrets` de forma segura."""
    env_val = os.getenv(key)
    if env_val:
        return env_val.strip()

    try:
        import streamlit as st

        if key in st.secrets:
            val = str(st.secrets[key]).strip()
            if val:
                return val
    except Exception:
        pass
    return default


# Modelos Claude vía OpenRouter
CLAUDE_MODELS: dict[str, dict[str, Any]] = {
    "anthropic/claude-haiku-4.5": {
        "label": "Claude Haiku 4.5 (Rápido y económico)",
        "input_per_1m": 0.10,
        "output_per_1m": 0.50,
    },
    "anthropic/claude-sonnet-4.5": {
        "label": "Claude Sonnet 4.5 (Equilibrado para diseño)",
        "input_per_1m": 3.00,
        "output_per_1m": 15.00,
    },
    "anthropic/claude-sonnet-latest": {
        "label": "Claude Sonnet Latest (Auto-actualizado)",
        "input_per_1m": 3.00,
        "output_per_1m": 15.00,
    },
}

# Proveedores y modelos Stable Diffusion (vía Comfy Compatibility API tras el cierre de imagen en api.stability.ai el 10/12/2026)
SD_STABILITY_MODELS: dict[str, dict[str, Any]] = {
    "sd3.5-medium": {
        "label": "Stable Diffusion 3.5 Medium (Comfy / Stability v2beta)",
        "endpoint": "https://stability.comfy.org/v2beta/stable-image/generate/sd3",
        "credits": 3.5,
        "cost_usd": 0.035,
    },
    "sd3.5-large-turbo": {
        "label": "Stable Diffusion 3.5 Large Turbo (Comfy / Stability v2beta)",
        "endpoint": "https://stability.comfy.org/v2beta/stable-image/generate/sd3",
        "credits": 4.0,
        "cost_usd": 0.040,
    },
    "sd3.5-large": {
        "label": "Stable Diffusion 3.5 Large (Comfy / Stability v2beta)",
        "endpoint": "https://stability.comfy.org/v2beta/stable-image/generate/sd3",
        "credits": 6.5,
        "cost_usd": 0.065,
    },
    "core": {
        "label": "Stable Image Core (Comfy / Stability v2beta)",
        "endpoint": "https://stability.comfy.org/v2beta/stable-image/generate/core",
        "credits": 3.0,
        "cost_usd": 0.030,
    },
}

# Stable Diffusion en Hugging Face.
# - backend "space": Spaces públicos con GPU gratuita (ZeroGPU) vía `gradio_client`. Sin coste;
#   la cuenta gratuita tiene una cuota diaria de GPU. Son Spaces de la comunidad: pueden cambiar o caer.
# - backend "inference": Inference Providers (fal-ai). De pago: requiere créditos prepagados o cuenta PRO.
# Verificado en dic. 2026 (los Spaces oficiales de stabilityai están en BUILD_ERROR).
SD_HF_MODELS: dict[str, dict[str, Any]] = {
    "sd3.5-large-turbo-space": {
        "label": "Stable Diffusion 3.5 Large Turbo (gratis-limitado · ZeroGPU)",
        "backend": "space",
        "space": "multimodalart/stable-diffusion-3.5-large-turboX",
        "cost_usd": 0.0,
    },
    "sdxl-space": {
        "label": "Stable Diffusion XL 1.0 (gratis-limitado · ZeroGPU)",
        "backend": "space",
        "space": "hysts/SDXL",
        "max_side": 1024,
        "cost_usd": 0.0,
    },
    "stabilityai/stable-diffusion-3.5-large": {
        "label": "Stable Diffusion 3.5 Large (fal-ai · requiere créditos HF)",
        "backend": "inference",
        "cost_usd": 0.065,
    },
}

OPENROUTER_IMAGE_MODELS: dict[str, dict[str, Any]] = {
    "black-forest-labs/flux.2-pro": {
        "label": "FLUX.2 Pro (Black Forest Labs · OpenRouter)",
        "cost_usd": 0.030,
    },
    "black-forest-labs/flux.2-klein-4b": {
        "label": "FLUX.2 Klein 4B (Black Forest Labs · OpenRouter · económico)",
        "cost_usd": 0.014,
    },
    "black-forest-labs/flux-3-1-image": {
        "label": "FLUX 3.1 Image (Black Forest Labs · OpenRouter)",
        "cost_usd": 0.035,
    },
    "black-forest-labs/flux-3-image": {
        "label": "FLUX 3 Image (Black Forest Labs · OpenRouter)",
        "cost_usd": 0.030,
    },
}

# gpt-image-1 fue retirado de la API de OpenAI (oct. 2026). Modelos verificados con /v1/models (dic. 2026).
OPENAI_IMAGE_MODELS: dict[str, dict[str, Any]] = {
    "gpt-image-2": {
        "label": "GPT Image 2 (OpenAI · calidad baja, económico)",
        "cost_usd": 0.02,
    },
    "gpt-image-2.5-flare": {
        "label": "GPT Image 2.5 Flare (OpenAI)",
        "cost_usd": 0.04,
    },
    "gpt-image-2.6-flare": {
        "label": "GPT Image 2.6 Flare (OpenAI · más reciente)",
        "cost_usd": 0.04,
    },
}

# Google Gemini (Google AI Studio, GOOGLE_API_KEY). Modelos verificados con /v1beta/models (dic. 2026).
GOOGLE_IMAGE_MODELS: dict[str, dict[str, Any]] = {
    "gemini-3.1-flash-lite-image": {
        "label": "Gemini 3.1 Flash Lite Image (Google · el más económico)",
        "cost_usd": 0.02,
    },
    "gemini-3.1-flash-image": {
        "label": "Gemini 3.1 Flash Image (Google · equilibrado)",
        "cost_usd": 0.04,
    },
    "gemini-2.5-flash-image": {
        "label": "Gemini 2.5 Flash Image (Google)",
        "cost_usd": 0.039,
    },
}

# Proveedores de imagen: nombre visible -> secreto necesario para usarlo.
# El primero es el proveedor por defecto y se muestra siempre (aunque falte su clave, con aviso).
IMAGE_PROVIDERS: dict[str, str | None] = {
    "Stable Diffusion (Hugging Face)": "HF_TOKEN",
    "OpenAI (GPT Image)": "OPENAI_API_KEY",
    "Google Gemini (Imagen)": "GOOGLE_API_KEY",
    "OpenRouter (FLUX Difusión)": "OPENROUTER_API_KEY",
    "Stable Diffusion (Comfy/Stability)": "COMFY_API_KEY",
    "Modo Demo Local": None,
}

ASPECT_RATIOS = ("1:1", "16:9", "9:16", "4:3", "3:4")

# Límites diarios (UTC) para proveedores de pago, para proteger el saldo de las API en la versión pública.
# Se pueden cambiar en .env / Secrets sin tocar el código.
PAID_DAILY_LIMIT_PER_USER = int(get_secret("PAID_DAILY_LIMIT_PER_USER", "5") or 5)
PAID_DAILY_LIMIT_GLOBAL = int(get_secret("PAID_DAILY_LIMIT_GLOBAL", "30") or 30)


def is_paid_choice(provider: str, model_name: str) -> bool:
    """True si la combinación proveedor/modelo consume saldo de pago."""
    if provider == "Modo Demo Local":
        return False
    if provider == "Stable Diffusion (Hugging Face)":
        return SD_HF_MODELS.get(model_name, {}).get("backend") != "space"
    return True

# Estilos predeterminados (>= 3 obligatorios; incluimos 5 para el estudio)
STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "Ninguno (Prompt libre)": {
        "description": "Respeta el prompt tal como fue redactado sin modificar el estilo.",
        "prompt_suffix": "",
        "negative_prompt": "blurry, low quality, deformed anatomy, watermark, signature, text artifacts",
        "stability_preset": None,
        "badge_color": "#64748B",
    },
    "Anime": {
        "description": "Ilustración estilo anime japonés moderno, líneas limpias y sombreado cel.",
        "prompt_suffix": "modern anime illustration style, crisp cel shading, expressive lighting, studio anime key visual, clean linework, vibrant palette",
        "negative_prompt": "photorealistic, 3d render, blurry, lowres, extra limbs, watermark, signature",
        "stability_preset": "anime",
        "badge_color": "#EC4899",
    },
    "Acuarela": {
        "description": "Pintura en acuarela artesanal sobre papel texturizado con veladuras suaves.",
        "prompt_suffix": "hand-painted watercolor illustration on cold-pressed cotton paper, delicate translucent washes, organic pigment bleed, soft artistic edges",
        "negative_prompt": "3d render, harsh neon, plastic skin, digital vector, watermark, text",
        "stability_preset": None,
        "badge_color": "#06B6D4",
    },
    "Estilo Lápiz": {
        "description": "Boceto artístico en grafito y carboncillo con achurados detallados sobre papel.",
        "prompt_suffix": "detailed graphite pencil sketch on fine-grain sketch paper, expressive cross-hatching, monochrome shading, hand-drawn studio illustration",
        "negative_prompt": "full color photo, neon, 3d cgi, plastic, blurry, watermark",
        "stability_preset": "line-art",
        "badge_color": "#94A3B8",
    },
    "Fotorrealismo Editorial": {
        "description": "Fotografía comercial de estudio para campañas y dirección de arte.",
        "prompt_suffix": "editorial commercial photography, 85mm prime lens, softbox studio lighting, natural textures, shallow depth of field, color graded",
        "negative_prompt": "cartoon, anime, drawing, over-saturated, artificial plastic, watermark",
        "stability_preset": "photographic",
        "badge_color": "#10B981",
    },
    "Arte Digital 3D": {
        "description": "Render estilizado de producto e identidad visual para marcas.",
        "prompt_suffix": "clean 3D studio render, soft global illumination, matte and glass materials, modern graphic design aesthetic, crisp composition",
        "negative_prompt": "grainy, flat sketch, noisy, distorted geometry, watermark",
        "stability_preset": "3d-model",
        "badge_color": "#8B5CF6",
    },
}

ETHICAL_POLICY_SECTIONS: list[tuple[str, str]] = [
    (
        "1. Propósito Corporativo y Uso Legítimo",
        "FLAImage es una herramienta de apoyo creativo para la microempresa de diseño gráfico. "
        "Las imágenes generadas deben destinarse a bocetos, moodboards, campañas comerciales legítimas y material editorial autorizado.",
    ),
    (
        "2. Prohibición de Contenido Dañino o Ilícito",
        "Queda estrictamente prohibido generar material sexual explícito, violencia extrema, autolesiones, "
        "discurso de odio, acoso, explotación infantil o cualquier contenido que vulnere la legislación vigente.",
    ),
    (
        "3. Suplantación de Identidad y Deepfakes",
        "No está permitido generar retratos realistas de personas reales identificables sin su consentimiento "
        "expreso y documentado, ni fabricar desinformación visual o documentos falsificados.",
    ),
    (
        "4. Propiedad Intelectual y Marca",
        "Los diseñadores evitarán solicitar la copia directa de logotipos registrados, obras protegidas "
        "de terceros o estilos firmados con intención de plagio comercial.",
    ),
    (
        "5. Supervisión Humana (Human-in-the-Loop)",
        "Toda imagen generada pasa por moderación automatizada previa y requiere validación explícita de un "
        "usuario con rol Aprobador antes de integrarse en la galería corporativa aprobada.",
    ),
    (
        "6. Seguridad, Privacidad y Cifrado",
        "Las imágenes generadas se cifran en reposo mediante AES-256-GCM con verificación de integridad (etiqueta GCM + SHA-256). "
        "Las contraseñas se protegen con PBKDF2-HMAC-SHA256 y las acciones críticas quedan registradas en auditoría.",
    ),
]

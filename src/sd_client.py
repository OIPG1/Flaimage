"""Cliente unificado de generación de imágenes por difusión / IA generativa.

Soporta:
1. Stability AI API v2beta (SD 3.5 Large / Large Turbo / Medium / Stable Image Core)
2. Hugging Face Inference Providers (`huggingface_hub.InferenceClient`)
3. OpenRouter Image API (FLUX.2 Pro / FLUX 3.1 — arquitectura de ex-autores de Stable Diffusion)
4. OpenAI Images API (`gpt-image-2` / 2.5 / 2.6)
6. Google Gemini (Nano Banana) vía Google AI Studio
5. Modo Demostración Local (`demo`) para pruebas sin consumo de créditos
"""

from __future__ import annotations

import base64
import io
import secrets
import textwrap
from dataclasses import dataclass

import requests
from PIL import Image, ImageDraw, ImageFont

from src.config import (
    GOOGLE_IMAGE_MODELS,
    OPENAI_IMAGE_MODELS,
    OPENROUTER_IMAGE_MODELS,
    SD_HF_MODELS,
    SD_STABILITY_MODELS,
    STYLE_PRESETS,
    get_secret,
)

OPENROUTER_IMAGES_URL = "https://openrouter.ai/api/v1/images"


@dataclass
class GenerationResult:
    image_bytes: bytes
    mime_type: str
    provider: str
    model_name: str
    final_prompt: str
    credits_used: float
    cost_usd: float
    image_tokens: int = 0
    is_demo: bool = False


def build_styled_prompt(base_prompt: str, style_name: str) -> tuple[str, str, str | None]:
    """Combina el prompt base con las directrices del estilo seleccionado."""
    preset = STYLE_PRESETS.get(style_name, STYLE_PRESETS["Ninguno (Prompt libre)"])
    suffix = preset["prompt_suffix"]
    if suffix and suffix.lower() not in base_prompt.lower():
        final_prompt = f"{base_prompt.strip()}, {suffix}"
    else:
        final_prompt = base_prompt.strip()
    return final_prompt, preset["negative_prompt"], preset["stability_preset"]


def _generate_via_stability(
    prompt: str,
    negative_prompt: str,
    model_name: str,
    aspect_ratio: str,
    style_preset_api: str | None,
) -> GenerationResult:
    comfy_key = get_secret("COMFY_API_KEY")
    if not comfy_key:
        raise RuntimeError(
            "Stability AI retiró su API directa de imágenes (api.stability.ai/v2beta/stable-image) el 10/12/2026 "
            "y transfirió estos endpoints a Comfy (https://stability.comfy.org). "
            "Configura COMFY_API_KEY en .env, o usa 'OpenRouter (FLUX Difusión)' / 'OpenAI (GPT Image)' en la barra lateral."
        )

    model_cfg = SD_STABILITY_MODELS[model_name]
    headers = {
        "authorization": f"Bearer {comfy_key}",
        "accept": "image/*",
    }
    data: dict[str, str] = {
        "prompt": prompt,
        "negative_prompt": negative_prompt,
        "aspect_ratio": aspect_ratio,
        "output_format": "png",
    }
    if model_name != "core":
        data["model"] = model_name
    if style_preset_api:
        data["style_preset"] = style_preset_api

    response = requests.post(
        model_cfg["endpoint"],
        headers=headers,
        files={"none": ""},
        data=data,
        timeout=90,
    )
    if response.status_code != 200:
        raise RuntimeError(f"Error Comfy/Stability ({response.status_code}): {response.text[:350]}")

    return GenerationResult(
        image_bytes=response.content,
        mime_type="image/png",
        provider="Stable Diffusion (Comfy/Stability)",
        model_name=model_name,
        final_prompt=prompt,
        credits_used=float(model_cfg["credits"]),
        cost_usd=float(model_cfg["cost_usd"]),
        is_demo=False,
    )


_HF_SIZE_MAP = {
    "1:1": (1024, 1024),
    "16:9": (1344, 768),
    "9:16": (768, 1344),
    "4:3": (1152, 896),
    "3:4": (896, 1152),
}


def _generate_via_hf_space(
    prompt: str,
    negative_prompt: str,
    model_name: str,
    aspect_ratio: str,
) -> bytes:
    """Llama a un Space público de Stable Diffusion con GPU gratuita (ZeroGPU)."""
    from gradio_client import Client

    token = get_secret("HF_TOKEN") or None
    width, height = _HF_SIZE_MAP.get(aspect_ratio, (1024, 1024))
    max_side = int(SD_HF_MODELS[model_name].get("max_side", 2048))
    if max(width, height) > max_side:  # escalar respetando la proporción y múltiplos de 64
        scale = max_side / max(width, height)
        width, height = (max(64, int(width * scale) // 64 * 64), max(64, int(height * scale) // 64 * 64))
    space = SD_HF_MODELS[model_name]["space"]
    client = Client(space, token=token, verbose=False)

    if model_name == "sd3.5-large-turbo-space":
        result = client.predict(
            prompt, negative_prompt, 0, True, width, height, 1.5, 8, api_name="/infer"
        )
        image = result[0]
    else:  # SDXL
        result = client.predict(
            prompt, negative_prompt, "", "", bool(negative_prompt), False, False,
            secrets.randbelow(2**31 - 1), width, height, 5.0, 5.0, 25, 25, False,
            api_name="/predict",
        )
        image = result

    path = image.get("path") if isinstance(image, dict) else image
    with Image.open(path) as pil:
        buf = io.BytesIO()
        pil.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


def _generate_via_hf_inference(
    prompt: str,
    negative_prompt: str,
    model_name: str,
    aspect_ratio: str,
) -> bytes:
    """Inference Providers (fal-ai). Requiere créditos prepagados de Hugging Face o cuenta PRO."""
    token = get_secret("HF_TOKEN")
    if not token:
        raise RuntimeError("Falta configurar HF_TOKEN en .env o .streamlit/secrets.toml.")

    from huggingface_hub import InferenceClient

    width, height = _HF_SIZE_MAP.get(aspect_ratio, (1024, 1024))
    client = InferenceClient(provider="fal-ai", api_key=token)
    pil_image = client.text_to_image(
        prompt=prompt,
        negative_prompt=negative_prompt,
        model=model_name,
        width=width,
        height=height,
    )
    buf = io.BytesIO()
    pil_image.save(buf, format="PNG")
    return buf.getvalue()


def _generate_via_huggingface(
    prompt: str,
    negative_prompt: str,
    model_name: str,
    aspect_ratio: str,
) -> GenerationResult:
    model_cfg = SD_HF_MODELS.get(model_name)
    if not model_cfg:
        raise RuntimeError(f"Modelo de Hugging Face desconocido: {model_name}")

    try:
        if model_cfg["backend"] == "space":
            img_bytes = _generate_via_hf_space(prompt, negative_prompt, model_name, aspect_ratio)
        else:
            img_bytes = _generate_via_hf_inference(prompt, negative_prompt, model_name, aspect_ratio)
    except Exception as exc:
        msg = str(exc)
        low = msg.lower()
        if "zerogpu" in low or "gpu quota" in low or ("exceeded" in low and "quota" in low):
            raise RuntimeError(
                "Se agotó la cuota gratuita diaria de GPU de Hugging Face. Espera unas horas, "
                "prueba el otro modelo SD o elige otro proveedor en la barra lateral."
            ) from exc
        if "402" in msg or "credits" in low:
            raise RuntimeError(
                "Este modelo de Hugging Face requiere créditos de pago. Usa los modelos marcados como "
                "'gratis-limitado' o elige otro proveedor en la barra lateral."
            ) from exc
        if "401" in msg or "403" in msg:
            raise RuntimeError(
                "Hugging Face rechazó el token. Revisa que HF_TOKEN sea correcto."
            ) from exc
        raise RuntimeError(f"Error en Stable Diffusion (Hugging Face): {msg[:300]}") from exc

    return GenerationResult(
        image_bytes=img_bytes,
        mime_type="image/png",
        provider="Stable Diffusion (Hugging Face)",
        model_name=model_name,
        final_prompt=prompt,
        credits_used=0.0,
        cost_usd=float(model_cfg["cost_usd"]),
        is_demo=False,
    )


def _generate_via_openrouter(
    prompt: str,
    negative_prompt: str,
    model_name: str,
    aspect_ratio: str,
) -> GenerationResult:
    api_key = get_secret("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError("Falta configurar OPENROUTER_API_KEY en .env o .streamlit/secrets.toml.")

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://flaimage.studio",
        "X-Title": "FLAImage Design Studio",
    }
    full_prompt = prompt if not negative_prompt else f"{prompt}. Avoid: {negative_prompt}"
    payload = {
        "model": model_name,
        "prompt": full_prompt,
        "response_format": "b64_json",
        "aspect_ratio": aspect_ratio,
    }

    response = requests.post(OPENROUTER_IMAGES_URL, headers=headers, json=payload, timeout=90)
    if response.status_code != 200:
        raise RuntimeError(f"Error OpenRouter Image API ({response.status_code}): {response.text[:350]}")

    body = response.json()
    items = body.get("data") or []
    if not items:
        raise RuntimeError(f"OpenRouter no devolvió imagen: {body}")

    item = items[0]
    if item.get("b64_json"):
        img_bytes = base64.b64decode(item["b64_json"])
    elif item.get("url"):
        img_resp = requests.get(item["url"], timeout=60)
        img_resp.raise_for_status()
        img_bytes = img_resp.content
    else:
        raise RuntimeError(f"Formato de imagen no reconocido desde OpenRouter: {list(item.keys())}")

    usage = body.get("usage", {})
    default_cost = float(OPENROUTER_IMAGE_MODELS.get(model_name, {}).get("cost_usd", 0.03))
    cost_usd = float(usage["cost"]) if usage.get("cost") is not None else default_cost
    img_tokens = int(usage.get("total_tokens", 0) or 0)

    return GenerationResult(
        image_bytes=img_bytes,
        mime_type="image/png",
        provider="OpenRouter (FLUX Difusión)",
        model_name=model_name,
        final_prompt=prompt,
        credits_used=0.0,
        cost_usd=cost_usd,
        image_tokens=img_tokens,
        is_demo=False,
    )


def _generate_via_openai(
    prompt: str,
    model_name: str,
    aspect_ratio: str,
) -> GenerationResult:
    api_key = get_secret("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("Falta configurar OPENAI_API_KEY en .env o .streamlit/secrets.toml.")

    from openai import OpenAI

    size_map = {
        "1:1": "1024x1024",
        "16:9": "1536x1024",
        "9:16": "1024x1536",
        "4:3": "1536x1024",
        "3:4": "1024x1536",
    }
    size = size_map.get(aspect_ratio, "1024x1024")
    client = OpenAI(api_key=api_key)
    resp = client.images.generate(
        model=model_name,
        prompt=prompt,
        n=1,
        size=size,
        quality="low" if model_name == "gpt-image-2" else "medium",
    )
    b64_data = resp.data[0].b64_json
    if not b64_data:
        raise RuntimeError("OpenAI no devolvió datos b64_json para la imagen.")

    usage = getattr(resp, "usage", None)
    total_tokens = int(getattr(usage, "total_tokens", 0) or 0)
    default_cost = float(OPENAI_IMAGE_MODELS.get(model_name, {}).get("cost_usd", 0.042))

    return GenerationResult(
        image_bytes=base64.b64decode(b64_data),
        mime_type="image/png",
        provider="OpenAI (GPT Image)",
        model_name=model_name,
        final_prompt=prompt,
        credits_used=0.0,
        cost_usd=default_cost,
        image_tokens=total_tokens,
        is_demo=False,
    )


def _generate_via_google(
    prompt: str,
    negative_prompt: str,
    model_name: str,
    aspect_ratio: str,
) -> GenerationResult:
    api_key = get_secret("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("Falta configurar GOOGLE_API_KEY en .env o .streamlit/secrets.toml.")

    full_prompt = prompt if not negative_prompt else f"{prompt}. Avoid: {negative_prompt}"
    payload = {
        "contents": [{"parts": [{"text": full_prompt}]}],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {"aspectRatio": aspect_ratio},
        },
    }
    response = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent",
        headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
        json=payload,
        timeout=120,
    )
    if response.status_code != 200:
        raise RuntimeError(f"Error Google Gemini ({response.status_code}): {response.text[:350]}")

    body = response.json()
    img_bytes: bytes | None = None
    mime_type = "image/png"
    for cand in body.get("candidates", []):
        for part in (cand.get("content") or {}).get("parts", []):
            inline = part.get("inlineData") or part.get("inline_data")
            if inline and inline.get("data"):
                img_bytes = base64.b64decode(inline["data"])
                mime_type = inline.get("mimeType") or inline.get("mime_type") or mime_type
                break
        if img_bytes:
            break
    if not img_bytes:
        reason = (body.get("candidates") or [{}])[0].get("finishReason") or body.get("promptFeedback")
        raise RuntimeError(f"Gemini no devolvió imagen (motivo: {reason}).")

    usage = body.get("usageMetadata", {})
    return GenerationResult(
        image_bytes=img_bytes,
        mime_type=mime_type,
        provider="Google Gemini (Imagen)",
        model_name=model_name,
        final_prompt=prompt,
        credits_used=0.0,
        cost_usd=float(GOOGLE_IMAGE_MODELS.get(model_name, {}).get("cost_usd", 0.03)),
        image_tokens=int(usage.get("totalTokenCount", 0) or 0),
        is_demo=False,
    )


def _generate_demo_image(prompt: str, style_name: str, aspect_ratio: str) -> GenerationResult:
    """Genera una lámina visual estilizada en local para evaluar todo el flujo sin API keys."""
    dims = {
        "1:1": (800, 800),
        "16:9": (960, 540),
        "9:16": (540, 960),
        "4:3": (880, 660),
        "3:4": (660, 880),
    }
    w, h = dims.get(aspect_ratio, (800, 800))
    palettes = {
        "Anime": ((28, 18, 58), (236, 72, 153), (56, 189, 248)),
        "Acuarela": ((15, 45, 65), (6, 182, 212), (167, 243, 208)),
        "Estilo Lápiz": ((30, 34, 42), (203, 213, 225), (148, 163, 184)),
        "Fotorrealismo Editorial": ((17, 24, 39), (16, 185, 129), (245, 158, 11)),
        "Arte Digital 3D": ((24, 24, 54), (139, 92, 246), (56, 189, 248)),
    }
    bg, c1, c2 = palettes.get(style_name, ((15, 23, 42), (56, 189, 248), (99, 102, 241)))

    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)

    for i in range(6):
        r = int(min(w, h) * (0.42 - i * 0.05))
        cx, cy = int(w * 0.68), int(h * 0.36)
        outline = c1 if i % 2 == 0 else c2
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=outline, width=3)

    draw.rounded_rectangle((36, 36, w - 36, h - 36), radius=24, outline=c2, width=2)

    font_title = ImageFont.load_default()
    draw.text((64, 68), "FLAImage · MODO DEMOSTRACIÓN LOCAL (SIN MOTOR IA ACTIVO)", fill=c2, font=font_title)
    draw.text((64, 96), f"Estilo aplicado: {style_name} | Relación: {aspect_ratio}", fill=(241, 245, 249), font=font_title)

    wrapped = textwrap.wrap(f"Prompt final: {prompt}", width=64)[:10]
    y = 148
    for line in wrapped:
        draw.text((64, y), line, fill=(226, 232, 240), font=font_title)
        y += 22

    draw.text(
        (64, h - 76),
        "Cifrada con AES-256-GCM · Cambia el proveedor en la barra lateral para generar con IA real",
        fill=(148, 163, 184),
        font=font_title,
    )

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return GenerationResult(
        image_bytes=buf.getvalue(),
        mime_type="image/png",
        provider="Modo Demo Local",
        model_name="sd3.5-demo-simulator",
        final_prompt=prompt,
        credits_used=0.0,
        cost_usd=0.0,
        is_demo=True,
    )


def generate_image(
    prompt: str,
    *,
    style_name: str = "Ninguno (Prompt libre)",
    provider: str = "Stable Diffusion (Hugging Face)",
    model_name: str = "sd3.5-large-turbo-space",
    aspect_ratio: str = "1:1",
) -> GenerationResult:
    """Genera una imagen con el proveedor seleccionado."""
    final_prompt, negative_prompt, stability_preset = build_styled_prompt(prompt, style_name)

    if provider in ("Stable Diffusion (Comfy/Stability)", "Stability AI"):
        return _generate_via_stability(
            final_prompt,
            negative_prompt,
            model_name,
            aspect_ratio,
            stability_preset,
        )
    if provider == "Stable Diffusion (Hugging Face)":
        return _generate_via_huggingface(
            final_prompt,
            negative_prompt,
            model_name,
            aspect_ratio,
        )
    if provider == "OpenRouter (FLUX Difusión)":
        return _generate_via_openrouter(
            final_prompt,
            negative_prompt,
            model_name,
            aspect_ratio,
        )
    if provider == "Google Gemini (Imagen)":
        return _generate_via_google(
            final_prompt,
            negative_prompt,
            model_name,
            aspect_ratio,
        )
    if provider == "OpenAI (GPT Image)":
        return _generate_via_openai(
            final_prompt,
            model_name,
            aspect_ratio,
        )
    return _generate_demo_image(final_prompt, style_name, aspect_ratio)

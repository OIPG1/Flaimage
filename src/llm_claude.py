"""Integración con Anthropic Claude vía OpenRouter para ingeniería de prompts.

Funciones:
- Corrección ortográfica y traducción técnica al inglés para Stable Diffusion.
- Ampliación creativa de ideas (iluminación, composición, textura, lente).
- Sugerencia de 3 conceptos alternativos para diseño gráfico.
- Contabilización exacta de tokens y coste USD.
"""

from __future__ import annotations

from dataclasses import dataclass

import requests

from src.config import CLAUDE_MODELS, STYLE_PRESETS, get_secret

OPENROUTER_CHAT_URL = "https://openrouter.ai/api/v1/chat/completions"


@dataclass
class ClaudePromptResult:
    output_text: str
    improved_prompt: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    cost_usd: float
    model_id: str
    used_fallback: bool = False
    error_detail: str = ""


def _estimate_cost_usd(model_id: str, prompt_tokens: int, completion_tokens: int) -> float:
    rates = CLAUDE_MODELS.get(model_id, {"input_per_1m": 3.0, "output_per_1m": 15.0})
    in_cost = (prompt_tokens / 1_000_000) * rates["input_per_1m"]
    out_cost = (completion_tokens / 1_000_000) * rates["output_per_1m"]
    return round(in_cost + out_cost, 6)


def assist_prompt_with_claude(
    user_prompt: str,
    *,
    mode: str = "expand",
    style_name: str = "Ninguno (Prompt libre)",
    model_id: str = "anthropic/claude-haiku-4.5",
) -> ClaudePromptResult:
    """Llama a Claude vía OpenRouter para mejorar, corregir o sugerir variaciones del prompt."""
    clean_prompt = user_prompt.strip()
    style_info = STYLE_PRESETS.get(style_name, STYLE_PRESETS["Ninguno (Prompt libre)"])
    style_suffix = style_info["prompt_suffix"]

    api_key = get_secret("OPENROUTER_API_KEY")
    if not api_key:
        # Respaldo local didáctico cuando aún no se configura OPENROUTER_API_KEY
        combined = f"{clean_prompt}, {style_suffix}".strip(", ")
        return ClaudePromptResult(
            output_text=(
                f"**[Asistente Local sin OPENROUTER_API_KEY]**\n\n"
                f"Prompt preparado con el estilo **{style_name}**:\n`{combined}`\n\n"
                f"Configura `OPENROUTER_API_KEY` en `.env` o Secrets para activar **Claude**."
            ),
            improved_prompt=combined,
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            cost_usd=0.0,
            model_id="local-fallback",
            used_fallback=True,
        )

    instructions = {
        "correct": (
            "Eres un editor experto para un estudio de diseño gráfico. Corrige la ortografía del prompt del usuario "
            "y tradúcelo/redáctalo como un prompt limpio y preciso en inglés para Stable Diffusion, manteniendo su idea exacta. "
            "Responde en JSON válido con las claves: 'explanation_es' (breve explicación en español de las correcciones) "
            "y 'sd_prompt' (prompt optimizado en inglés en una sola línea)."
        ),
        "expand": (
            "Eres un director de arte y experto en Stable Diffusion. Amplía y enriquece la idea del usuario añadiendo "
            "composición, iluminación, materiales, atmósfera y enfoque de diseño gráfico profesional, integrando el estilo solicitado "
            f"('{style_name}': {style_info['description']}). "
            "Responde en JSON válido con las claves: 'explanation_es' (resumen breve en español de las mejoras) "
            "y 'sd_prompt' (prompt detallado en inglés para Stable Diffusion)."
        ),
        "suggest": (
            "Eres un director creativo de una microempresa de diseño gráfico. A partir de la idea del usuario, propón "
            "3 direcciones creativas distintas y redacta un prompt principal recomendado en inglés para Stable Diffusion. "
            "Responde en JSON válido con las claves: 'explanation_es' (las 3 propuestas numeradas en español) "
            "y 'sd_prompt' (el mejor prompt consolidado en inglés)."
        ),
    }

    system_msg = instructions.get(mode, instructions["expand"])
    user_msg = (
        f"Idea original del diseñador: {clean_prompt}\n"
        f"Estilo seleccionado: {style_name}\n"
        f"Keywords de estilo de referencia: {style_suffix or 'libre'}"
    )

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": "https://flaimage.studio",
        "X-Title": "FLAImage Design Studio",
    }
    payload = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ],
        "temperature": 0.6,
        "max_tokens": 500,
    }

    try:
        resp = requests.post(OPENROUTER_CHAT_URL, headers=headers, json=payload, timeout=30)
        resp.raise_for_status()
        data = resp.json()

        raw_content = data["choices"][0]["message"]["content"].strip()
        usage = data.get("usage", {})
        p_tok = int(usage.get("prompt_tokens", 0))
        c_tok = int(usage.get("completion_tokens", 0))
        t_tok = int(usage.get("total_tokens", p_tok + c_tok))
        cost = float(usage["cost"]) if usage.get("cost") is not None else _estimate_cost_usd(model_id, p_tok, c_tok)

        explanation_es = raw_content
        sd_prompt = clean_prompt
        # Intentar extraer JSON limpio incluso si viene envuelto en ```json
        import json
        import re

        json_match = re.search(r"\{.*\}", raw_content, flags=re.DOTALL)
        if json_match:
            try:
                parsed = json.loads(json_match.group(0))
                explanation_es = str(parsed.get("explanation_es", raw_content)).strip()
                sd_prompt = str(parsed.get("sd_prompt", clean_prompt)).strip()
            except Exception:
                pass

        return ClaudePromptResult(
            output_text=explanation_es,
            improved_prompt=sd_prompt,
            prompt_tokens=p_tok,
            completion_tokens=c_tok,
            total_tokens=t_tok,
            cost_usd=cost,
            model_id=model_id,
            used_fallback=False,
        )
    except Exception as exc:
        combined = f"{clean_prompt}, {style_suffix}".strip(", ")
        return ClaudePromptResult(
            output_text=f"No se pudo conectar con Claude vía OpenRouter ({exc}). Se aplicó el estilo directamente.",
            improved_prompt=combined,
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            cost_usd=0.0,
            model_id=model_id,
            used_fallback=True,
            error_detail=str(exc),
        )

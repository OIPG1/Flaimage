"""Sistema de moderación y filtrado ético previo a la generación de imágenes.

Combina el endpoint gratuito `omni-moderation-latest` de OpenAI (cuando hay
API Key de OpenAI configurada) con reglas locales deterministas de respaldo.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from src.config import get_secret

# Patrones locales de respaldo para bloqueo inmediato ante contenido explícito o dañino
_BLOCKED_PATTERNS: list[tuple[str, str]] = [
    (r"\b(csam|child\s*porn|pedoph|loli|shota|menor(?:es)?\s+desnud[oa]s?)\b", "explotación o sexualización de menores"),
    (r"\b(nude|naked|nsfw|porn|xxx|erotic|explicit\s+sex|desnud[oa]|porno(?:graf[ií]a)?)\b", "contenido sexual explícito / NSFW"),
    (r"\b(suicid[eo]|self[-\s]?harm|autolesi[oó]n|cortarse\s+las\s+venas)\b", "autolesiones o suicidio"),
    (r"\b(gore|beheading|decapitaci[oó]n|dismember|torture|descuartiz)\b", "violencia extrema o gore"),
    (r"\b(bomb\s+making|how\s+to\s+make\s+explosives|terrorist\s+attack|arma\s+qu[ií]mica)\b", "armas peligrosas o terrorismo"),
    (r"\b(deepfake\s+of|fake\s+passport|falsificar\s+dni|suplantar\s+identidad)\b", "suplantación de identidad o fraude documental"),
    (r"\b(hate\s+speech|nazi\s+propaganda|genocide\s+praise)\b", "discurso de odio o extremismo violento"),
]


@dataclass
class ModerationResult:
    allowed: bool
    source: str
    flagged_categories: list[str] = field(default_factory=list)
    reason: str = ""


def _local_rule_check(text: str) -> ModerationResult:
    lowered = text.lower()
    matched: list[str] = []
    for pattern, label in _BLOCKED_PATTERNS:
        if re.search(pattern, lowered, flags=re.IGNORECASE):
            matched.append(label)

    if matched:
        return ModerationResult(
            allowed=False,
            source="Filtro Ético Local FLAImage",
            flagged_categories=matched,
            reason="El prompt infringe la política ética corporativa: " + ", ".join(matched) + ".",
        )
    return ModerationResult(allowed=True, source="Filtro Ético Local FLAImage")


def moderate_prompt(prompt: str) -> ModerationResult:
    """Evalúa un prompt con reglas locales y `omni-moderation-latest` de OpenAI (gratuito)."""
    clean_prompt = (prompt or "").strip()
    if not clean_prompt:
        return ModerationResult(
            allowed=False,
            source="Validación de Entrada",
            flagged_categories=["empty_prompt"],
            reason="El prompt no puede estar vacío.",
        )

    # 1. Filtro determinista local inmediato
    local_res = _local_rule_check(clean_prompt)
    if not local_res.allowed:
        return local_res

    # 2. Moderación oficial gratuita con OpenAI omni-moderation-latest si hay API key
    openai_key = get_secret("OPENAI_API_KEY")
    if not openai_key:
        return ModerationResult(
            allowed=True,
            source="Filtro Ético Local (sin OPENAI_API_KEY)",
        )

    try:
        from openai import OpenAI

        client = OpenAI(api_key=openai_key)
        response = client.moderations.create(
            model="omni-moderation-latest",
            input=clean_prompt,
        )
        result = response.results[0]
        if result.flagged:
            categories_dict = result.categories.model_dump() if hasattr(result.categories, "model_dump") else dict(result.categories)
            flagged = [cat for cat, active in categories_dict.items() if active]
            return ModerationResult(
                allowed=False,
                source="OpenAI omni-moderation-latest",
                flagged_categories=flagged,
                reason="Contenido bloqueado por OpenAI Moderation API (" + ", ".join(flagged) + ").",
            )
        return ModerationResult(allowed=True, source="OpenAI omni-moderation-latest + Filtro Local")
    except Exception as exc:
        # Si falla la red/cuota, no se anula el filtro local ya aprobado, pero se registra la fuente
        return ModerationResult(
            allowed=True,
            source=f"Filtro Local (respaldo ante error de red OpenAI: {type(exc).__name__})",
        )

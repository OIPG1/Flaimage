"""Estilos CSS modernos (inspiración ChatGPT / Gemini) y helpers visuales para FLAImage."""

from __future__ import annotations

import streamlit as st

CUSTOM_CSS = """
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    html, body, [class*="css"] {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
    }

    /* Fondo limpio y jerarquía visual */
    .stApp {
        background: radial-gradient(circle at top right, #111c33 0%, #0b1120 55%, #070b14 100%);
    }

    /* Ocultar decoración superflua */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}

    /* Tarjetas de diseño */
    .fla-card {
        background: rgba(17, 24, 39, 0.85);
        border: 1px solid rgba(56, 189, 248, 0.18);
        border-radius: 16px;
        padding: 1.1rem 1.25rem;
        margin-bottom: 0.9rem;
        backdrop-filter: blur(10px);
    }

    .fla-hero {
        background: linear-gradient(135deg, rgba(15, 23, 42, 0.95), rgba(30, 41, 59, 0.85));
        border: 1px solid rgba(99, 102, 241, 0.28);
        border-radius: 20px;
        padding: 1.5rem 1.75rem;
        margin-bottom: 1.25rem;
    }

    .fla-badge {
        display: inline-block;
        padding: 0.22rem 0.65rem;
        border-radius: 999px;
        font-size: 0.75rem;
        font-weight: 600;
        letter-spacing: 0.02em;
        margin-right: 0.4rem;
    }

    .fla-badge-approved {
        background: rgba(16, 185, 129, 0.16);
        color: #34D399;
        border: 1px solid rgba(16, 185, 129, 0.35);
    }

    .fla-badge-pending {
        background: rgba(245, 158, 11, 0.16);
        color: #FBBF24;
        border: 1px solid rgba(245, 158, 11, 0.35);
    }

    .fla-badge-rejected {
        background: rgba(239, 68, 68, 0.16);
        color: #F87171;
        border: 1px solid rgba(239, 68, 68, 0.35);
    }

    .fla-badge-crypto {
        background: rgba(56, 189, 248, 0.14);
        color: #38BDF8;
        border: 1px solid rgba(56, 189, 248, 0.35);
    }

    .fla-token-banner {
        background: linear-gradient(90deg, rgba(56, 189, 248, 0.12), rgba(99, 102, 241, 0.12));
        border-left: 3px solid #38BDF8;
        border-radius: 10px;
        padding: 0.65rem 0.95rem;
        font-size: 0.88rem;
        color: #E2E8F0;
        margin: 0.55rem 0;
    }

    .fla-metric-box {
        background: rgba(15, 23, 42, 0.85);
        border: 1px solid rgba(148, 163, 184, 0.18);
        border-radius: 14px;
        padding: 0.9rem 1rem;
        text-align: center;
    }

    .fla-metric-val {
        font-size: 1.45rem;
        font-weight: 700;
        color: #38BDF8;
    }

    .fla-metric-lbl {
        font-size: 0.78rem;
        color: #94A3B8;
        margin-top: 0.15rem;
    }
</style>
"""


def inject_styles() -> None:
    """Inyecta la hoja de estilos personalizada en Streamlit."""
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


def status_badge_html(status: str) -> str:
    """Devuelve una etiqueta HTML estilizada para el estado de aprobación."""
    mapping = {
        "approved": ("Aprobada", "fla-badge-approved"),
        "pending": ("Pendiente de revisión", "fla-badge-pending"),
        "rejected": ("Rechazada", "fla-badge-rejected"),
    }
    label, cls = mapping.get(status, (status, "fla-badge-pending"))
    return f'<span class="fla-badge {cls}">{label}</span>'

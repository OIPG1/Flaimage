"""Aplicación web principal de FLAImage (Streamlit).

Funcionalidades:
- Ventana de Login y Registro con roles (Usuario / Aprobador) y aceptación ética.
- Estudio de creación tipo ChatGPT/Gemini con asistente Claude (OpenRouter).
- Generación con Stable Diffusion (Stability AI / Hugging Face / Demo local).
- Variaciones rápidas (Anime, Acuarela, Estilo Lápiz, Fotorrealismo, 3D).
- Moderación previa (OpenAI omni-moderation-latest + reglas locales).
- Cifrado en reposo AES-256-GCM + verificación SHA-256.
- Aviso transparente de tokens y costes por imagen.
- Flujo de aprobación y galería corporativa de imágenes aprobadas.
"""

from __future__ import annotations

import uuid
from typing import Any

import streamlit as st

from src.auth import (
    authenticate_user,
    count_paid_generations_today,
    get_global_metrics,
    get_user_usage_summary,
    list_images,
    log_audit,
    record_usage,
    register_user,
    review_image,
    save_generated_image_record,
    seed_default_users,
)
from src.config import (
    APP_NAME,
    APP_TAGLINE,
    ASPECT_RATIOS,
    ASSETS_DIR,
    CLAUDE_MODELS,
    ETHICAL_POLICY_SECTIONS,
    PAID_DAILY_LIMIT_GLOBAL,
    PAID_DAILY_LIMIT_PER_USER,
    GOOGLE_IMAGE_MODELS,
    IMAGE_PROVIDERS,
    OPENAI_IMAGE_MODELS,
    OPENROUTER_IMAGE_MODELS,
    ROLES,
    SD_HF_MODELS,
    SD_STABILITY_MODELS,
    STYLE_PRESETS,
    get_secret,
    is_paid_choice,
)
from src.crypto_utils import encrypt_and_store_image, load_and_verify_image
from src.db import DatabaseClient
from src.llm_claude import assist_prompt_with_claude
from src.moderation import moderate_prompt
from src.sd_client import generate_image
from src.ui_styles import inject_styles, status_badge_html

st.set_page_config(
    page_title=f"{APP_NAME} · Estudio Creativo IA",
    page_icon="🎨",
    layout="wide",
    initial_sidebar_state="expanded",
)

inject_styles()


@st.cache_resource
def get_db() -> DatabaseClient:
    """Inicializa y cachea la conexión SQLite / Turso para sesiones concurrentes."""
    client = DatabaseClient()
    client.init_schema()
    seed_default_users(client)
    return client


db = get_db()


def _init_session_state() -> None:
    defaults: dict[str, Any] = {
        "user": None,
        "chat_history": [],
        "active_draft_prompt": "",
        "last_base_prompt": "",
        "claude_preview": None,
        "nav_page": "Estudio de Creación",
    }
    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val


_init_session_state()


def _render_brand_header(compact: bool = False) -> None:
    imagotipo_path = ASSETS_DIR / "imagotipo.jpg"
    if imagotipo_path.exists():
        st.image(str(imagotipo_path), width=230 if compact else 320)
    else:
        st.markdown(f"## {APP_NAME}")
        st.caption(APP_TAGLINE)


def _format_token_notice(
    llm_tokens: int,
    llm_cost: float,
    sd_credits: float,
    sd_cost: float,
    provider: str,
) -> str:
    total_cost = llm_cost + sd_cost
    if llm_tokens > 0:
        token_part = f"Has utilizado **{llm_tokens:,} Tokens** (Claude)"
    else:
        token_part = "Has utilizado **0 Tokens LLM**"

    if sd_credits > 0:
        img_part = f"**{sd_credits:g} créditos Stable Diffusion** ({provider})"
    else:
        img_part = f"generación en **{provider}**"

    return f"{token_part} + {img_part} · Coste total estimado: **${total_cost:.4f} USD**"


def _run_generation_pipeline(
    *,
    user: dict[str, Any],
    raw_prompt: str,
    style_name: str,
    provider: str,
    model_name: str,
    aspect_ratio: str,
    claude_model: str,
    auto_enhance_claude: bool,
    is_variation: bool = False,
) -> None:
    """Ejecuta el pipeline completo: Moderación -> Claude -> Stable Diffusion -> AES-256-GCM -> BD."""
    user_msg_label = (
        f"Variación **{style_name}** sobre: _{raw_prompt}_" if is_variation else raw_prompt
    )
    st.session_state.chat_history.append({"role": "user", "content": user_msg_label})

    # 1. Moderación previa
    mod = moderate_prompt(raw_prompt)
    if not mod.allowed:
        log_audit(
            db,
            user["id"],
            "MODERATION_BLOCKED",
            f"Prompt bloqueado ({mod.source}): {mod.reason}",
            "warning",
        )
        st.session_state.chat_history.append(
            {
                "role": "assistant",
                "blocked": True,
                "reason": mod.reason,
                "source": mod.source,
            }
        )
        return

    # 2. Asistente Claude vía OpenRouter (si está activado)
    llm_prompt_tokens = 0
    llm_completion_tokens = 0
    llm_total_tokens = 0
    llm_cost_usd = 0.0
    claude_notes = ""
    prompt_for_sd = raw_prompt

    if auto_enhance_claude:
        claude_res = assist_prompt_with_claude(
            raw_prompt,
            mode="expand",
            style_name=style_name,
            model_id=claude_model,
        )
        prompt_for_sd = claude_res.improved_prompt or raw_prompt
        claude_notes = claude_res.output_text
        llm_prompt_tokens = claude_res.prompt_tokens
        llm_completion_tokens = claude_res.completion_tokens
        llm_total_tokens = claude_res.total_tokens
        llm_cost_usd = claude_res.cost_usd

        # Segunda verificación de moderación sobre el prompt traducido/enriquecido
        mod2 = moderate_prompt(prompt_for_sd)
        if not mod2.allowed:
            log_audit(
                db,
                user["id"],
                "MODERATION_BLOCKED_POST_LLM",
                f"Prompt enriquecido bloqueado ({mod2.source}): {mod2.reason}",
                "warning",
            )
            st.session_state.chat_history.append(
                {
                    "role": "assistant",
                    "blocked": True,
                    "reason": mod2.reason,
                    "source": mod2.source,
                }
            )
            return

    # 3. Límite diario de proveedores de pago (protege el saldo de las API en la versión pública)
    if is_paid_choice(provider, model_name):
        used_user = count_paid_generations_today(db, int(user["id"]))
        used_global = count_paid_generations_today(db)
        if used_user >= PAID_DAILY_LIMIT_PER_USER or used_global >= PAID_DAILY_LIMIT_GLOBAL:
            alcance = "tu cuenta" if used_user >= PAID_DAILY_LIMIT_PER_USER else "toda la plataforma"
            log_audit(
                db,
                user["id"],
                "PAID_LIMIT_REACHED",
                f"Límite diario de pago alcanzado ({alcance}) con {provider}/{model_name}.",
                "warning",
            )
            st.session_state.chat_history.append(
                {
                    "role": "assistant",
                    "blocked": False,
                    "error": True,
                    "reason": (
                        f"Se alcanzó el límite diario de imágenes con proveedores de pago para {alcance} "
                        f"({PAID_DAILY_LIMIT_PER_USER} por usuario, {PAID_DAILY_LIMIT_GLOBAL} en total). "
                        "Usa **Stable Diffusion (Hugging Face)** con un modelo *gratis-limitado* o vuelve mañana."
                    ),
                    "source": provider,
                }
            )
            return

    # 4. Generación de imagen
    try:
        gen = generate_image(
            prompt_for_sd,
            style_name=style_name,
            provider=provider,
            model_name=model_name,
            aspect_ratio=aspect_ratio,
        )
    except Exception as exc:
        log_audit(
            db,
            user["id"],
            "GENERATION_ERROR",
            f"Error generando con {provider}/{model_name}: {exc}",
            "error",
        )
        st.session_state.chat_history.append(
            {
                "role": "assistant",
                "blocked": False,
                "error": True,
                "reason": f"No se pudo generar la imagen con **{provider}** (`{model_name}`): {exc}",
                "source": provider,
            }
        )
        return

    # 5. Cifrado autenticado AES-256-GCM + SHA-256
    image_id = uuid.uuid4().hex[:16]
    rel_path, sha256_hex, enc_b64 = encrypt_and_store_image(
        image_id=image_id,
        image_bytes=gen.image_bytes,
        associated_text=f"user:{user['id']}|img:{image_id}",
    )

    combined_tokens = llm_total_tokens + int(gen.image_tokens or 0)

    # 6. Persistencia en SQLite / Turso
    save_generated_image_record(
        db,
        image_id=image_id,
        user_id=int(user["id"]),
        original_prompt=raw_prompt,
        enhanced_prompt=gen.final_prompt,
        style_preset=style_name,
        provider=gen.provider,
        model_name=gen.model_name,
        aspect_ratio=aspect_ratio,
        encrypted_path=rel_path,
        encrypted_b64=enc_b64,
        image_sha256=sha256_hex,
        mime_type=gen.mime_type,
        llm_prompt_tokens=llm_prompt_tokens,
        llm_completion_tokens=llm_completion_tokens,
        llm_total_tokens=combined_tokens,
        llm_cost_usd=llm_cost_usd,
        image_credits=gen.credits_used,
        image_cost_usd=gen.cost_usd,
        moderation_status=mod.source,
    )

    notice = _format_token_notice(
        combined_tokens,
        llm_cost_usd,
        gen.credits_used,
        gen.cost_usd,
        gen.provider,
    )

    st.session_state.last_base_prompt = raw_prompt
    st.session_state.chat_history.append(
        {
            "role": "assistant",
            "blocked": False,
            "image_id": image_id,
            "image_bytes": gen.image_bytes,
            "original_prompt": raw_prompt,
            "final_prompt": gen.final_prompt,
            "claude_notes": claude_notes,
            "style_name": style_name,
            "provider": gen.provider,
            "model_name": gen.model_name,
            "aspect_ratio": aspect_ratio,
            "moderation_source": mod.source,
            "sha256_short": sha256_hex[:16],
            "token_notice": notice,
            "is_demo": gen.is_demo,
        }
    )


def render_auth_view() -> None:
    """Ventana inicial de Login y Registro con política ética."""
    _, center, _ = st.columns([1.1, 1.6, 1.1])
    with center:
        st.markdown('<div class="fla-hero" style="text-align:center;">', unsafe_allow_html=True)
        _render_brand_header(compact=False)
        st.markdown(
            "<p style='color:#94A3B8;margin-top:0.5rem;'>"
            "Plataforma de generación visual con <b>Stable Diffusion</b>, asistencia creativa de "
            "<b>Claude</b>, cifrado <b>AES-256-GCM</b> y flujo de aprobación por roles."
            "</p>",
            unsafe_allow_html=True,
        )
        st.markdown("</div>", unsafe_allow_html=True)

        tab_login, tab_register = st.tabs(["🔐 Iniciar sesión", "📝 Crear cuenta"])

        with tab_login:
            with st.form("login_form", clear_on_submit=False):
                username = st.text_input("Usuario o correo electrónico", placeholder="disenador")
                password = st.text_input("Contraseña", type="password", placeholder="••••••••••••")
                submitted = st.form_submit_button("Entrar a FLAImage", use_container_width=True, type="primary")

                if submitted:
                    user = authenticate_user(db, username, password)
                    if user:
                        st.session_state.user = user
                        st.session_state.chat_history = []
                        st.rerun()
                    else:
                        st.error("Credenciales incorrectas. Verifica tu usuario y contraseña.")

            with st.expander("🎓 Cuentas de prueba (Evaluación de Máster)"):
                st.markdown(
                    """
                    | Rol | Usuario | Contraseña | Capacidades |
                    |---|---|---|---|
                    | **Usuario** | `disenador` | `FlaimageUser2026!` | Generar imágenes, usar Claude, variaciones y ver galería aprobada |
                    | **Aprobador** | `aprobador` | `FlaimageAdmin2026!` | Revisar, aprobar/rechazar imágenes, ver auditoría y métricas |
                    """
                )

        with tab_register:
            with st.form("register_form"):
                new_full_name = st.text_input("Nombre completo", placeholder="Ana Gómez")
                new_username = st.text_input("Nombre de usuario", placeholder="ana.diseno")
                new_email = st.text_input("Correo corporativo", placeholder="ana@flaimage.studio")
                new_password = st.text_input("Contraseña (mín. 8 caracteres)", type="password")
                st.caption(
                    "🔒 Las cuentas nuevas se crean con rol **Usuario**. "
                    "El rol Aprobador lo asigna la dirección del estudio."
                )

                with st.expander("📜 Leer Política de Uso Ético de IA Generativa"):
                    for title, body in ETHICAL_POLICY_SECTIONS:
                        st.markdown(f"**{title}**\n\n{body}")

                accepted = st.checkbox("Acepto la Política de Uso Ético de IA Generativa y Protección de Datos")
                reg_submit = st.form_submit_button("Registrar cuenta", use_container_width=True)

                if reg_submit:
                    ok, msg = register_user(
                        db,
                        username=new_username,
                        full_name=new_full_name,
                        email=new_email,
                        password=new_password,
                        role="Usuario",  # el autorregistro nunca concede el rol Aprobador
                        accepted_ethics=accepted,
                    )
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)


def render_sidebar(user: dict[str, Any]) -> dict[str, Any]:
    """Barra lateral estilo ChatGPT/Gemini con navegación, motores y consumo."""
    with st.sidebar:
        _render_brand_header(compact=True)
        st.divider()

        role_icon = "🛡️" if user["role"] == "Aprobador" else "🎨"
        st.markdown(f"**{user['full_name']}**")
        st.caption(f"{role_icon} Rol: **{user['role']}** · `@{user['username']}`")

        pages = ["Estudio de Creación", "Galería Aprobada", "Mis Solicitudes"]
        if user["role"] == "Aprobador":
            pending_count = len(list_images(db, status="pending"))
            pages.append(f"Panel de Aprobación ({pending_count})")
        pages.append("Uso Ético y Seguridad")

        selected = st.radio("Navegación", pages, label_visibility="collapsed")
        page_key = "Panel de Aprobación" if selected.startswith("Panel de Aprobación") else selected
        st.session_state.nav_page = page_key

        st.divider()
        st.markdown("##### ⚙️ Motor de Generación")

        has_comfy = bool(get_secret("COMFY_API_KEY"))
        has_hf = bool(get_secret("HF_TOKEN"))
        has_openrouter = bool(get_secret("OPENROUTER_API_KEY"))
        has_openai = bool(get_secret("OPENAI_API_KEY"))
        has_google = bool(get_secret("GOOGLE_API_KEY"))

        # Solo se ofrecen proveedores con su clave configurada (el Modo Demo siempre está disponible).
        provider_options = [
            name
            for i, (name, secret) in enumerate(IMAGE_PROVIDERS.items())
            if i == 0 or secret is None or get_secret(secret)
        ]
        provider = st.selectbox("Proveedor de Imagen IA", provider_options, index=0)

        if provider == "Google Gemini (Imagen)":
            model_keys = list(GOOGLE_IMAGE_MODELS.keys())
            model_name = st.selectbox(
                "Modelo Gemini",
                model_keys,
                format_func=lambda k: GOOGLE_IMAGE_MODELS[k]["label"],
            )
            if not has_google:
                st.warning("Falta `GOOGLE_API_KEY` en `.env`.")
        elif provider == "Stable Diffusion (Comfy/Stability)":
            model_keys = list(SD_STABILITY_MODELS.keys())
            model_name = st.selectbox(
                "Modelo SD",
                model_keys,
                format_func=lambda k: SD_STABILITY_MODELS[k]["label"],
            )
            if not has_comfy:
                st.warning(
                    "Stability AI retiró `api.stability.ai/v2beta/stable-image` el 10/12/2026. "
                    "Añade `COMFY_API_KEY` (https://stability.comfy.org) o elige **OpenRouter (FLUX Difusión)** / **OpenAI (GPT Image)**."
                )
        elif provider == "Stable Diffusion (Hugging Face)":
            model_keys = list(SD_HF_MODELS.keys())
            model_name = st.selectbox(
                "Modelo SD (HF)",
                model_keys,
                format_func=lambda k: SD_HF_MODELS[k]["label"],
            )
            st.caption(
                "Los modelos *gratis-limitado* usan GPU gratuita de Hugging Face con una cuota diaria: si se agota, espera unas horas o cambia de proveedor."
            )
            if not has_hf:
                st.info("Sin `HF_TOKEN` funciona con la cuota anónima (más baja). Añade un token gratuito para ampliarla.")
        elif provider == "OpenRouter (FLUX Difusión)":
            model_keys = list(OPENROUTER_IMAGE_MODELS.keys())
            model_name = st.selectbox(
                "Modelo FLUX (OpenRouter)",
                model_keys,
                format_func=lambda k: OPENROUTER_IMAGE_MODELS[k]["label"],
            )
            if not has_openrouter:
                st.warning("Falta `OPENROUTER_API_KEY` en `.env`.")
        elif provider == "OpenAI (GPT Image)":
            model_keys = list(OPENAI_IMAGE_MODELS.keys())
            model_name = st.selectbox(
                "Modelo OpenAI",
                model_keys,
                format_func=lambda k: OPENAI_IMAGE_MODELS[k]["label"],
            )
            if not has_openai:
                st.warning("Falta `OPENAI_API_KEY` en `.env`.")
        else:
            model_name = "sd3.5-demo-simulator"
            st.warning("Modo Demo activo: genera tarjetas geométricas locales sin usar IA real.")

        aspect_ratio = st.selectbox("Relación de aspecto", ASPECT_RATIOS, index=0)

        st.markdown("##### 🧠 Asistente Claude (OpenRouter)")
        claude_keys = list(CLAUDE_MODELS.keys())
        claude_model = st.selectbox(
            "Modelo Claude",
            claude_keys,
            format_func=lambda k: CLAUDE_MODELS[k]["label"],
        )
        auto_claude = st.checkbox(
            "Optimizar prompts con Claude al generar",
            value=has_openrouter,
            help="Corrige ortografía, traduce al inglés técnico y enriquece dirección de arte.",
        )

        st.divider()
        summary = get_user_usage_summary(db, int(user["id"]))
        st.markdown("##### 📊 Tu Consumo Acumulado")
        c1, c2 = st.columns(2)
        c1.metric("Tokens LLM", f"{int(summary['total_tokens']):,}")
        c2.metric("Coste USD", f"${float(summary['total_cost_usd']):.4f}")
        st.caption(
            f"BD: `{db.backend_name}`\n\n"
            f"APIs: OR={'✅' if has_openrouter else '⚠️'} · "
            f"ComfySD={'✅' if has_comfy else '⚠️'} · "
            f"HF={'✅' if has_hf else '⚠️'} · "
            f"OpenAI={'✅' if has_openai else '⚠️'}"
        )

        if st.button("🚪 Cerrar sesión", use_container_width=True):
            st.session_state.user = None
            st.session_state.chat_history = []
            st.rerun()

    return {
        "provider": provider,
        "model_name": model_name,
        "aspect_ratio": aspect_ratio,
        "claude_model": claude_model,
        "auto_claude": auto_claude,
    }


def render_studio_view(user: dict[str, Any], cfg: dict[str, Any]) -> None:
    """Interfaz conversacional tipo ChatGPT/Gemini con Claude + generación de imagen IA."""
    st.markdown(
        '<div class="fla-hero">'
        '<h2 style="margin:0;">✨ Estudio de Creación FLAImage</h2>'
        '<p style="color:#94A3B8;margin:0.35rem 0 0 0;">'
        'Describe tu diseño en lenguaje natural. <b>Claude</b> te ayuda a perfeccionar el prompt y '
        '<b>Stable Diffusion / FLUX</b> genera la imagen cifrada para revisión.'
        "</p></div>",
        unsafe_allow_html=True,
    )
    if cfg["provider"] == "Modo Demo Local":
        st.warning(
            "⚠️ **Modo Demo Local activo:** las imágenes generadas serán tarjetas geométricas de prueba con el texto del prompt. "
            "Cambia el **Proveedor de Imagen IA** en la barra lateral izquierda (por ejemplo a **OpenRouter (FLUX Difusión)**, "
            "**OpenAI (GPT Image)** o **Stability AI**) para generar imágenes reales."
        )

    col_style, col_info = st.columns([1.4, 2.2])
    with col_style:
        selected_style = st.selectbox(
            "Estilo artístico predeterminado",
            list(STYLE_PRESETS.keys()),
            index=1,
            help="Incluye Anime, Acuarela, Estilo Lápiz y acabados profesionales.",
        )
    with col_info:
        st.caption(f"🎨 **Detalle del estilo:** {STYLE_PRESETS[selected_style]['description']}")

    # Panel de asistencia interactiva con Claude antes de generar
    with st.expander("🧠 Asistente de Prompts con Claude (Corrección, Sugerencias y Ampliación)", expanded=False):
        draft = st.text_area(
            "Borrador de idea en español o inglés",
            value=st.session_state.active_draft_prompt,
            placeholder="Ej.: logotipo ilustrado de una cafeteria ecologica con hojas de menta y taza humeante",
            height=85,
        )
        st.session_state.active_draft_prompt = draft

        b1, b2, b3, b4 = st.columns(4)
        clicked_mode = None
        if b1.button("📝 Corregir y traducir", use_container_width=True):
            clicked_mode = "correct"
        if b2.button("✨ Ampliar idea", use_container_width=True):
            clicked_mode = "expand"
        if b3.button("💡 3 Sugerencias", use_container_width=True):
            clicked_mode = "suggest"
        generate_from_draft = b4.button("🚀 Generar con este borrador", type="primary", use_container_width=True)

        if clicked_mode:
            if not draft.strip():
                st.warning("Escribe primero una idea en el borrador.")
            else:
                with st.spinner("Claude analizando y mejorando tu prompt..."):
                    res = assist_prompt_with_claude(
                        draft,
                        mode=clicked_mode,
                        style_name=selected_style,
                        model_id=cfg["claude_model"],
                    )
                    if res.total_tokens > 0:
                        record_usage(
                            db,
                            user_id=int(user["id"]),
                            action_type=f"claude_{clicked_mode}",
                            provider="OpenRouter",
                            model_name=res.model_id,
                            prompt_tokens=res.prompt_tokens,
                            completion_tokens=res.completion_tokens,
                            total_tokens=res.total_tokens,
                            cost_usd=res.cost_usd,
                        )
                    st.session_state.claude_preview = res

        if st.session_state.claude_preview is not None:
            prev = st.session_state.claude_preview
            st.markdown(prev.output_text)
            st.code(prev.improved_prompt, language="text")
            if prev.total_tokens > 0:
                st.info(
                    f"Claude consumió **{prev.total_tokens:,} Tokens** "
                    f"(Entrada: {prev.prompt_tokens:,} · Salida: {prev.completion_tokens:,} · ${prev.cost_usd:.5f} USD)."
                )
            if st.button("⬇️ Usar prompt mejorado y generar imagen", use_container_width=True):
                with st.spinner("Moderando, generando imagen con Stable Diffusion y cifrando..."):
                    _run_generation_pipeline(
                        user=user,
                        raw_prompt=prev.improved_prompt,
                        style_name=selected_style,
                        provider=cfg["provider"],
                        model_name=cfg["model_name"],
                        aspect_ratio=cfg["aspect_ratio"],
                        claude_model=cfg["claude_model"],
                        auto_enhance_claude=False,
                    )
                st.rerun()

        if generate_from_draft:
            if not draft.strip():
                st.warning("Escribe un prompt en el borrador para generar.")
            else:
                with st.spinner("Moderando, generando imagen con Stable Diffusion y cifrando..."):
                    _run_generation_pipeline(
                        user=user,
                        raw_prompt=draft.strip(),
                        style_name=selected_style,
                        provider=cfg["provider"],
                        model_name=cfg["model_name"],
                        aspect_ratio=cfg["aspect_ratio"],
                        claude_model=cfg["claude_model"],
                        auto_enhance_claude=cfg["auto_claude"],
                    )
                st.rerun()

    # Historial tipo ChatGPT / Gemini
    if not st.session_state.chat_history:
        st.markdown(
            '<div class="fla-card">'
            "<b>💡 Ideas rápidas para probar FLAImage:</b><br>"
            "• <i>Un zorro diseñador gráfico trabajando frente a un monitor holográfico en un estudio acogedor</i><br>"
            "• <i>Etiqueta botánica minimalista para aceite de oliva artesanal con ramas de olivo doradas</i><br>"
            "• <i>Paisaje urbano nocturno futurista bajo lluvia de neón reflejada en el asfalto</i>"
            "</div>",
            unsafe_allow_html=True,
        )

    for idx, msg in enumerate(st.session_state.chat_history):
        with st.chat_message(msg["role"], avatar="🧑‍🎨" if msg["role"] == "user" else "✨"):
            if msg["role"] == "user":
                st.markdown(msg["content"])
                continue

            if msg.get("blocked"):
                st.error(f"🚫 **Generación bloqueada por seguridad ética**\n\n{msg['reason']}\n\n_Motor: {msg['source']}_")
                continue

            if msg.get("error"):
                st.warning(f"⚠️ **Error del proveedor de imagen**\n\n{msg['reason']}\n\n_Motor: {msg['source']}_")
                continue

            c_img, c_meta = st.columns([1.25, 1.0])
            with c_img:
                st.image(msg["image_bytes"], use_container_width=True)
            with c_meta:
                st.markdown(
                    f'<span class="fla-badge fla-badge-crypto">🔐 AES-256-GCM · SHA256:{msg["sha256_short"]}</span>'
                    f'<span class="fla-badge fla-badge-pending">⏳ Enviada a Aprobador</span>',
                    unsafe_allow_html=True,
                )
                st.markdown(f'<div class="fla-token-banner">📊 {msg["token_notice"]}</div>', unsafe_allow_html=True)
                st.markdown(f"**Estilo:** `{msg['style_name']}` · **Modelo:** `{msg['model_name']}`")
                if msg.get("claude_notes"):
                    st.caption(f"🧠 **Notas de Claude:** {msg['claude_notes']}")
                with st.expander("Ver prompt técnico final enviado a Stable Diffusion"):
                    st.code(msg["final_prompt"], language="text")
                    st.caption(f"Moderación: {msg['moderation_source']}")

                st.download_button(
                    "⬇️ Descargar borrador",
                    data=msg["image_bytes"],
                    file_name=f"flaimage_{msg['image_id']}.png",
                    mime="image/png",
                    key=f"dl_chat_{idx}_{msg['image_id']}",
                    use_container_width=True,
                )

            # 3+ opciones predeterminadas para generar variaciones directas de esta imagen
            st.caption("🎭 **Generar variación instantánea de esta imagen en otro estilo:**")
            v1, v2, v3, v4 = st.columns(4)
            variation_map = [
                (v1, "Anime", "🌸 Anime"),
                (v2, "Acuarela", "🎨 Acuarela"),
                (v3, "Estilo Lápiz", "✏️ Estilo Lápiz"),
                (v4, "Arte Digital 3D", "🧊 Arte 3D"),
            ]
            for col_btn, target_style, btn_label in variation_map:
                if col_btn.button(btn_label, key=f"var_{idx}_{target_style}_{msg['image_id']}", use_container_width=True):
                    with st.spinner(f"Creando variación en estilo {target_style}..."):
                        _run_generation_pipeline(
                            user=user,
                            raw_prompt=msg["original_prompt"],
                            style_name=target_style,
                            provider=cfg["provider"],
                            model_name=cfg["model_name"],
                            aspect_ratio=cfg["aspect_ratio"],
                            claude_model=cfg["claude_model"],
                            auto_enhance_claude=cfg["auto_claude"],
                            is_variation=True,
                        )
                    st.rerun()

    # Input principal tipo chat
    user_prompt = st.chat_input("Describe la imagen que quieres diseñar en lenguaje natural...")
    if user_prompt:
        with st.spinner("Ejecutando moderación ética, Claude y Stable Diffusion..."):
            _run_generation_pipeline(
                user=user,
                raw_prompt=user_prompt,
                style_name=selected_style,
                provider=cfg["provider"],
                model_name=cfg["model_name"],
                aspect_ratio=cfg["aspect_ratio"],
                claude_model=cfg["claude_model"],
                auto_enhance_claude=cfg["auto_claude"],
            )
        st.rerun()


def render_gallery_view() -> None:
    """Galería corporativa con imágenes aprobadas descifradas en memoria."""
    st.markdown(
        '<div class="fla-hero">'
        '<h2 style="margin:0;">🖼️ Galería de Imágenes Aprobadas</h2>'
        '<p style="color:#94A3B8;margin:0.35rem 0 0 0;">'
        "Todas las piezas aquí mostradas fueron validadas por un <b>Aprobador</b> y descifradas en tiempo real "
        "verificando su etiqueta criptográfica <b>AES-256-GCM</b> y huella <b>SHA-256</b>."
        "</p></div>",
        unsafe_allow_html=True,
    )

    f1, f2 = st.columns([2, 1])
    search_q = f1.text_input("🔎 Buscar por prompt o diseñador", placeholder="Ej.: acuarela, logotipo, anime...")
    style_filter = f2.selectbox("Filtrar por estilo", ["Todos", *STYLE_PRESETS.keys()])

    approved = list_images(db, status="approved", style_preset=style_filter, search_query=search_q)
    if not approved:
        st.info("Todavía no hay imágenes aprobadas con esos filtros. Genera una en el Estudio y apruébala desde el rol Aprobador.")
        return

    cols = st.columns(3)
    for idx, row in enumerate(approved):
        with cols[idx % 3]:
            st.markdown('<div class="fla-card">', unsafe_allow_html=True)
            try:
                img_bytes = load_and_verify_image(
                    row["encrypted_path"],
                    row["encrypted_b64"],
                    row["image_sha256"],
                    associated_text=f"user:{row['user_id']}|img:{row['id']}",
                )
                st.image(img_bytes, use_container_width=True)
                st.markdown(
                    status_badge_html("approved")
                    + '<span class="fla-badge fla-badge-crypto">🔐 Integridad OK</span>',
                    unsafe_allow_html=True,
                )
                st.markdown(f"**Estilo:** `{row['style_preset']}`")
                st.caption(f"👤 Autor: @{row['author_username']} · 🛡️ Aprobó: @{row['reviewer_username'] or 'N/A'}")
                st.write(row["original_prompt"])
                st.caption(
                    f"📊 {int(row['llm_total_tokens']):,} tokens LLM · "
                    f"${float(row['total_cost_usd']):.4f} USD · {row['created_at']}"
                )
                st.download_button(
                    "⬇️ Descargar PNG",
                    data=img_bytes,
                    file_name=f"FLAImage_{row['id']}.png",
                    mime="image/png",
                    key=f"gal_dl_{row['id']}",
                    use_container_width=True,
                )
            except Exception as exc:
                st.error(f"Error de descifrado o integridad en imagen {row['id']}: {exc}")
            st.markdown("</div>", unsafe_allow_html=True)


def render_my_requests_view(user: dict[str, Any]) -> None:
    """Historial personal de imágenes generadas y estado de aprobación."""
    st.markdown(
        '<div class="fla-hero"><h2 style="margin:0;">📂 Mis Solicitudes e Historial</h2>'
        '<p style="color:#94A3B8;margin:0.35rem 0 0 0;">Seguimiento de tus diseños enviados a revisión.</p></div>',
        unsafe_allow_html=True,
    )
    items = list_images(db, user_id=int(user["id"]))
    if not items:
        st.info("Aún no has generado ninguna imagen.")
        return

    for row in items:
        with st.container(border=True):
            c1, c2 = st.columns([1, 2.2])
            with c1:
                try:
                    img_bytes = load_and_verify_image(
                        row["encrypted_path"],
                        row["encrypted_b64"],
                        row["image_sha256"],
                        associated_text=f"user:{row['user_id']}|img:{row['id']}",
                    )
                    st.image(img_bytes, use_container_width=True)
                except Exception as exc:
                    st.error(f"Error de integridad: {exc}")
            with c2:
                st.markdown(status_badge_html(row["status"]), unsafe_allow_html=True)
                st.markdown(f"**Prompt original:** {row['original_prompt']}")
                st.caption(f"Estilo: `{row['style_preset']}` · Proveedor: `{row['provider']}` (`{row['model_name']}`)")
                st.caption(
                    f"Consumo: {int(row['llm_total_tokens']):,} tokens LLM · "
                    f"{float(row['image_credits']):g} créditos SD · ${float(row['total_cost_usd']):.4f} USD"
                )
                if row["review_notes"]:
                    st.info(f"💬 Comentario del aprobador: {row['review_notes']}")


def render_approver_view(user: dict[str, Any]) -> None:
    """Panel exclusivo del rol Aprobador: revisión, métricas y auditoría."""
    if user["role"] != "Aprobador":
        st.error("Acceso denegado: esta sección requiere rol Aprobador.")
        return

    st.markdown(
        '<div class="fla-hero"><h2 style="margin:0;">🛡️ Panel de Aprobación y Gobernanza</h2>'
        '<p style="color:#94A3B8;margin:0.35rem 0 0 0;">Revisión humana (Human-in-the-Loop) antes de publicar en la galería.</p></div>',
        unsafe_allow_html=True,
    )

    metrics = get_global_metrics(db)
    m1, m2, m3, m4 = st.columns(4)
    for col, val, lbl in [
        (m1, int(metrics.get("pending_count") or 0), "Pendientes de revisión"),
        (m2, int(metrics.get("approved_count") or 0), "Imágenes aprobadas"),
        (m3, f"{int(metrics.get('total_tokens') or 0):,}", "Tokens Claude totales"),
        (m4, f"${float(metrics.get('total_cost_usd') or 0.0):.4f}", "Coste acumulado USD"),
    ]:
        col.markdown(
            f'<div class="fla-metric-box"><div class="fla-metric-val">{val}</div>'
            f'<div class="fla-metric-lbl">{lbl}</div></div>',
            unsafe_allow_html=True,
        )

    st.write("")
    t_queue, t_audit = st.tabs(["⏳ Cola de aprobación", "📜 Registro de auditoría y costes"])

    with t_queue:
        pending = list_images(db, status="pending")
        if not pending:
            st.success("🎉 No hay imágenes pendientes de aprobación en este momento.")
        else:
            for row in pending:
                with st.container(border=True):
                    c_img, c_info = st.columns([1.1, 1.9])
                    with c_img:
                        try:
                            img_bytes = load_and_verify_image(
                                row["encrypted_path"],
                                row["encrypted_b64"],
                                row["image_sha256"],
                                associated_text=f"user:{row['user_id']}|img:{row['id']}",
                            )
                            st.image(img_bytes, use_container_width=True)
                        except Exception as exc:
                            st.error(f"Error criptográfico: {exc}")
                    with c_info:
                        st.markdown(f"**ID:** `{row['id']}` · **Solicitante:** `{row['author_name']}` (`@{row['author_username']}`)")
                        st.markdown(f"**Prompt del usuario:** {row['original_prompt']}")
                        with st.expander("Prompt técnico y detalles"):
                            st.code(row["enhanced_prompt"], language="text")
                            st.caption(
                                f"Estilo: {row['style_preset']} | Moderación: {row['moderation_status']} | "
                                f"SHA-256: {row['image_sha256'][:20]}..."
                            )
                        notes = st.text_input(
                            "Observaciones de revisión (opcional)",
                            key=f"notes_{row['id']}",
                            placeholder="Ej.: Aprobada para campaña de primavera / Ajustar contraste...",
                        )
                        b_ok, b_no = st.columns(2)
                        if b_ok.button("✅ Aprobar y publicar", key=f"app_{row['id']}", type="primary", use_container_width=True):
                            review_image(db, image_id=row["id"], reviewer_id=int(user["id"]), decision="approved", notes=notes)
                            st.success(f"Imagen {row['id']} aprobada.")
                            st.rerun()
                        if b_no.button("❌ Rechazar", key=f"rej_{row['id']}", use_container_width=True):
                            review_image(db, image_id=row["id"], reviewer_id=int(user["id"]), decision="rejected", notes=notes)
                            st.warning(f"Imagen {row['id']} rechazada.")
                            st.rerun()

    with t_audit:
        st.subheader("Eventos recientes de seguridad y moderación")
        audits = db.fetch_all(
            """
            SELECT a.created_at, COALESCE(u.username, 'sistema') AS usuario, a.event_type, a.severity, a.details
            FROM audit_logs a
            LEFT JOIN users u ON a.user_id = u.id
            ORDER BY a.id DESC LIMIT 40
            """
        )
        st.dataframe(audits, use_container_width=True)

        st.subheader("Consumo por usuario")
        usage_by_user = db.fetch_all(
            """
            SELECT u.username, u.role,
                   COALESCE(SUM(l.total_tokens), 0) AS tokens_llm,
                   COALESCE(SUM(l.image_credits), 0) AS creditos_sd,
                   ROUND(COALESCE(SUM(l.cost_usd), 0), 5) AS coste_usd
            FROM users u
            LEFT JOIN usage_logs l ON u.id = l.user_id
            GROUP BY u.id, u.username, u.role
            ORDER BY coste_usd DESC
            """
        )
        st.dataframe(usage_by_user, use_container_width=True)


def render_ethics_view() -> None:
    """Política de uso ético, arquitectura de cifrado y transparencia técnica."""
    st.markdown(
        '<div class="fla-hero"><h2 style="margin:0;">⚖️ Uso Ético de IA y Seguridad de Datos</h2>'
        '<p style="color:#94A3B8;margin:0.35rem 0 0 0;">Marco de gobernanza, privacidad y controles criptográficos de FLAImage.</p></div>',
        unsafe_allow_html=True,
    )
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("### 📜 Política Ética Corporativa")
        for title, body in ETHICAL_POLICY_SECTIONS:
            with st.container(border=True):
                st.markdown(f"**{title}**")
                st.write(body)
    with c2:
        st.markdown("### 🔐 Arquitectura de Seguridad e Integridad")
        with st.container(border=True):
            st.markdown(
                """
                - **Cifrado autenticado en reposo (`AES-256-GCM`):** Cada imagen generada se cifra con clave de 256 bits y un `nonce` aleatorio de 12 bytes único por archivo, vinculando `user_id` e `image_id` como datos asociados (AAD).
                - **Verificación de integridad doble:** La etiqueta GCM detecta cualquier alteración en el archivo cifrado (`InvalidTag`) y la huella `SHA-256` valida los bytes descifrados.
                - **Protección de credenciales (`PBKDF2-HMAC-SHA256`):** 600.000 iteraciones con *salt* aleatorio de 16 bytes por usuario y comparación en tiempo constante.
                - **Moderación preventiva en dos capas:** Filtro local determinista + endpoint gratuito `omni-moderation-latest` de OpenAI antes de invocar al modelo generativo.
                - **Base de datos relacional:** SQLite con modo WAL en local y compatibilidad directa con Turso (`libSQL`) para concurrencia multiusuario en la nube.
                """
            )


def main() -> None:
    if st.session_state.user is None:
        render_auth_view()
        return

    user = st.session_state.user
    cfg = render_sidebar(user)
    page = st.session_state.nav_page

    if page == "Estudio de Creación":
        render_studio_view(user, cfg)
    elif page == "Galería Aprobada":
        render_gallery_view()
    elif page == "Mis Solicitudes":
        render_my_requests_view(user)
    elif page == "Panel de Aprobación":
        render_approver_view(user)
    elif page == "Uso Ético y Seguridad":
        render_ethics_view()


if __name__ == "__main__":
    main()

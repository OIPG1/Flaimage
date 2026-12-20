# FLAImage — Estudio de Diseño Gráfico con IA Generativa

**FLAImage** es una aplicación web desarrollada para una microempresa de diseño gráfico dentro de un proyecto de Máster en IA. Combina generación de imágenes con **Stable Diffusion**, ingeniería de prompts asistida por **Claude** (vía OpenRouter), moderación ética preventiva, cifrado autenticado en reposo (**AES-256-GCM**), base de datos relacional (**SQLite local / Turso libSQL en la nube**) y flujo de aprobación por roles (**Usuario** y **Aprobador**).

## Características principales

- **Autenticación y Roles:** Inicio de sesión y registro con contraseñas protegidas mediante `PBKDF2-HMAC-SHA256` (600.000 iteraciones). Roles diferenciados:
  - **Usuario:** Genera imágenes en interfaz tipo ChatGPT/Gemini, solicita mejoras a Claude, aplica variaciones de estilo (*Anime*, *Acuarela*, *Estilo Lápiz*, *Fotorrealismo Editorial*, *Arte Digital 3D*), consulta su consumo de tokens y visualiza la galería aprobada.
  - **Aprobador:** Revisa imágenes pendientes, aprueba o rechaza con observaciones y consulta métricas globales y registros de auditoría.
- **Asistente Claude (OpenRouter):** Corrección ortográfica, traducción técnica al inglés para Stable Diffusion, ampliación de ideas y generación de 3 propuestas creativas.
- **Transparencia de Tokens y Costes:** Aviso inmediato tras cada generación con tokens LLM consumidos, créditos/coste Stable Diffusion y registro histórico en `usage_logs`.
- **Seguridad y Ética:** Moderación en dos capas (reglas locales + OpenAI `omni-moderation-latest` gratuito) y cifrado `AES-256-GCM` + huella `SHA-256` para cada imagen.

## Instalación y ejecución local (Windows)

1. Abrir una terminal en la carpeta `Flaimage` y crear el archivo `.env` a partir de `.env.example`:
   ```powershell
   copy .env.example .env
   ```
2. Instalar dependencias:
   ```powershell
   pip install -r requirements.txt
   ```
3. Configurar tus claves en `.env`:
   - `OPENROUTER_API_KEY`: para **Claude** (corrección y mejora de prompts) y **FLUX Difusión** (generación de imágenes).
   - `OPENAI_API_KEY`: para moderación gratuita `omni-moderation-latest` (y respaldo `gpt-image-1`).
   - `COMFY_API_KEY` o `HF_TOKEN`: para generación con **Stable Diffusion 3.5 / Core** (nota: Stability AI retiró `api.stability.ai` para imágenes el 10/12/2026 y trasladó esa API compatible a `https://stability.comfy.org`).
   - *(Opcional)* Si no introduces claves de imagen aún, puedes usar el **Modo Demo Local** desde la barra lateral.
4. Ejecutar la aplicación web:
   ```powershell
   streamlit run app.py
   ```
5. Ejecutar pruebas automatizadas:
   ```powershell
   pytest -v
   ```

## Despliegue público (Link a la App) en Streamlit Community Cloud + Turso

1. Sube este proyecto a un repositorio privado o público de **GitHub** (el `.gitignore` protege `.env`, `*.db` y `encrypted_storage/`).
2. Crea una base de datos gratuita en **[Turso](https://turso.tech/)** (`turso db create flaimage`) para disponer de SQLite distribuido sin pérdida de datos entre reinicios.
3. En **[Streamlit Community Cloud](https://share.streamlit.io/)**, conecta tu repositorio apuntando a `app.py`.
4. En **Settings -> Secrets**, pega el contenido de `.streamlit/secrets.toml.example` con tus claves reales (`OPENROUTER_API_KEY`, `STABILITY_API_KEY`, `OPENAI_API_KEY`, `FLAIMAGE_MASTER_KEY`, `TURSO_URL`, `TURSO_AUTH_TOKEN`).
5. Streamlit generará automáticamente tu enlace público `https://...streamlit.app`.

## Cuentas de demostración precargadas

| Rol | Usuario | Contraseña |
|---|---|---|
| Usuario | `disenador` | `FlaimageUser2026!` |
| Aprobador | `aprobador` | `FlaimageAdmin2026!` |

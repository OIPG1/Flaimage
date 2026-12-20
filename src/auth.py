"""Gestión de usuarios, roles, autenticación segura y repositorio de imágenes/auditoría."""

from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Any

from src.config import ROLES
from src.db import DatabaseClient

PBKDF2_ITERATIONS = 600_000


def hash_password(password: str, salt: bytes | None = None) -> str:
    """Genera un hash PBKDF2-HMAC-SHA256 con salt aleatorio de 16 bytes."""
    active_salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), active_salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${active_salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verifica una contraseña en tiempo constante frente a su hash almacenado."""
    try:
        scheme, iter_str, salt_hex, hash_hex = stored_hash.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        computed = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(computed, expected)
    except Exception:
        return False


def log_audit(db: DatabaseClient, user_id: int | None, event_type: str, details: str, severity: str = "info") -> None:
    """Registra eventos de seguridad, moderación y gobernanza."""
    db.execute(
        "INSERT INTO audit_logs (user_id, event_type, severity, details) VALUES (?, ?, ?, ?)",
        (user_id, event_type, severity, details),
    )


def seed_default_users(db: DatabaseClient) -> None:
    """Crea las cuentas de demostración iniciales si la tabla `users` está vacía."""
    existing = db.fetch_one("SELECT COUNT(*) AS total FROM users")
    if existing and int(existing["total"]) > 0:
        return

    demo_accounts = [
        ("disenador", "Lucía Martínez (Diseñadora)", "disenador@flaimage.studio", "FlaimageUser2026!", "Usuario"),
        ("aprobador", "Carlos Vega (Director Creativo)", "aprobador@flaimage.studio", "FlaimageAdmin2026!", "Aprobador"),
    ]
    for username, full_name, email, pwd, role in demo_accounts:
        db.execute(
            """
            INSERT INTO users (username, full_name, email, password_hash, role, accepted_ethics)
            VALUES (?, ?, ?, ?, ?, 1)
            """,
            (username, full_name, email, hash_password(pwd), role),
        )
    log_audit(db, None, "SEED_USERS", "Inicialización de cuentas demo Usuario y Aprobador.", "info")


def authenticate_user(db: DatabaseClient, username: str, password: str) -> dict[str, Any] | None:
    """Autentica a un usuario por nombre de usuario o email."""
    clean = username.strip().lower()
    user = db.fetch_one(
        "SELECT * FROM users WHERE LOWER(username) = ? OR LOWER(email) = ?",
        (clean, clean),
    )
    if not user or not verify_password(password, user["password_hash"]):
        log_audit(db, user["id"] if user else None, "LOGIN_FAILED", f"Intento fallido para '{username}'.", "warning")
        return None

    log_audit(db, user["id"], "LOGIN_SUCCESS", f"Inicio de sesión ({user['role']}).", "info")
    return user


def register_user(
    db: DatabaseClient,
    username: str,
    full_name: str,
    email: str,
    password: str,
    role: str = "Usuario",
    accepted_ethics: bool = False,
    allow_privileged_role: bool = False,
) -> tuple[bool, str]:
    """Registra un nuevo usuario validando rol, unicidad y aceptación ética."""
    username_clean = username.strip().lower()
    email_clean = email.strip().lower()
    full_name_clean = full_name.strip()

    if len(username_clean) < 3:
        return False, "El nombre de usuario debe tener al menos 3 caracteres."
    if len(password) < 8:
        return False, "La contraseña debe tener al menos 8 caracteres."
    if "@" not in email_clean:
        return False, "Introduce un correo electrónico válido."
    if role not in ROLES:
        return False, "Rol no permitido."
    if role != "Usuario" and not allow_privileged_role:
        return False, "El autorregistro solo permite el rol Usuario."
    if not accepted_ethics:
        return False, "Debes aceptar la Política de Uso Ético de IA Generativa para registrarte."

    dup = db.fetch_one(
        "SELECT id FROM users WHERE LOWER(username) = ? OR LOWER(email) = ?",
        (username_clean, email_clean),
    )
    if dup:
        return False, "El usuario o correo electrónico ya está registrado."

    user_id = db.execute(
        """
        INSERT INTO users (username, full_name, email, password_hash, role, accepted_ethics)
        VALUES (?, ?, ?, ?, ?, 1)
        """,
        (username_clean, full_name_clean or username_clean, email_clean, hash_password(password), role),
    )
    log_audit(db, user_id, "USER_REGISTERED", f"Nuevo usuario '{username_clean}' con rol '{role}'.", "info")
    return True, "Cuenta creada correctamente. Ya puedes iniciar sesión."


def save_generated_image_record(
    db: DatabaseClient,
    *,
    image_id: str,
    user_id: int,
    original_prompt: str,
    enhanced_prompt: str,
    style_preset: str,
    provider: str,
    model_name: str,
    aspect_ratio: str,
    encrypted_path: str,
    encrypted_b64: str,
    image_sha256: str,
    mime_type: str,
    llm_prompt_tokens: int,
    llm_completion_tokens: int,
    llm_total_tokens: int,
    llm_cost_usd: float,
    image_credits: float,
    image_cost_usd: float,
    moderation_status: str = "passed",
) -> None:
    """Persiste la generación cifrada y su consumo de tokens/costes en la base de datos."""
    total_cost = round(float(llm_cost_usd) + float(image_cost_usd), 6)
    db.execute(
        """
        INSERT INTO images (
            id, user_id, original_prompt, enhanced_prompt, style_preset,
            provider, model_name, aspect_ratio, encrypted_path, encrypted_b64,
            image_sha256, mime_type, status, llm_prompt_tokens, llm_completion_tokens,
            llm_total_tokens, llm_cost_usd, image_credits, image_cost_usd, total_cost_usd,
            moderation_status
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            image_id,
            user_id,
            original_prompt,
            enhanced_prompt,
            style_preset,
            provider,
            model_name,
            aspect_ratio,
            encrypted_path,
            encrypted_b64,
            image_sha256,
            mime_type,
            llm_prompt_tokens,
            llm_completion_tokens,
            llm_total_tokens,
            llm_cost_usd,
            image_credits,
            image_cost_usd,
            total_cost,
            moderation_status,
        ),
    )
    record_usage(
        db,
        user_id=user_id,
        action_type="image_generation",
        provider=provider,
        model_name=model_name,
        prompt_tokens=llm_prompt_tokens,
        completion_tokens=llm_completion_tokens,
        total_tokens=llm_total_tokens,
        image_credits=image_credits,
        cost_usd=total_cost,
    )
    log_audit(
        db,
        user_id,
        "IMAGE_GENERATED",
        f"Imagen {image_id} generada ({provider}/{model_name}, estilo={style_preset}, estado=pending).",
        "info",
    )


def record_usage(
    db: DatabaseClient,
    *,
    user_id: int,
    action_type: str,
    provider: str,
    model_name: str,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    total_tokens: int = 0,
    image_credits: float = 0.0,
    cost_usd: float = 0.0,
) -> None:
    """Guarda un registro granular de consumo en `usage_logs`."""
    db.execute(
        """
        INSERT INTO usage_logs (
            user_id, action_type, provider, model_name,
            prompt_tokens, completion_tokens, total_tokens, image_credits, cost_usd
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (user_id, action_type, provider, model_name, prompt_tokens, completion_tokens, total_tokens, image_credits, cost_usd),
    )


def review_image(
    db: DatabaseClient,
    *,
    image_id: str,
    reviewer_id: int,
    decision: str,
    notes: str = "",
) -> None:
    """Aprueba o rechaza una imagen pendiente (acción exclusiva del rol Aprobador)."""
    if decision not in ("approved", "rejected"):
        raise ValueError("La decisión debe ser 'approved' o 'rejected'.")
    db.execute(
        """
        UPDATE images
        SET status = ?, reviewer_id = ?, review_notes = ?, reviewed_at = datetime('now')
        WHERE id = ?
        """,
        (decision, reviewer_id, notes.strip(), image_id),
    )
    log_audit(
        db,
        reviewer_id,
        f"IMAGE_{decision.upper()}",
        f"Imagen {image_id} marcada como '{decision}'. Notas: {notes.strip() or 'Sin observaciones'}",
        "info",
    )


def list_images(
    db: DatabaseClient,
    *,
    status: str | None = None,
    user_id: int | None = None,
    style_preset: str | None = None,
    search_query: str = "",
) -> list[dict[str, Any]]:
    """Consulta imágenes uniendo nombres de autor y aprobador."""
    clauses: list[str] = []
    params: list[Any] = []

    if status:
        clauses.append("i.status = ?")
        params.append(status)
    if user_id is not None:
        clauses.append("i.user_id = ?")
        params.append(user_id)
    if style_preset and style_preset != "Todos":
        clauses.append("i.style_preset = ?")
        params.append(style_preset)
    if search_query.strip():
        like = f"%{search_query.strip()}%"
        clauses.append("(i.original_prompt LIKE ? OR i.enhanced_prompt LIKE ? OR u.username LIKE ?)")
        params.extend([like, like, like])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"""
        SELECT
            i.*,
            u.username AS author_username,
            u.full_name AS author_name,
            r.username AS reviewer_username
        FROM images i
        JOIN users u ON i.user_id = u.id
        LEFT JOIN users r ON i.reviewer_id = r.id
        {where_sql}
        ORDER BY i.created_at DESC
    """
    return db.fetch_all(sql, params)


def get_user_usage_summary(db: DatabaseClient, user_id: int) -> dict[str, Any]:
    """Resumen acumulado de tokens LLM, créditos SD y coste USD para un usuario."""
    row = db.fetch_one(
        """
        SELECT
            COALESCE(SUM(total_tokens), 0) AS total_tokens,
            COALESCE(SUM(image_credits), 0.0) AS total_credits,
            COALESCE(SUM(cost_usd), 0.0) AS total_cost_usd,
            COUNT(*) AS total_events
        FROM usage_logs
        WHERE user_id = ?
        """,
        (user_id,),
    )
    return row or {"total_tokens": 0, "total_credits": 0.0, "total_cost_usd": 0.0, "total_events": 0}


def get_global_metrics(db: DatabaseClient) -> dict[str, Any]:
    """Métricas globales para el panel del Aprobador."""
    img_stats = db.fetch_one(
        """
        SELECT
            COUNT(*) AS total_images,
            SUM(CASE WHEN status = 'approved' THEN 1 ELSE 0 END) AS approved_count,
            SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) AS pending_count,
            SUM(CASE WHEN status = 'rejected' THEN 1 ELSE 0 END) AS rejected_count
        FROM images
        """
    )
    usage_stats = db.fetch_one(
        """
        SELECT
            COALESCE(SUM(total_tokens), 0) AS total_tokens,
            COALESCE(SUM(image_credits), 0.0) AS total_credits,
            COALESCE(SUM(cost_usd), 0.0) AS total_cost_usd
        FROM usage_logs
        """
    )
    return {**(img_stats or {}), **(usage_stats or {})}


def count_paid_generations_today(db: DatabaseClient, user_id: int | None = None) -> int:
    """Cuenta las imágenes generadas hoy (UTC) con proveedores de pago (coste > 0)."""
    sql = "SELECT COUNT(*) AS total FROM images WHERE image_cost_usd > 0 AND created_at >= date('now')"
    params: tuple[Any, ...] = ()
    if user_id is not None:
        sql += " AND user_id = ?"
        params = (user_id,)
    row = db.fetch_one(sql, params)
    return int(row["total"]) if row else 0

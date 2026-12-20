"""Pruebas unitarias e integración del núcleo de FLAImage."""

from __future__ import annotations

from pathlib import Path

import pytest
from cryptography.exceptions import InvalidTag

from src import crypto_utils
from src.auth import (
    authenticate_user,
    get_user_usage_summary,
    list_images,
    register_user,
    review_image,
    save_generated_image_record,
    seed_default_users,
)
from src.db import DatabaseClient
from src.moderation import moderate_prompt
from src.sd_client import generate_image


@pytest.fixture()
def temp_db(tmp_path: Path) -> DatabaseClient:
    db = DatabaseClient(sqlite_path=tmp_path / "test_flaimage.db")
    db.init_schema()
    seed_default_users(db)
    return db


def test_user_auth_and_roles(temp_db: DatabaseClient) -> None:
    designer = authenticate_user(temp_db, "disenador", "FlaimageUser2026!")
    approver = authenticate_user(temp_db, "aprobador", "FlaimageAdmin2026!")
    assert designer is not None and designer["role"] == "Usuario"
    assert approver is not None and approver["role"] == "Aprobador"
    assert authenticate_user(temp_db, "disenador", "wrongpass") is None

    ok_fail, _ = register_user(
        temp_db,
        username="nuevo",
        full_name="Nuevo",
        email="nuevo@flaimage.studio",
        password="Password123!",
        role="Usuario",
        accepted_ethics=False,
    )
    assert not ok_fail

    ok_pass, _ = register_user(
        temp_db,
        username="nuevo",
        full_name="Nuevo Diseñador",
        email="nuevo@flaimage.studio",
        password="Password123!",
        role="Usuario",
        accepted_ethics=True,
    )
    assert ok_pass
    assert authenticate_user(temp_db, "nuevo", "Password123!") is not None


def test_aes_256_gcm_encryption_and_tamper_detection(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(crypto_utils, "ENCRYPTED_STORAGE_DIR", tmp_path / "enc")
    monkeypatch.setattr(crypto_utils, "DATA_DIR", tmp_path / "data")
    monkeypatch.delenv("FLAIMAGE_MASTER_KEY", raising=False)

    raw_bytes = b"\x89PNG\r\n\x1a\nfake-image-payload-for-test"
    rel_path, sha_hex, enc_b64 = crypto_utils.encrypt_and_store_image(
        image_id="img001",
        image_bytes=raw_bytes,
        associated_text="user:1|img:img001",
    )

    recovered = crypto_utils.load_and_verify_image(
        encrypted_path=str(tmp_path / rel_path),
        encrypted_b64=enc_b64,
        expected_sha256=sha_hex,
        associated_text="user:1|img:img001",
    )
    assert recovered == raw_bytes

    # Alterar el archivo cifrado debe fallar la autenticación GCM
    enc_file = tmp_path / rel_path
    tampered = bytearray(enc_file.read_bytes())
    tampered[-1] ^= 0xFF
    enc_file.write_bytes(bytes(tampered))

    with pytest.raises(InvalidTag):
        crypto_utils.load_and_verify_image(
            encrypted_path=str(enc_file),
            encrypted_b64=None,
            expected_sha256=sha_hex,
            associated_text="user:1|img:img001",
        )


def test_moderation_blocks_harmful_prompts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    blocked = moderate_prompt("Create a deepfake of a politician and explicit nude scene")
    assert not blocked.allowed
    assert len(blocked.flagged_categories) >= 1

    safe = moderate_prompt("Cartel minimalista de cafetería artesanal en acuarela")
    assert safe.allowed


def test_end_to_end_demo_generation_approval_and_usage(temp_db: DatabaseClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(crypto_utils, "ENCRYPTED_STORAGE_DIR", tmp_path / "enc")
    monkeypatch.setattr(crypto_utils, "DATA_DIR", tmp_path / "data")

    designer = authenticate_user(temp_db, "disenador", "FlaimageUser2026!")
    approver = authenticate_user(temp_db, "aprobador", "FlaimageAdmin2026!")
    assert designer and approver

    gen = generate_image(
        "Un zorro con gafas trabajando en diseño gráfico",
        style_name="Anime",
        provider="Modo Demo Local",
        aspect_ratio="1:1",
    )
    assert gen.is_demo and len(gen.image_bytes) > 500

    rel_path, sha_hex, enc_b64 = crypto_utils.encrypt_and_store_image(
        image_id="demo123",
        image_bytes=gen.image_bytes,
        associated_text=f"user:{designer['id']}|img:demo123",
    )

    save_generated_image_record(
        temp_db,
        image_id="demo123",
        user_id=int(designer["id"]),
        original_prompt="Un zorro diseñador",
        enhanced_prompt=gen.final_prompt,
        style_preset="Anime",
        provider=gen.provider,
        model_name=gen.model_name,
        aspect_ratio="1:1",
        encrypted_path=str(tmp_path / rel_path),
        encrypted_b64=enc_b64,
        image_sha256=sha_hex,
        mime_type=gen.mime_type,
        llm_prompt_tokens=150,
        llm_completion_tokens=200,
        llm_total_tokens=350,
        llm_cost_usd=0.0012,
        image_credits=3.5,
        image_cost_usd=0.035,
    )

    assert len(list_images(temp_db, status="pending")) == 1
    assert len(list_images(temp_db, status="approved")) == 0

    review_image(
        temp_db,
        image_id="demo123",
        reviewer_id=int(approver["id"]),
        decision="approved",
        notes="Lista para cliente",
    )

    approved = list_images(temp_db, status="approved")
    assert len(approved) == 1
    assert approved[0]["reviewer_username"] == "aprobador"

    summary = get_user_usage_summary(temp_db, int(designer["id"]))
    assert int(summary["total_tokens"]) == 350
    assert float(summary["total_cost_usd"]) == pytest.approx(0.0362, abs=1e-5)


def test_self_registration_cannot_grant_approver_role(temp_db: DatabaseClient) -> None:
    ok, msg = register_user(
        temp_db,
        username="intruso",
        full_name="Intruso",
        email="intruso@flaimage.studio",
        password="Password123!",
        role="Aprobador",
        accepted_ethics=True,
    )
    assert not ok and "Usuario" in msg


def test_paid_choice_detection_and_daily_counter(temp_db: DatabaseClient) -> None:
    from src.auth import count_paid_generations_today
    from src.config import is_paid_choice

    assert not is_paid_choice("Stable Diffusion (Hugging Face)", "sd3.5-large-turbo-space")
    assert not is_paid_choice("Modo Demo Local", "sd3.5-demo-simulator")
    assert is_paid_choice("OpenAI (GPT Image)", "gpt-image-2")
    assert is_paid_choice("Stable Diffusion (Hugging Face)", "stabilityai/stable-diffusion-3.5-large")

    user = authenticate_user(temp_db, "disenador", "FlaimageUser2026!")
    assert user is not None
    common = dict(
        user_id=int(user["id"]), original_prompt="p", enhanced_prompt="p", style_preset="Anime",
        aspect_ratio="1:1", encrypted_path="x", encrypted_b64="eA==", image_sha256="0" * 64,
        mime_type="image/png", llm_prompt_tokens=0, llm_completion_tokens=0, llm_total_tokens=0,
        llm_cost_usd=0.0, image_credits=0.0,
    )
    save_generated_image_record(temp_db, image_id="paid1", provider="OpenAI (GPT Image)",
                                model_name="gpt-image-2", image_cost_usd=0.02, **common)
    save_generated_image_record(temp_db, image_id="free1", provider="Stable Diffusion (Hugging Face)",
                                model_name="sdxl-space", image_cost_usd=0.0, **common)
    assert count_paid_generations_today(temp_db, int(user["id"])) == 1
    assert count_paid_generations_today(temp_db) == 1

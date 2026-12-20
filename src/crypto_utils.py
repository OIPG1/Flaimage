"""Utilidades criptográficas para confidencialidad e integridad de imágenes en reposo.

Implementa cifrado autenticado AEAD con AES-256-GCM (`cryptography`) y
verificación adicional mediante huella SHA-256.
"""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
from pathlib import Path

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from src.config import DATA_DIR, ENCRYPTED_STORAGE_DIR, get_secret

NONCE_SIZE_BYTES = 12


def _load_or_create_master_key() -> bytes:
    """Carga la clave maestra de 256 bits desde configuración o genera una persistente en local."""
    raw_secret = get_secret("FLAIMAGE_MASTER_KEY")
    if raw_secret:
        try:
            decoded = base64.b64decode(raw_secret)
            if len(decoded) == 32:
                return decoded
        except Exception:
            pass
        # Derivación determinista de 32 bytes si el usuario introdujo una passphrase textual
        return hashlib.sha256(raw_secret.encode("utf-8")).digest()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    key_file = DATA_DIR / ".master_key"
    if key_file.exists():
        stored = key_file.read_text(encoding="utf-8").strip()
        decoded = base64.b64decode(stored)
        if len(decoded) == 32:
            return decoded

    new_key = AESGCM.generate_key(bit_length=256)
    key_file.write_text(base64.b64encode(new_key).decode("ascii"), encoding="utf-8")
    return new_key


def compute_sha256(data: bytes) -> str:
    """Calcula el hash hexadecimal SHA-256 de los bytes originales de la imagen."""
    return hashlib.sha256(data).hexdigest()


def encrypt_bytes(plaintext: bytes, associated_data: bytes | None = None, key: bytes | None = None) -> bytes:
    """Cifra bytes con AES-256-GCM anteponiendo el nonce aleatorio de 12 bytes."""
    active_key = key or _load_or_create_master_key()
    nonce = secrets.token_bytes(NONCE_SIZE_BYTES)
    aesgcm = AESGCM(active_key)
    ciphertext = aesgcm.encrypt(nonce, plaintext, associated_data)
    return nonce + ciphertext


def decrypt_bytes(payload: bytes, associated_data: bytes | None = None, key: bytes | None = None) -> bytes:
    """Descifra y valida la etiqueta de autenticación GCM (lanza `InvalidTag` si hay manipulación)."""
    if len(payload) <= NONCE_SIZE_BYTES:
        raise ValueError("Payload cifrado corrupto o incompleto.")
    active_key = key or _load_or_create_master_key()
    nonce = payload[:NONCE_SIZE_BYTES]
    ciphertext = payload[NONCE_SIZE_BYTES:]
    aesgcm = AESGCM(active_key)
    return aesgcm.decrypt(nonce, ciphertext, associated_data)


def encrypt_and_store_image(
    image_id: str,
    image_bytes: bytes,
    associated_text: str = "",
) -> tuple[str, str, str]:
    """Cifra una imagen con AES-256-GCM, la guarda en disco local y devuelve rutas/metadatos.

    Returns:
        (ruta_relativa_cifrada, sha256_original, payload_base64)
    """
    ENCRYPTED_STORAGE_DIR.mkdir(parents=True, exist_ok=True)
    aad = associated_text.encode("utf-8") if associated_text else None
    sha256_hex = compute_sha256(image_bytes)
    encrypted_payload = encrypt_bytes(image_bytes, associated_data=aad)

    file_path = ENCRYPTED_STORAGE_DIR / f"{image_id}.enc"
    file_path.write_bytes(encrypted_payload)

    rel_path = str(file_path.relative_to(ENCRYPTED_STORAGE_DIR.parent)).replace("\\", "/")
    payload_b64 = base64.b64encode(encrypted_payload).decode("ascii")
    return rel_path, sha256_hex, payload_b64


def load_and_verify_image(
    encrypted_path: str | None,
    encrypted_b64: str | None,
    expected_sha256: str,
    associated_text: str = "",
) -> bytes:
    """Descifra una imagen (desde disco local o blob en BD) y verifica su integridad criptográfica."""
    payload: bytes | None = None

    if encrypted_path:
        candidate = Path(encrypted_path)
        if not candidate.is_absolute():
            candidate = ENCRYPTED_STORAGE_DIR.parent / encrypted_path
        if candidate.exists():
            payload = candidate.read_bytes()

    if payload is None and encrypted_b64:
        payload = base64.b64decode(encrypted_b64)

    if payload is None:
        raise FileNotFoundError("No se encontró el archivo cifrado ni el respaldo en base de datos.")

    aad = associated_text.encode("utf-8") if associated_text else None
    decrypted = decrypt_bytes(payload, associated_data=aad)

    if expected_sha256 and compute_sha256(decrypted) != expected_sha256:
        raise ValueError("Fallo de integridad SHA-256: la imagen descifrada no coincide con su huella original.")

    return decrypted

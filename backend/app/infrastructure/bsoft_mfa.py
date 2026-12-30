"""Gerenciamento de segredos MFA (criptografados) e sessões BSoft por usuário."""

from __future__ import annotations

import logging
import os
import tempfile
from pathlib import Path
from typing import Optional

from bsoft_auth import FileSessionStore, SecretCipher
from bsoft_auth.qr import OTPAuthParams, extract_totp_from_qr, parse_otpauth_uri
from .database import BASE_STORAGE_DIR, Database, db as default_db

logger = logging.getLogger(__name__)

_DEFAULT_SESSIONS_DIR = BASE_STORAGE_DIR / "bsoft_sessions"


def get_sessions_dir() -> Path:
    """Retorna diretório gravável para persistência de sessões BSoft por usuário."""
    configured = os.getenv("BSOFT_SESSIONS_DIR", "").strip()
    primary = Path(configured) if configured else _DEFAULT_SESSIONS_DIR
    try:
        primary.mkdir(parents=True, exist_ok=True)
        probe = primary / ".write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return primary
    except Exception:
        fallback = Path(tempfile.gettempdir()) / "contratos_bsoft_sessions"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


def get_session_store() -> FileSessionStore:
    """Retorna FileSessionStore configurado para o diretório de sessões."""
    return FileSessionStore(get_sessions_dir())


def normalize_username(username: str) -> str:
    """Normaliza o login BSoft para chave consistente de banco."""
    return username.strip().lower()


def get_cipher() -> SecretCipher:
    """Retorna SecretCipher usando BSOFT_FERNET_KEY ou chave local persistida em dev."""
    env_key = os.getenv("BSOFT_FERNET_KEY", "").strip()
    if env_key:
        return SecretCipher(env_key)

    key_file = get_sessions_dir() / ".bsoft_fernet.key"
    if key_file.is_file():
        saved_key = key_file.read_text(encoding="utf-8").strip()
        if saved_key:
            return SecretCipher(saved_key)

    generated = SecretCipher.generate_key()
    key_file.write_text(generated, encoding="utf-8")
    logger.warning(
        "BSOFT_FERNET_KEY não definida; usando chave local gerada em %s. "
        "Defina BSOFT_FERNET_KEY em produção.",
        key_file,
    )
    return SecretCipher(generated)


def save_user_mfa(
    username: str,
    secret: str,
    *,
    issuer: str = "",
    account: str = "",
    target_db: Database = default_db,
) -> None:
    """Criptografa e persiste o segredo MFA TOTP de um usuário BSoft."""
    norm_user = normalize_username(username)
    if not norm_user:
        raise ValueError("username não pode ser vazio.")
    clean_secret = "".join(secret.split()).upper()
    if not clean_secret:
        raise ValueError("Segredo MFA não pode ser vazio.")

    encrypted = get_cipher().encrypt(clean_secret)
    with target_db.transaction() as cur:
        cur.execute(
            """
            INSERT INTO bsoft_user_mfa (username, encrypted_mfa_secret, issuer, account, updated_at)
            VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(username) DO UPDATE SET
                encrypted_mfa_secret = excluded.encrypted_mfa_secret,
                issuer = COALESCE(NULLIF(excluded.issuer, ''), bsoft_user_mfa.issuer),
                account = COALESCE(NULLIF(excluded.account, ''), bsoft_user_mfa.account),
                updated_at = CURRENT_TIMESTAMP
            """,
            (norm_user, encrypted, issuer or None, account or None),
        )


def get_user_mfa_secret(
    username: str,
    *,
    target_db: Database = default_db,
) -> Optional[str]:
    """Descriptografa e retorna o segredo MFA salvo do usuário, se existir."""
    norm_user = normalize_username(username)
    if not norm_user:
        return None
    conn = target_db.get_connection()
    row = conn.execute(
        "SELECT encrypted_mfa_secret FROM bsoft_user_mfa WHERE username = ?",
        (norm_user,),
    ).fetchone()
    if row is None:
        return None
    try:
        return get_cipher().decrypt(row["encrypted_mfa_secret"])
    except ValueError as exc:
        logger.error("Falha ao descriptografar MFA do usuário %s: %s", norm_user, exc)
        return None


def delete_user_mfa(
    username: str,
    *,
    target_db: Database = default_db,
) -> bool:
    """Remove o segredo MFA salvo de um usuário."""
    norm_user = normalize_username(username)
    if not norm_user:
        return False
    with target_db.transaction() as cur:
        cur.execute("DELETE FROM bsoft_user_mfa WHERE username = ?", (norm_user,))
        return cur.rowcount > 0


def resolve_mfa_secret(
    username: str,
    explicit_secret: Optional[str] = None,
    *,
    target_db: Database = default_db,
) -> Optional[str]:
    """Resolve segredo MFA na ordem: explícito -> banco do usuário -> BSOFT_MFA_SECRET."""
    if explicit_secret and explicit_secret.strip():
        return "".join(explicit_secret.split()).upper()
    saved = get_user_mfa_secret(username, target_db=target_db)
    if saved:
        return saved
    env_secret = os.getenv("BSOFT_MFA_SECRET", "").strip()
    return "".join(env_secret.split()).upper() if env_secret else None


def extract_mfa_from_qr_or_uri(
    *,
    image_path: Optional[Path] = None,
    otpauth_uri: Optional[str] = None,
    raw_secret: Optional[str] = None,
) -> OTPAuthParams:
    """Extrai parâmetros TOTP de imagem QR Code, URI otpauth:// ou segredo Base32."""
    if image_path is not None:
        return extract_totp_from_qr(image_path)
    if otpauth_uri and otpauth_uri.strip():
        return parse_otpauth_uri(otpauth_uri)
    if raw_secret and raw_secret.strip():
        clean = "".join(raw_secret.split()).upper()
        return OTPAuthParams(
            raw_uri="",
            secret=clean,
            issuer="BSoft",
            account="",
            period=30,
            digits=6,
            algorithm="SHA1",
        )
    raise ValueError("Informe uma imagem QR Code, URI otpauth:// ou segredo Base32.")

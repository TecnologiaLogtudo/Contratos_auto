from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bsoft_auth.client import LoginChallenge
from backend.app.domain.errors import AuthenticationError
from backend.app.engine.pages.login_page import LoginPage
from backend.app.infrastructure import bsoft_mfa
from backend.app.infrastructure.database import Database
from backend.app.main import app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("BSOFT_SESSIONS_DIR", str(tmp_path / "sessions"))
    monkeypatch.delenv("BSOFT_FERNET_KEY", raising=False)
    test_db = Database(tmp_path / "test_bsoft.db")
    monkeypatch.setattr(bsoft_mfa, "default_db", test_db)
    monkeypatch.setattr(
        bsoft_mfa,
        "save_user_mfa",
        lambda u, s, **kw: Database.transaction(test_db).__enter__()
        and None,
    )
    return TestClient(app)


def test_mfa_storage_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("BSOFT_SESSIONS_DIR", str(tmp_path / "sessions"))
    monkeypatch.delenv("BSOFT_FERNET_KEY", raising=False)
    test_db = Database(tmp_path / "mfa.db")

    bsoft_mfa.save_user_mfa(
        "Vania",
        "JBSWY3DPEHPK3PXP",
        issuer="BSoft",
        account="vania",
        target_db=test_db,
    )
    row = test_db.get_connection().execute(
        "SELECT encrypted_mfa_secret FROM bsoft_user_mfa WHERE username = ?",
        ("vania",),
    ).fetchone()
    assert row is not None
    assert row["encrypted_mfa_secret"] != "JBSWY3DPEHPK3PXP"
    assert bsoft_mfa.resolve_mfa_secret("Vania", target_db=test_db) == "JBSWY3DPEHPK3PXP"
    assert bsoft_mfa.delete_user_mfa("Vania", target_db=test_db) is True
    assert bsoft_mfa.resolve_mfa_secret("Vania", target_db=test_db) is None


def test_api_mfa_onboarding_and_two_step_otp(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("BSOFT_SESSIONS_DIR", str(tmp_path / "sessions"))
    monkeypatch.delenv("BSOFT_FERNET_KEY", raising=False)
    test_db = Database(tmp_path / "api_mfa.db")

    orig_save = bsoft_mfa.save_user_mfa
    orig_resolve = bsoft_mfa.resolve_mfa_secret
    orig_delete = bsoft_mfa.delete_user_mfa

    with (
        patch(
            "backend.app.api.routes.save_user_mfa",
            side_effect=lambda u, s, **kw: orig_save(u, s, target_db=test_db, **kw),
        ),
        patch(
            "backend.app.api.routes.resolve_mfa_secret",
            side_effect=lambda u, exp=None: orig_resolve(u, exp, target_db=test_db),
        ),
        patch(
            "backend.app.api.routes.delete_user_mfa",
            side_effect=lambda u: orig_delete(u, target_db=test_db),
        ),
    ):
        api_client = TestClient(app)

        res = api_client.post(
            "/api/v2/bsoft/mfa/qrcode",
            data={
                "username": "Vania",
                "otpauth_uri": "otpauth://totp/BSoft:vania?secret=JBSWY3DPEHPK3PXP&issuer=BSoft",
            },
        )
        assert res.status_code == 200
        assert res.json()["has_mfa_secret"] is True

        status_res = api_client.get("/api/v2/bsoft/auth/status", params={"username": "Vania"})
        assert status_res.status_code == 200
        assert status_res.json()["has_mfa_secret"] is True

        challenge = LoginChallenge(
            challenge_id="chal-contratos-1",
            status="needs_otp",
            expires_at=9999999999.0,
        )
        with (
            patch("backend.app.api.routes.BSoftAuthenticator.iniciar_login", return_value=challenge),
            patch(
                "backend.app.api.routes.BSoftAuthenticator.confirmar_otp",
                return_value={"PHPSESSID": "xyz"},
            ) as mock_confirm,
        ):
            r1 = api_client.post(
                "/api/v2/bsoft/auth/iniciar",
                json={"username": "vania", "password": "secret"},
            )
            assert r1.status_code == 200
            assert r1.json()["status"] == "needs_otp"

            r2 = api_client.post(
                "/api/v2/bsoft/auth/confirmar-otp",
                json={"challenge_id": "chal-contratos-1", "codigo": "123456"},
            )
            assert r2.status_code == 200
            assert r2.json()["status"] == "authenticated"
            mock_confirm.assert_called_once_with("chal-contratos-1", "123456")

        del_res = api_client.delete("/api/v2/bsoft/mfa/Vania")
        assert del_res.status_code == 200
        assert del_res.json()["removed"] is True


def test_login_page_uses_bsoft_authenticator_with_mfa_and_otp_provider():
    page = MagicMock()
    lp = LoginPage(page)
    otp_fn = MagicMock(return_value="654321")

    with (
        patch("backend.app.engine.pages.login_page.get_session_store") as mock_store_fn,
        patch("backend.app.engine.pages.login_page.BSoftAuthenticator") as mock_auth_cls,
    ):
        mock_store_fn.return_value.load.return_value = None
        lp.login(
            "vania",
            "secret",
            "https://logtudo.e-login.net/versoes/versao5.0/rotinas/formulario.php",
            mfa_secret="JBSWY3DPEHPK3PXP",
            otp_provider=otp_fn,
        )

    mock_auth_cls.return_value.autenticar_pagina.assert_called_once_with(page)
    assert mock_auth_cls.call_args.kwargs["otp_provider"] is otp_fn


def test_login_page_reuses_authenticated_session_store():
    page = MagicMock()
    page.url = "https://logtudo.e-login.net/versoes/versao5.0/rotinas/c.php"
    lp = LoginPage(page)
    store = MagicMock()
    store.load.return_value = {"cookies": [{"name": "PHPSESSID", "value": "1"}]}

    with patch("backend.app.engine.pages.login_page.BSoftAuthenticator") as mock_auth_cls:
        lp.login(
            "vania",
            "secret",
            "https://logtudo.e-login.net/versoes/versao5.0/rotinas/formulario.php",
            session_store=store,
        )

    mock_auth_cls.assert_not_called()
    assert page.goto.call_count == 2

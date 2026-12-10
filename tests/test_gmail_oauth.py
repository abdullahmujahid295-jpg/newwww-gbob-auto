import unittest
from unittest.mock import patch

from fastapi import HTTPException

from backend.main import (
    _decrypt_secret,
    _encrypt_secret,
    _fetch_google_oauth_token,
    _gmail_config,
    _gmail_pubsub_topic_name,
    _google_oauth_flow,
)


class GmailOAuthTests(unittest.TestCase):
    def test_encrypted_secret_round_trip(self):
        with patch.dict("os.environ", {"SECRET_KEY": "test-secret-key-that-is-at-least-32-characters"}):
            encrypted = _encrypt_secret('{"refresh_token":"refresh"}')
            self.assertNotEqual(encrypted, '{"refresh_token":"refresh"}')
            self.assertEqual(_decrypt_secret(encrypted), '{"refresh_token":"refresh"}')

    def test_invalid_encrypted_secret_is_reported(self):
        with patch.dict("os.environ", {"SECRET_KEY": "test-secret-key-that-is-at-least-32-characters"}):
            with self.assertRaises(HTTPException) as raised:
                _decrypt_secret("not-a-valid-fernet-token")
            self.assertEqual(raised.exception.status_code, 500)

    def test_gmail_config_requires_oauth_credentials(self):
        with patch.dict("os.environ", {
            "GOOGLE_OAUTH_CLIENT_ID": "",
            "GOOGLE_OAUTH_CLIENT_SECRET": "",
        }, clear=False):
            with self.assertRaises(HTTPException) as raised:
                _gmail_config()
            self.assertEqual(raised.exception.status_code, 503)

    def test_gmail_config_accepts_oauth_credentials(self):
        with patch.dict("os.environ", {
            "GOOGLE_OAUTH_CLIENT_ID": "client-id",
            "GOOGLE_OAUTH_CLIENT_SECRET": "client-secret",
            "GOOGLE_OAUTH_REDIRECT_URI": "https://example.com/api/gmail/oauth/callback",
        }, clear=False):
            config, redirect_uri = _gmail_config()
            self.assertEqual(config["web"]["client_id"], "client-id")
            self.assertEqual(redirect_uri, "https://example.com/api/gmail/oauth/callback")

    def test_gmail_config_uses_render_callback_when_no_override_is_set(self):
        with patch.dict("os.environ", {
            "GOOGLE_OAUTH_CLIENT_ID": "client-id",
            "GOOGLE_OAUTH_CLIENT_SECRET": "client-secret",
            "GOOGLE_OAUTH_REDIRECT_URI": "",
            "PUBLIC_BASE_URL": "",
            "RENDER_EXTERNAL_URL": "https://gbob-example.onrender.com",
        }, clear=False):
            _, redirect_uri = _gmail_config()
        self.assertEqual(redirect_uri, "https://gbob-example.onrender.com/api/gmail/oauth/callback")

    def test_oauth_callback_flow_reuses_pkce_verifier(self):
        config = {
            "web": {
                "client_id": "client-id",
                "client_secret": "client-secret",
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        }
        scopes = ["openid"]
        redirect_uri = "http://127.0.0.1:8000/api/gmail/oauth/callback"

        start_flow = _google_oauth_flow(config, scopes, redirect_uri)
        authorization_url, _ = start_flow.authorization_url()
        callback_flow = _google_oauth_flow(
            config,
            scopes,
            redirect_uri,
            start_flow.code_verifier,
        )

        self.assertIn("code_challenge=", authorization_url)
        self.assertEqual(callback_flow.code_verifier, start_flow.code_verifier)

    def test_oauth_token_accepts_additional_previously_granted_scopes(self):
        scopes = ["openid", "https://www.googleapis.com/auth/spreadsheets"]
        flow = _google_oauth_flow(
            {
                "web": {
                    "client_id": "client-id",
                    "client_secret": "client-secret",
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
            },
            scopes,
            "http://127.0.0.1:8000/api/sheets/oauth/callback",
            "v" * 43,
        )
        flow.oauth2session.token = {
            "scope": "openid https://www.googleapis.com/auth/spreadsheets "
            "https://www.googleapis.com/auth/gmail.readonly"
        }

        with patch.object(flow, "fetch_token") as fetch_token:
            _fetch_google_oauth_token(flow, "authorization-code", scopes)

        fetch_token.assert_called_once_with(code="authorization-code")
        self.assertEqual(flow.oauth2session.scope, scopes)

    def test_oauth_token_rejects_missing_requested_scopes(self):
        scopes = ["openid", "https://www.googleapis.com/auth/spreadsheets"]
        flow = _google_oauth_flow(
            {
                "web": {
                    "client_id": "client-id",
                    "client_secret": "client-secret",
                    "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                    "token_uri": "https://oauth2.googleapis.com/token",
                }
            },
            scopes,
            "http://127.0.0.1:8000/api/sheets/oauth/callback",
            "v" * 43,
        )
        flow.oauth2session.token = {"scope": "openid"}

        with patch.object(flow, "fetch_token"):
            with self.assertRaises(HTTPException) as raised:
                _fetch_google_oauth_token(flow, "authorization-code", scopes)

        self.assertEqual(raised.exception.status_code, 403)
        self.assertEqual(flow.oauth2session.scope, scopes)

    def test_pubsub_topic_name_uses_configured_project(self):
        with patch.dict("os.environ", {
            "GOOGLE_CLOUD_PROJECT": "gbob-project",
            "PUBSUB_TOPIC": "gmail-events",
        }, clear=False):
            self.assertEqual(
                _gmail_pubsub_topic_name(),
                "projects/gbob-project/topics/gmail-events",
            )


if __name__ == "__main__":
    unittest.main()
# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

"""Unit tests for the generic OIDC provider (Authentik and compatible IdPs).

Seam under test: plane.authentication.provider.oauth.oidc.OIDCProvider.
Everything below the provider (HTTP calls to the IdP) is mocked; everything
above it (views, Adapter.complete_login_or_signup) is out of scope here.
"""

from unittest.mock import patch
from urllib.parse import parse_qs, urlparse

import pytest

from plane.authentication.adapter.error import (
    AUTHENTICATION_ERROR_CODES,
    AuthenticationException,
)
from plane.authentication.provider.oauth.oidc import OIDCProvider
from plane.license.models import InstanceConfiguration

OIDC_CONFIG = {
    "OIDC_URL_AUTHORIZE": "https://authentik.example.com/application/o/authorize/",
    "OIDC_URL_TOKEN": "https://authentik.example.com/application/o/token/",
    "OIDC_URL_USERINFO": "https://authentik.example.com/application/o/userinfo/",
    "OIDC_CLIENT_ID": "plane-client-id",
    "OIDC_CLIENT_SECRET": "plane-client-secret",
}


def _set_config(**overrides):
    """Seed InstanceConfiguration rows for the OIDC keys.

    Passing a key with value=None omits it entirely, simulating an
    unconfigured key (get_configuration_value falls through to its default).
    """
    values = {**OIDC_CONFIG, **overrides}
    for key, value in values.items():
        if value is None:
            continue
        InstanceConfiguration.objects.update_or_create(
            key=key, defaults={"value": value, "category": "OIDC", "is_encrypted": False}
        )


@pytest.mark.unit
class TestOIDCProviderConfiguration:
    """Constructing the provider must fail closed when configuration is incomplete."""

    @pytest.mark.django_db
    def test_raises_not_configured_when_no_config_present(self, rf):
        request = rf.get("/auth/oidc/")
        with pytest.raises(AuthenticationException) as exc_info:
            OIDCProvider(request=request, state="state123")
        assert exc_info.value.error_code == AUTHENTICATION_ERROR_CODES["OIDC_NOT_CONFIGURED"]

    @pytest.mark.django_db
    def test_raises_not_configured_when_partially_configured(self, rf):
        _set_config(OIDC_CLIENT_SECRET=None)
        request = rf.get("/auth/oidc/")
        with pytest.raises(AuthenticationException) as exc_info:
            OIDCProvider(request=request, state="state123")
        assert exc_info.value.error_code == AUTHENTICATION_ERROR_CODES["OIDC_NOT_CONFIGURED"]


@pytest.mark.unit
class TestOIDCProviderAuthUrl:
    """The authorization URL must be built from the three configured endpoint URLs."""

    @pytest.mark.django_db
    def test_builds_authorization_url_from_configured_endpoints(self, rf):
        _set_config()
        request = rf.get("/auth/oidc/")

        provider = OIDCProvider(request=request, state="my-state")
        auth_url = provider.get_auth_url()

        parsed = urlparse(auth_url)
        query = parse_qs(parsed.query)

        assert auth_url.startswith(OIDC_CONFIG["OIDC_URL_AUTHORIZE"])
        assert query["client_id"] == [OIDC_CONFIG["OIDC_CLIENT_ID"]]
        assert query["scope"] == ["openid email profile"]
        assert query["response_type"] == ["code"]
        assert query["state"] == ["my-state"]
        assert query["redirect_uri"] == ["http://testserver/auth/oidc/callback/"]

    @pytest.mark.django_db
    def test_space_flow_uses_space_callback_uri(self, rf):
        _set_config()
        request = rf.get("/auth/spaces/oidc/")

        provider = OIDCProvider(request=request, state="my-state", is_space=True)
        query = parse_qs(urlparse(provider.get_auth_url()).query)

        assert query["redirect_uri"] == ["http://testserver/auth/spaces/oidc/callback/"]


@pytest.mark.unit
class TestOIDCProviderTokenExchange:
    """set_token_data() must exchange the code at the configured token endpoint."""

    @pytest.mark.django_db
    @patch("plane.authentication.adapter.oauth.requests.post")
    def test_set_token_data_normalizes_token_response(self, mock_post, rf):
        _set_config()
        request = rf.get("/auth/oidc/")
        provider = OIDCProvider(request=request, code="auth-code-xyz", state="state123")

        mock_response = mock_post.return_value
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {
            "access_token": "access-123",
            "refresh_token": "refresh-456",
            "expires_in": 3600,
            "id_token": "id-token-789",
        }

        provider.set_token_data()

        assert provider.token_data["access_token"] == "access-123"
        assert provider.token_data["refresh_token"] == "refresh-456"
        assert provider.token_data["id_token"] == "id-token-789"
        assert provider.token_data["access_token_expired_at"] is not None

        called_url = mock_post.call_args.args[0]
        assert called_url == OIDC_CONFIG["OIDC_URL_TOKEN"]
        sent_data = mock_post.call_args.kwargs["data"]
        assert sent_data["grant_type"] == "authorization_code"
        assert sent_data["code"] == "auth-code-xyz"
        assert sent_data["client_id"] == OIDC_CONFIG["OIDC_CLIENT_ID"]
        assert sent_data["client_secret"] == OIDC_CONFIG["OIDC_CLIENT_SECRET"]


@pytest.mark.unit
class TestOIDCProviderUserData:
    """set_user_data() must map standard OIDC claims and enforce verified email."""

    @pytest.mark.django_db
    @patch("plane.authentication.adapter.oauth.requests.get")
    def test_set_user_data_maps_standard_oidc_claims(self, mock_get, rf):
        _set_config()
        request = rf.get("/auth/oidc/")
        provider = OIDCProvider(request=request, code="auth-code-xyz", state="state123")
        provider.token_data = {"access_token": "access-123"}

        mock_response = mock_get.return_value
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = {
            "sub": "authentik-sub-001",
            "email": "person@example.com",
            "email_verified": True,
            "given_name": "Ada",
            "family_name": "Lovelace",
            "picture": "https://authentik.example.com/media/avatar.png",
        }

        provider.set_user_data()

        assert provider.user_data["email"] == "person@example.com"
        user = provider.user_data["user"]
        assert user["provider_id"] == "authentik-sub-001"
        assert user["email"] == "person@example.com"
        assert user["first_name"] == "Ada"
        assert user["last_name"] == "Lovelace"
        assert user["avatar"] == "https://authentik.example.com/media/avatar.png"
        assert user["is_password_autoset"] is True

    @pytest.mark.django_db
    @pytest.mark.parametrize(
        "claims",
        [
            pytest.param({"sub": "x", "email": "a@example.com"}, id="missing-claim"),
            pytest.param({"sub": "x", "email": "a@example.com", "email_verified": False}, id="explicit-false"),
            pytest.param({"sub": "x", "email": "a@example.com", "email_verified": "true"}, id="truthy-string"),
            pytest.param({"sub": "x", "email": "a@example.com", "email_verified": 1}, id="truthy-int"),
            pytest.param({"sub": "x", "email": "a@example.com", "email_verified": None}, id="explicit-none"),
        ],
    )
    @patch("plane.authentication.adapter.oauth.requests.get")
    def test_set_user_data_rejects_unless_email_verified_is_exactly_true(self, mock_get, rf, claims):
        """Strict fail-closed check (GHSA-7j95-vh8g-f365): only the literal
        boolean True is accepted. Everything else — absent, False, "true"
        (string), 1 (int), None — must reject, since linking is by email."""
        _set_config()
        request = rf.get("/auth/oidc/")
        provider = OIDCProvider(request=request, code="auth-code-xyz", state="state123")
        provider.token_data = {"access_token": "access-123"}

        mock_response = mock_get.return_value
        mock_response.raise_for_status.return_value = None
        mock_response.json.return_value = claims

        with pytest.raises(AuthenticationException) as exc_info:
            provider.set_user_data()

        assert exc_info.value.error_code == AUTHENTICATION_ERROR_CODES["OAUTH_PROVIDER_UNVERIFIED_EMAIL"]

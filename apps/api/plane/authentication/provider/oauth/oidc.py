# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import os
from datetime import datetime, timedelta
from urllib.parse import urlencode

import pytz

# Module imports
from plane.authentication.adapter.oauth import OauthAdapter
from plane.license.utils.instance_value import get_configuration_value
from plane.authentication.adapter.error import (
    AUTHENTICATION_ERROR_CODES,
    AuthenticationException,
)


class OIDCProvider(OauthAdapter):
    """Generic OpenID Connect provider (Authentik and other OIDC-compliant IdPs).

    Unlike gitlab/gitea (which derive endpoint URLs from a configured host),
    the three endpoint URLs are entered explicitly by the operator — there is
    no discovery-document fetch at runtime. See spec: authentication contract
    §Configuration contract.
    """

    provider = "oidc"
    scope = "openid email profile"

    def __init__(self, request, code=None, state=None, callback=None, is_space=False):
        (
            OIDC_URL_AUTHORIZE,
            OIDC_URL_TOKEN,
            OIDC_URL_USERINFO,
            OIDC_CLIENT_ID,
            OIDC_CLIENT_SECRET,
        ) = get_configuration_value(
            [
                {
                    "key": "OIDC_URL_AUTHORIZE",
                    "default": os.environ.get("OIDC_URL_AUTHORIZE"),
                },
                {
                    "key": "OIDC_URL_TOKEN",
                    "default": os.environ.get("OIDC_URL_TOKEN"),
                },
                {
                    "key": "OIDC_URL_USERINFO",
                    "default": os.environ.get("OIDC_URL_USERINFO"),
                },
                {
                    "key": "OIDC_CLIENT_ID",
                    "default": os.environ.get("OIDC_CLIENT_ID"),
                },
                {
                    "key": "OIDC_CLIENT_SECRET",
                    "default": os.environ.get("OIDC_CLIENT_SECRET"),
                },
            ]
        )

        if not (OIDC_URL_AUTHORIZE and OIDC_URL_TOKEN and OIDC_URL_USERINFO and OIDC_CLIENT_ID and OIDC_CLIENT_SECRET):
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["OIDC_NOT_CONFIGURED"],
                error_message="OIDC_NOT_CONFIGURED",
            )

        self.token_url = OIDC_URL_TOKEN
        self.userinfo_url = OIDC_URL_USERINFO

        client_id = OIDC_CLIENT_ID
        client_secret = OIDC_CLIENT_SECRET

        # Unlike the sibling providers (which hardcode the app callback and
        # leave their space callback endpoints unreachable), the redirect URI
        # is flow-specific so Spaces-initiated logins return to the space
        # callback. Both URIs must be registered with the IdP.
        callback_path = "/auth/spaces/oidc/callback/" if is_space else "/auth/oidc/callback/"
        redirect_uri = f"{'https' if request.is_secure() else 'http'}://{request.get_host()}{callback_path}"
        url_params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": self.scope,
            "state": state,
        }
        auth_url = f"{OIDC_URL_AUTHORIZE}?{urlencode(url_params)}"

        super().__init__(
            request,
            self.provider,
            client_id,
            self.scope,
            redirect_uri,
            auth_url,
            self.token_url,
            self.userinfo_url,
            client_secret,
            code,
            callback=callback,
        )

    def set_token_data(self):
        data = {
            "code": self.code,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "redirect_uri": self.redirect_uri,
            "grant_type": "authorization_code",
        }
        headers = {"Accept": "application/json"}
        token_response = self.get_user_token(data=data, headers=headers)
        super().set_token_data(
            {
                "access_token": token_response.get("access_token"),
                "refresh_token": token_response.get("refresh_token", None),
                "access_token_expired_at": (
                    datetime.now(tz=pytz.utc) + timedelta(seconds=token_response.get("expires_in"))
                    if token_response.get("expires_in")
                    else None
                ),
                "refresh_token_expired_at": (
                    datetime.fromtimestamp(token_response.get("refresh_token_expired_at"), tz=pytz.utc)
                    if token_response.get("refresh_token_expired_at")
                    else None
                ),
                "id_token": token_response.get("id_token", ""),
            }
        )

    def set_user_data(self):
        user_info_response = self.get_user_response()

        # Strict fail-closed verified-email check (GHSA-7j95-vh8g-f365):
        # linking is purely by email (Adapter.complete_login_or_signup), so an
        # unverified claim from a self-hosted/misconfigured IdP could
        # otherwise be used to take over an existing Plane account. Accept
        # only the literal boolean True — an absent claim, the string
        # "true", or any other truthy value is treated as unverified. No
        # escape hatch.
        if user_info_response.get("email_verified") is not True:
            raise AuthenticationException(
                error_code=AUTHENTICATION_ERROR_CODES["OAUTH_PROVIDER_UNVERIFIED_EMAIL"],
                error_message="OAUTH_PROVIDER_UNVERIFIED_EMAIL",
            )

        email = user_info_response.get("email")
        super().set_user_data(
            {
                "email": email,
                "user": {
                    "provider_id": user_info_response.get("sub"),
                    "email": email,
                    "avatar": user_info_response.get("picture"),
                    "first_name": user_info_response.get("given_name"),
                    "last_name": user_info_response.get("family_name"),
                    "is_password_autoset": True,
                },
            }
        )

"""
Signing in with multi-factor authentication: the password alone is not enough once MFA is on, and the second step
accepts an authenticator (TOTP) code or a single-use recovery code.
"""

from __future__ import annotations

import time

import pytest
from allauth.account.models import EmailAddress
from allauth.mfa.recovery_codes.internal.auth import RecoveryCodes
from allauth.mfa.totp.internal.auth import TOTP, format_hotp_value, generate_totp_secret, hotp_value
from django.contrib.auth import get_user_model
from django.test import Client

LOGIN = "/_allauth/browser/v1/auth/login"
MFA_AUTHENTICATE = "/_allauth/browser/v1/auth/2fa/authenticate"
SESSION = "/_allauth/browser/v1/auth/session"
EMAIL = "mfa-player@example.com"
PASSWORD = "S3cure-pass!x"
TOTP_PERIOD_SECONDS = 30

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def mfa_test_settings(settings):
    settings.CACHES = {
        "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
        "sessions": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    }
    # Accept the neighbouring 30-second window too, so a code generated just before a window ends still passes.
    settings.MFA_TOTP_TOLERANCE = 1


@pytest.fixture
def totp_secret():
    return generate_totp_secret()


@pytest.fixture
def mfa_user(totp_secret):
    user = get_user_model().objects.create_user(email=EMAIL, password=PASSWORD)
    EmailAddress.objects.create(user=user, email=EMAIL, verified=True, primary=True)
    TOTP.activate(user, totp_secret)
    return user


def current_totp_code(secret: str) -> str:
    return format_hotp_value(hotp_value(secret, int(time.time()) // TOTP_PERIOD_SECONDS))


def sign_in_with_password(client: Client):
    return client.post(LOGIN, {"email": EMAIL, "password": PASSWORD}, content_type="application/json")


def submit_code(client: Client, code: str):
    return client.post(MFA_AUTHENTICATE, {"code": code}, content_type="application/json")


def is_signed_in(client: Client) -> bool:
    return client.get(SESSION).status_code == 200


def test_password_alone_does_not_sign_in_a_user_with_mfa(mfa_user):
    client = Client()

    response = sign_in_with_password(client)

    assert response.status_code == 401
    flows = response.json()["data"]["flows"]
    assert any(flow["id"] == "mfa_authenticate" and flow.get("is_pending") for flow in flows)
    assert not is_signed_in(client)


def test_authenticator_code_completes_sign_in(mfa_user, totp_secret):
    client = Client()
    sign_in_with_password(client)

    response = submit_code(client, current_totp_code(totp_secret))

    assert response.status_code == 200
    assert response.json()["meta"]["is_authenticated"] is True
    assert is_signed_in(client)


def test_wrong_code_is_rejected(mfa_user, totp_secret):
    client = Client()
    sign_in_with_password(client)
    wrong_code = f"{(int(current_totp_code(totp_secret)) + 500_000) % 1_000_000:06d}"

    response = submit_code(client, wrong_code)

    assert response.status_code == 400
    assert not is_signed_in(client)


def test_code_without_a_password_step_is_rejected(mfa_user, totp_secret):
    client = Client()

    response = submit_code(client, current_totp_code(totp_secret))

    assert response.status_code == 401
    assert not is_signed_in(client)


def test_recovery_code_completes_sign_in_only_once(mfa_user):
    recovery_code = RecoveryCodes.activate(mfa_user).get_unused_codes()[0]

    first_client = Client()
    sign_in_with_password(first_client)
    assert submit_code(first_client, recovery_code).status_code == 200
    assert is_signed_in(first_client)

    second_client = Client()
    sign_in_with_password(second_client)
    assert submit_code(second_client, recovery_code).status_code == 400
    assert not is_signed_in(second_client)

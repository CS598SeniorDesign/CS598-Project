"""
Switching a feature flag off blocks the real endpoints behind it, and switching it on lets requests through.

core/tests.py covers FeatureFlagPermission itself on a stand-in view; these tests go through the project's URLs.
"""

from __future__ import annotations

import uuid

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

TASK_ID = str(uuid.uuid4())

# (flag, HTTP method, URL name, URL kwargs) for every endpoint a flag hides.
GATED_ENDPOINTS = [
    ("ANALYTICS", "get", "analytics-summary", {}),
    ("ANALYTICS", "get", "analytics-head-to-head", {"user_id": uuid.uuid4()}),
    ("ANALYTICS", "get", "analytics-group", {"group_id": 1}),
    ("ANALYTICS", "get", "analytics-tags", {}),
    ("RECOMMENDATIONS", "get", "recommendation-list", {}),
    ("RECOMMENDATIONS", "get", "recommendation-options", {}),
    ("RECOMMENDATIONS", "get", "recommendation-profile", {}),
    ("RECOMMENDATIONS", "get", "recommendation-feedback-list", {}),
    ("BGG_SYNC", "post", "library-item-sync", {}),
    ("BGG_SYNC", "get", "library-item-sync-status", {"task_id": TASK_ID}),
    ("BGG_SYNC", "post", "play-sync", {}),
    ("BGG_SYNC", "get", "play-sync-status", {"task_id": TASK_ID}),
]

# Endpoints that answer without 404 for a new user while their flag is on.
REACHABLE_WHEN_ENABLED = [
    ("ANALYTICS", "get", "analytics-summary"),
    ("RECOMMENDATIONS", "get", "recommendation-options"),
    ("BGG_SYNC", "post", "library-item-sync"),
    ("BGG_SYNC", "post", "play-sync"),
]

pytestmark = pytest.mark.django_db


def endpoint_id(endpoint) -> str:
    return f"{endpoint[0]}-{endpoint[2]}"


@pytest.fixture(autouse=True)
def local_memory_cache(settings):
    # The BGG sync endpoints are throttled, and throttling counts requests in the cache. Sessions use their own
    # "sessions" cache (SESSION_CACHE_ALIAS), so it has to be replaced too.
    settings.CACHES = {
        "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
        "sessions": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    }
    cache.clear()


@pytest.fixture
def player_client():
    user = get_user_model().objects.create_user(email="flags-player@example.com", password="S3cure-pass!x")
    client = APIClient()
    client.force_authenticate(user)
    return client


def switch_off(settings, flag_name: str) -> None:
    settings.FEATURE_FLAGS = {**settings.FEATURE_FLAGS, flag_name: False}


@pytest.mark.parametrize(
    "flag_name, method, url_name, kwargs", GATED_ENDPOINTS, ids=[endpoint_id(e) for e in GATED_ENDPOINTS]
)
def test_disabled_feature_blocks_signed_in_players(settings, player_client, flag_name, method, url_name, kwargs):
    switch_off(settings, flag_name)

    response = getattr(player_client, method)(reverse(url_name, kwargs=kwargs))

    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.parametrize(
    "flag_name, method, url_name, kwargs", GATED_ENDPOINTS, ids=[endpoint_id(e) for e in GATED_ENDPOINTS]
)
def test_disabled_feature_blocks_anonymous_visitors(settings, flag_name, method, url_name, kwargs):
    switch_off(settings, flag_name)

    response = getattr(APIClient(), method)(reverse(url_name, kwargs=kwargs))

    # 404 rather than 401/403, so a visitor cannot tell the endpoint exists.
    assert response.status_code == status.HTTP_404_NOT_FOUND


@pytest.mark.parametrize(
    "flag_name, method, url_name", REACHABLE_WHEN_ENABLED, ids=[endpoint_id(e) for e in REACHABLE_WHEN_ENABLED]
)
def test_enabled_feature_lets_requests_through(player_client, flag_name, method, url_name):
    response = getattr(player_client, method)(reverse(url_name))

    assert response.status_code != status.HTTP_404_NOT_FOUND


def test_disabling_bgg_sync_leaves_the_rest_of_the_library_available(settings, player_client):
    switch_off(settings, "BGG_SYNC")

    assert player_client.get(reverse("library-item-list")).status_code == status.HTTP_200_OK
    assert player_client.get(reverse("play-list")).status_code == status.HTTP_200_OK

"""
Each app's latest database changes can be undone and reapplied.

The test suite builds its schema straight from the models (``--nomigrations``), so each test first records every
migration as applied, then rolls one app back with the real migration files, checks the change is gone, and applies it
again. The latest catalog migration has its own test in ``catalog/tests.py``.

Recommendations is left to CI: undoing its latest migration drops and recreates the pgvector extension, which is safer
on CI's separate database than in the middle of the test session. CI's backend-lint job also undoes every app's
migrations all the way back to zero and reapplies them on a fully migrated database.
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor


@dataclass(frozen=True)
class RoundTrip:
    """One app's latest migration, and the table (or columns) it adds."""

    app: str
    undo_to: str
    latest: str
    table: str
    columns: tuple[str, ...] = ()


ROUND_TRIPS = [
    RoundTrip("users", "0002_create_groups", "0003_roleassignmentlog", "users_roleassignmentlog"),
    # Rolling back to 0003 undoes both 0004 branches and the merge that joins them.
    RoundTrip(
        "profiles",
        "0003_profile_avatar",
        "0006_merge_cover_image_and_player_tags",
        "profiles_playertag",
        ("assigned_at",),
    ),
    RoundTrip(
        "tracking",
        "0008_rating_score_range",
        "0009_library_item_wishlist_priority",
        "tracking_libraryitem",
        ("wishlist_priority",),
    ),
    RoundTrip("community", "0001_initial", "0002_weeple_chat", "community_directmessage"),
]


def has_latest_change(trip: RoundTrip) -> bool:
    """
    Report whether the database contains what the app's latest migration adds.

    :param trip: The migration being undone and reapplied.
    :type trip: core.test_migrations.RoundTrip
    :returns: True if the table exists and has every listed column.
    :rtype: bool
    """

    with connection.cursor() as cursor:
        if trip.table not in connection.introspection.table_names(cursor):
            return False
        columns = {column.name for column in connection.introspection.get_table_description(cursor, trip.table)}
    return set(trip.columns) <= columns


def record_every_migration_as_applied() -> None:
    """Tell Django that the schema built from the models matches every migration file."""

    executor = MigrationExecutor(connection)
    applied = executor.recorder.applied_migrations()
    for app_label, migration_name in executor.loader.graph.nodes:
        if (app_label, migration_name) not in applied:
            executor.recorder.record_applied(app_label, migration_name)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("trip", ROUND_TRIPS, ids=lambda trip: trip.app)
def test_latest_migration_can_be_undone_and_reapplied(trip, settings):
    # --nomigrations hides the migration files; an empty mapping brings them back for this test.
    settings.MIGRATION_MODULES = {}
    record_every_migration_as_applied()
    assert has_latest_change(trip)

    MigrationExecutor(connection).migrate([(trip.app, trip.undo_to)])
    assert not has_latest_change(trip)

    MigrationExecutor(connection).migrate([(trip.app, trip.latest)])
    assert has_latest_change(trip)

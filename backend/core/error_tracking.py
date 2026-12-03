"""
Sentry error tracking, set up from settings.py when SENTRY_DSN is set.

It lives here rather than inline in settings.py so the tests can run it: CI has no SENTRY_DSN, so without a test a
Sentry SDK upgrade that removes an option or import used here would only fail at production startup.
"""

from __future__ import annotations

import logging

# Stack-frame variables that hold an email and its recipients (users.tasks and Django's SMTP backend).
SCRUBBED_FIELDS = ["email_message", "email_messages", "message", "msg", "recipients", "from_email", "email"]


def sentry_options(*, dsn: str, environment: str, release: str | None, traces_sample_rate: float) -> dict:
    """
    Build the keyword arguments for ``sentry_sdk.init``.

    Unhandled exceptions, ERROR log lines, failed Celery tasks and missed Celery beat runs are reported. Events carry
    the request_id (see core.middleware) and only the user's ID: no emails, IP addresses, cookies or request bodies.

    :param dsn: The project's DSN.
    :param environment: Shown in Sentry, e.g. "production".
    :param release: The image's commit, so errors are tied to the deploy that caused them.
    :param traces_sample_rate: Share of requests traced for performance monitoring, 0 to 1.
    :returns: Options for ``sentry_sdk.init``.
    """
    from sentry_sdk.integrations.celery import CeleryIntegration
    from sentry_sdk.integrations.django import DjangoIntegration
    from sentry_sdk.integrations.logging import LoggingIntegration
    from sentry_sdk.scrubber import DEFAULT_DENYLIST, EventScrubber

    return {
        "dsn": dsn,
        "environment": environment,
        "release": release,
        "integrations": [
            DjangoIntegration(),
            # Reports each Celery beat schedule to Sentry Crons, which alerts when a scheduled task does not run.
            CeleryIntegration(monitor_beat_tasks=True),
            LoggingIntegration(level=logging.INFO, event_level=logging.ERROR),
        ],
        "traces_sample_rate": traces_sample_rate,
        "send_default_pii": False,
        "event_scrubber": EventScrubber(denylist=[*DEFAULT_DENYLIST, *SCRUBBED_FIELDS]),
    }


def init_sentry(**kwargs) -> None:
    """
    Start Sentry with :func:`sentry_options`.

    :param kwargs: Passed to :func:`sentry_options`.
    """
    import sentry_sdk

    sentry_sdk.init(**sentry_options(**kwargs))

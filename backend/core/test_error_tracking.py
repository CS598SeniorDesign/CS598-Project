"""
Tests for core.error_tracking.

CI has no SENTRY_DSN, so settings.py never starts Sentry there. These tests start it with a fake DSN and an in-memory
transport (nothing is sent over the network), so a Sentry SDK upgrade that breaks the setup fails here, not at
production startup.
"""

import sentry_sdk
from sentry_sdk.transport import Transport

from core.error_tracking import init_sentry


class RecordingTransport(Transport):
    """Keeps events in memory instead of sending them."""

    def __init__(self, options=None):
        super().__init__(options)
        self.events = []

    def capture_envelope(self, envelope):
        self.events.extend(item.payload.json for item in envelope.items if item.type == "event")


def start_sentry(transport):
    init_sentry(
        dsn="https://public@sentry.example.invalid/1",
        environment="test",
        release="sha-test",
        traces_sample_rate=0.0,
    )
    # init_sentry builds the production options; swap only the transport, so nothing leaves the process.
    sentry_sdk.get_client().transport = transport


def teardown_function():
    # Leave Sentry disabled for the other tests.
    sentry_sdk.init()


def test_init_sentry_accepts_the_production_options():
    transport = RecordingTransport()
    start_sentry(transport)

    client = sentry_sdk.get_client()
    assert client.is_active()
    assert client.options["environment"] == "test"
    assert client.options["release"] == "sha-test"
    assert client.options["send_default_pii"] is False


def test_email_variables_are_scrubbed_from_events():
    transport = RecordingTransport()
    start_sentry(transport)

    def send(email_message):
        raise RuntimeError("relay down")

    try:
        send({"to": ["player@example.com"], "subject": "Confirm"})
    except RuntimeError:
        sentry_sdk.capture_exception()
    sentry_sdk.flush()

    assert len(transport.events) == 1
    frames = transport.events[0]["exception"]["values"][0]["stacktrace"]["frames"]
    send_frame = next(frame for frame in frames if frame["function"] == "send")
    assert send_frame["vars"]["email_message"] == "[Filtered]"
    # Only the variables matter: the event's source context includes this file's own lines, address literal and all.
    assert "player@example.com" not in str([frame.get("vars") for frame in frames])

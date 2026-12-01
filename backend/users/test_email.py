import smtplib
from unittest.mock import patch

import pytest
from allauth.account.models import EmailAddress
from django.contrib.sites.models import Site
from django.core import mail
from django.core.mail import EmailMessage, EmailMultiAlternatives
from django.core.management import call_command
from django.test import Client, override_settings
from kombu.exceptions import OperationalError

from users.tasks import EMAIL_QUEUE, deserialize_message, queue_email, send_email, serialize_message

SIGNUP = "/_allauth/browser/v1/auth/signup"

TEST_CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
    "sessions": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}


def html_and_text_message():
    message = EmailMultiAlternatives(
        "Confirm", "Plain body", "QuestLog <noreply@questlog.test>", ["player@example.com"], headers={"X-Kind": "x"}
    )
    message.attach_alternative("<p>HTML body</p>", "text/html")
    return message


def test_serialized_message_round_trips():
    original = html_and_text_message()

    rebuilt = deserialize_message(serialize_message(original))

    assert rebuilt.subject == "Confirm"
    assert rebuilt.body == "Plain body"
    assert rebuilt.from_email == "QuestLog <noreply@questlog.test>"
    assert rebuilt.to == ["player@example.com"]
    assert rebuilt.extra_headers == {"X-Kind": "x"}
    assert [(content, mimetype) for content, mimetype in rebuilt.alternatives] == [("<p>HTML body</p>", "text/html")]


def test_html_only_message_keeps_its_content_type():
    original = EmailMessage("Confirm", "<p>HTML</p>", "noreply@questlog.test", ["player@example.com"])
    original.content_subtype = "html"

    assert deserialize_message(serialize_message(original)).content_subtype == "html"


def test_attachments_are_refused():
    message = EmailMessage("Confirm", "Body", "noreply@questlog.test", ["player@example.com"])
    message.attach("file.txt", "data", "text/plain")

    with pytest.raises(ValueError):
        serialize_message(message)


def test_task_sends_the_email():
    send_email.apply(args=[serialize_message(html_and_text_message()), "test"]).get()

    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["player@example.com"]


@patch("users.tasks._retry_delay", return_value=0)
def test_task_retries_temporary_failures(_delay):
    with patch("django.core.mail.EmailMessage.send", side_effect=[smtplib.SMTPServerDisconnected("gone"), 1]) as send:
        send_email.apply(args=[serialize_message(html_and_text_message()), "test"]).get()

    assert send.call_count == 2


@patch("users.tasks._retry_delay", return_value=0)
def test_task_does_not_retry_a_refused_recipient(_delay):
    refused = smtplib.SMTPRecipientsRefused({"player@example.com": (550, b"No such user")})
    with patch("django.core.mail.EmailMessage.send", side_effect=refused) as send:
        with pytest.raises(smtplib.SMTPRecipientsRefused):
            send_email.apply(args=[serialize_message(html_and_text_message()), "test"]).get()

    assert send.call_count == 1


@patch("users.tasks._retry_delay", return_value=0)
def test_task_gives_up_after_the_last_retry(_delay):
    with patch("django.core.mail.EmailMessage.send", side_effect=TimeoutError("slow")) as send:
        with pytest.raises(TimeoutError):
            send_email.apply(args=[serialize_message(html_and_text_message()), "test"]).get()

    assert send.call_count == send_email.max_retries + 1


@pytest.mark.django_db(transaction=True)
def test_queue_email_uses_the_email_queue():
    with patch.object(send_email, "apply_async") as apply_async:
        queue_email(html_and_text_message(), kind="test")

    apply_async.assert_called_once()
    assert apply_async.call_args.kwargs["queue"] == EMAIL_QUEUE
    assert mail.outbox == []


@pytest.mark.django_db(transaction=True)
def test_queue_email_sends_directly_when_the_broker_is_down():
    with patch.object(send_email, "apply_async", side_effect=OperationalError("no redis")):
        queue_email(html_and_text_message(), kind="test")

    assert len(mail.outbox) == 1


@pytest.mark.django_db(transaction=True)
@override_settings(CACHES=TEST_CACHES, EMAIL_SEND_ASYNC=True)
def test_signup_queues_the_verification_email():
    with patch.object(send_email, "apply_async") as apply_async:
        response = Client().post(
            SIGNUP, {"email": "new@example.com", "password": "S3cure-pass!x"}, content_type="application/json"
        )

    # Verification is mandatory, so sign-up stops at the "verify your email" step.
    assert response.status_code == 401
    apply_async.assert_called_once()
    email_message, kind = apply_async.call_args.kwargs["args"]
    assert email_message["to"] == ["new@example.com"]
    assert "/account/verify-email/" in email_message["body"]
    assert kind.startswith("account/email/email_confirmation")
    assert EmailAddress.objects.get(email="new@example.com").verified is False


@pytest.mark.django_db
@override_settings(CACHES=TEST_CACHES, EMAIL_SEND_ASYNC=False)
def test_signup_sends_directly_when_async_is_off():
    response = Client().post(
        SIGNUP, {"email": "new@example.com", "password": "S3cure-pass!x"}, content_type="application/json"
    )

    assert response.status_code == 401
    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["new@example.com"]


@pytest.mark.django_db
@override_settings(FRONTEND_URL="https://questlog.example.com", SITE_NAME="QuestLog")
def test_sync_site_sets_domain_and_name():
    call_command("sync_site")

    site = Site.objects.get(pk=1)
    assert (site.domain, site.name) == ("questlog.example.com", "QuestLog")

"""
Account email delivery: verification, password reset and other allauth emails, sent by a Celery worker.

Sending through an SMTP relay takes a second or more and fails now and then (timeouts, rate limits, a relay outage).
Doing it inside the sign-up request would make sign-up slow, and a relay hiccup would lose the email. Instead
``users.adapter.AccountAdapter`` renders each email during the request and calls ``queue_email``, and the ``send_email``
task delivers it, retrying with backoff. Tasks go to their own ``email`` queue (see ``CELERY_TASK_ROUTES``), which
production serves with a dedicated worker so emails are never stuck behind long recommender or BGG import tasks.

The rendered message (with the recipient's address) travels through Redis as a plain dict. Nothing here logs the
address, and Sentry scrubs the ``email_message`` argument (see ``SCRUBBED_FIELDS`` in core.error_tracking).
"""

from __future__ import annotations

import logging
import smtplib
from typing import Any

from celery import shared_task
from django.core.mail import EmailMessage, EmailMultiAlternatives
from django.db import transaction
from kombu.exceptions import OperationalError

logger = logging.getLogger(__name__)

EMAIL_QUEUE = "email"
# Retries 30 s, 1, 2, 4 and 8 minutes apart: about a quarter of an hour in all, well within the 3-day link lifetime.
EMAIL_MAX_RETRIES = 5
EMAIL_RETRY_BASE_SECONDS = 30
EMAIL_SOFT_TIME_LIMIT = 60

# The relay rejected the recipient or sender for good; sending again cannot succeed.
PERMANENT_SMTP_ERRORS = (smtplib.SMTPRecipientsRefused, smtplib.SMTPSenderRefused)


def serialize_message(message: EmailMessage) -> dict[str, Any]:
    """
    Turn an email into a JSON-serializable dict for the task queue.

    :param message: An email rendered by allauth (plain text, HTML, or plain text with an HTML alternative).
    :returns: Everything ``deserialize_message`` needs to rebuild it.
    :raises ValueError: If the email has attachments, which are not supported.
    """
    if message.attachments:
        raise ValueError("Queued emails cannot have attachments.")
    return {
        "subject": message.subject,
        "body": message.body,
        "from_email": message.from_email,
        "to": list(message.to),
        "cc": list(message.cc),
        "bcc": list(message.bcc),
        "reply_to": list(message.reply_to),
        "headers": dict(message.extra_headers),
        "content_subtype": message.content_subtype,
        "alternatives": [[alt.content, alt.mimetype] for alt in getattr(message, "alternatives", [])],
    }


def deserialize_message(data: dict[str, Any]) -> EmailMultiAlternatives:
    """
    Rebuild an email from ``serialize_message``'s output.

    :param data: The serialized email.
    :returns: The email, ready to send.
    """
    message = EmailMultiAlternatives(
        subject=data["subject"],
        body=data["body"],
        from_email=data["from_email"],
        to=data["to"],
        cc=data["cc"],
        bcc=data["bcc"],
        reply_to=data["reply_to"],
        headers=data["headers"],
    )
    message.content_subtype = data["content_subtype"]
    for content, mimetype in data["alternatives"]:
        message.attach_alternative(content, mimetype)
    return message


def queue_email(message: EmailMessage, kind: str) -> None:
    """
    Queue an email for the worker once the current transaction commits, so a rolled-back sign-up sends nothing.

    If the broker cannot be reached, the email is sent straight away instead, so a Redis outage does not stop people
    verifying their accounts.

    :param message: The rendered email.
    :param kind: What the email is, for logs (e.g. allauth's template prefix). Never the address.
    """
    email_message = serialize_message(message)

    def enqueue() -> None:
        try:
            send_email.apply_async(args=[email_message, kind], queue=EMAIL_QUEUE)
        except OperationalError:
            logger.warning(
                "Could not queue email; sending it directly", extra={"event": "email_queue_failed", "kind": kind}
            )
            message.send()

    transaction.on_commit(enqueue)


def _retry_delay(retries: int) -> int:
    return EMAIL_RETRY_BASE_SECONDS * 2**retries


@shared_task(
    bind=True,
    ignore_result=True,
    max_retries=EMAIL_MAX_RETRIES,
    soft_time_limit=EMAIL_SOFT_TIME_LIMIT,
    time_limit=EMAIL_SOFT_TIME_LIMIT + 30,
)
def send_email(self, email_message: dict[str, Any], kind: str = "") -> None:
    """
    Send a queued email through the default mailer (SMTP in production), retrying with backoff on temporary failures.

    :param email_message: The email, from ``serialize_message``.
    :param kind: What the email is, for logs.
    :raises smtplib.SMTPException: If the relay refused the email for good, or the last retry failed.
    """
    try:
        deserialize_message(email_message).send()
    except PERMANENT_SMTP_ERRORS:
        logger.error("Email rejected by the mail relay", extra={"event": "email_rejected", "kind": kind})
        raise
    except (smtplib.SMTPException, OSError) as error:
        if self.request.retries >= self.max_retries:
            logger.error("Email could not be sent", extra={"event": "email_failed", "kind": kind})
            raise
        logger.warning(
            "Email send failed; retrying",
            extra={"event": "email_retry", "kind": kind, "attempt": self.request.retries + 1},
        )
        raise self.retry(exc=error, countdown=_retry_delay(self.request.retries)) from error
    logger.info("Email sent", extra={"event": "email_sent", "kind": kind})

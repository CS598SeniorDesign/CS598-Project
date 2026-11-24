"""
allauth account adapter for QuestLog.

When ``EMAIL_SEND_ASYNC`` is on (the default whenever SMTP is configured, i.e. in production), account emails are
rendered during the request and handed to a Celery worker to send (see ``users.tasks``). Otherwise they are sent
directly, as allauth does by default, so in development the verification link appears in the backend's console log.
"""

from __future__ import annotations

from typing import Any

from allauth.account.adapter import DefaultAccountAdapter
from allauth.core import context as allauth_context
from django.conf import settings
from django.contrib.sites.shortcuts import get_current_site

from users.tasks import queue_email


class AccountAdapter(DefaultAccountAdapter):
    def send_mail(self, template_prefix: str, email: str, context: dict[str, Any]) -> None:
        """
        Render an account email and queue it for the email worker.

        :param template_prefix: The allauth template, e.g. ``account/email/email_confirmation_signup``.
        :param email: The recipient's address.
        :param context: Template context from allauth (activation URL, user, code, ...).
        """
        if not settings.EMAIL_SEND_ASYNC:
            super().send_mail(template_prefix, email, context)
            return

        request = allauth_context.request
        # Same context allauth's own send_mail builds.
        template_context = {"request": request, "email": email, "current_site": get_current_site(request), **context}
        message = self.render_mail(template_prefix, email, template_context)
        queue_email(message, kind=template_prefix)

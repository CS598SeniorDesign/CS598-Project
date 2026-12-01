from urllib.parse import urlparse

from django.conf import settings
from django.contrib.sites.models import Site
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    """
    Point the Django Site (SITE_ID) at this deployment: domain from FRONTEND_URL, name from SITE_NAME.

    allauth puts the site name in email subjects ("[QuestLog] Please Confirm Your Email Address") and the domain in
    email bodies, so a fresh database would otherwise send emails from "example.com". entrypoint.sh runs this after
    migrations on every start, so changing FRONTEND_URL or SITE_NAME and restarting is enough.
    """

    help = "Set the Site's domain and name from FRONTEND_URL and SITE_NAME."

    def handle(self, *args, **options):
        domain = urlparse(settings.FRONTEND_URL).netloc
        if not domain:
            raise CommandError(f"FRONTEND_URL must be an absolute URL, got {settings.FRONTEND_URL!r}.")

        site, created = Site.objects.update_or_create(
            pk=settings.SITE_ID, defaults={"domain": domain, "name": settings.SITE_NAME}
        )
        action = "Created" if created else "Updated"
        self.stdout.write(f"{action} site {site.pk}: {site.name} ({site.domain})")

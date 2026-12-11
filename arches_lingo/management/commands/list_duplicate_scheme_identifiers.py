"""Read-only report of scheme identifiers that more than one scheme uses,
ignoring case, so they can be fixed by hand before upgrading."""

from django.core.management.base import BaseCommand
from django.db.models import Count
from django.db.models.functions import Lower

from arches.app.models.models import ResourceIdentifier

from arches_lingo.const import IDENTIFIER_SOURCE, SCHEMES_GRAPH_ID


class Command(BaseCommand):
    help = "List scheme identifiers that more than one scheme uses, ignoring case."

    def handle(self, *args, **options):
        scheme_identifiers = ResourceIdentifier.objects.filter(
            source=IDENTIFIER_SOURCE, resourceid__graph_id=SCHEMES_GRAPH_ID
        )
        duplicated_identifiers = (
            scheme_identifiers.annotate(lowercase_identifier=Lower("identifier"))
            .values("lowercase_identifier")
            .annotate(scheme_count=Count("resourceid", distinct=True))
            .filter(scheme_count__gt=1)
            .values_list("lowercase_identifier", flat=True)
        )

        found_duplicate = False
        for lowercase_identifier in sorted(duplicated_identifiers):
            found_duplicate = True
            self.stdout.write(lowercase_identifier)
            for resource_identifier in scheme_identifiers.filter(
                identifier__iexact=lowercase_identifier
            ).order_by("resourceid_id"):
                scheme_id = resource_identifier.resourceid_id
                self.stdout.write(f"  {scheme_id}  {resource_identifier.identifier!r}")

        if not found_duplicate:
            self.stdout.write("No duplicate scheme identifiers.")

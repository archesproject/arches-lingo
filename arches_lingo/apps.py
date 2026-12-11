from django.apps import AppConfig
from django.core import checks
from django.db.models.signals import pre_save

from arches_lingo.checks import (
    check_reconciliation_is_rate_limited,
    check_reconciliation_public_server_address,
    check_reconciliation_rate_limit,
)


class ArchesLingoConfig(AppConfig):
    name = "arches_lingo"
    verbose_name = "Arches Lingo"
    is_arches_application = True

    def ready(self):
        checks.register(check_reconciliation_rate_limit)
        checks.register(check_reconciliation_is_rate_limited)
        checks.register(check_reconciliation_public_server_address)

        # Imported here because it loads models, which aren't ready at import time.
        from arches_lingo.utils.scheme_lifecycle_cascade import (
            refuse_lifecycle_change_without_celery,
        )

        # Resource is a proxy of ResourceInstance, and signals don't propagate
        # from a proxy to its concrete model.
        for resource_model_name in ("ResourceInstance", "Resource"):
            pre_save.connect(
                refuse_lifecycle_change_without_celery,
                sender=f"models.{resource_model_name}",
                dispatch_uid=f"lingo_scheme_lifecycle_needs_celery_{resource_model_name}",
            )

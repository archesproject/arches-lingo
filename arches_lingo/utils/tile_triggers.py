import logging
import threading
from contextlib import contextmanager

from django.db import connection, transaction
from django.utils.translation import gettext as _

from arches.app.etl_modules.save import disable_tile_triggers, log_event_details

logger = logging.getLogger(__name__)

# The key arches' arches_json_importer holds while it toggles the same
# triggers, so a Lingo load and an Arches JSON load never toggle them at once.
TILE_TRIGGER_LOCK_KEY = 8202514

_nesting = threading.local()


class TileTriggersBusyError(RuntimeError):
    def __init__(self):
        super().__init__(
            _(
                "Another import is writing tiles. Only one can run at a time. "
                "Try again when it finishes."
            )
        )


@contextmanager
def tile_triggers_disabled(loadid=None):
    """Turn the per-row tile triggers off for a bulk write, as save_to_tiles does.

    ALTER TABLE ... DISABLE TRIGGER locks `tiles` against every other write
    until the transaction that ran it ends. Outside a transaction each ALTER
    commits on its own, as it does in arches' save_to_tiles, so the lock is
    released straight away; the triggers are then off for every session until
    the write finishes, which is the trade-off core's bulk loads make. A caller
    that wraps a long transaction, such as the AAT pipeline, should enter this
    before its transaction for that reason.

    A block nested inside another changes nothing, so an import run by such a
    caller leaves the triggers to it.

    Only one block runs at a time, across all workers: a second raises
    TileTriggersBusyError instead of re-enabling the triggers under the first.
    The advisory lock that enforces this is released if the worker dies, and
    the next load turns the triggers back on.
    """
    nesting_depth = getattr(_nesting, "depth", 0)
    if nesting_depth:
        _nesting.depth = nesting_depth + 1
        try:
            yield
        finally:
            _nesting.depth = nesting_depth
        return

    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [TILE_TRIGGER_LOCK_KEY])
        if not cursor.fetchone()[0]:
            raise TileTriggersBusyError()
    _nesting.depth = 1
    try:
        with triggers_toggled_around(loadid):
            yield
    finally:
        _nesting.depth = 0
        release_tile_trigger_lock()


@contextmanager
def triggers_toggled_around(loadid):
    # Inside a caller's transaction the lock on `tiles` lasts as long as that
    # transaction whatever is done here, so the triggers are toggled within a
    # savepoint: a failed write rolls the trigger state back with it. Arches'
    # reenable_tile_triggers is not used, because its COMMIT would end the
    # caller's transaction partway through.
    if connection.in_atomic_block:
        with transaction.atomic():
            # Postgres refuses to alter the tiles table while deferred trigger
            # events and foreign key checks from earlier writes are pending.
            connection.check_constraints()
            with connection.cursor() as cursor:
                disable_tile_triggers(cursor, loadid)
            yield
            connection.check_constraints()
            enable_tile_triggers(loadid)
        return

    with connection.cursor() as cursor:
        disable_tile_triggers(cursor, loadid)
    try:
        yield
    finally:
        enable_tile_triggers(loadid)


def release_tile_trigger_lock():
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_unlock(%s)", [TILE_TRIGGER_LOCK_KEY])
    except Exception:
        logger.warning("Could not release the tile trigger advisory lock")


def enable_tile_triggers(loadid=None):
    with connection.cursor() as cursor:
        log_event_details(
            cursor, loadid, "done|Reenabling the triggers in the tile table..."
        )
        cursor.execute(
            """
            ALTER TABLE tiles ENABLE TRIGGER __arches_check_excess_tiles_trigger;
            ALTER TABLE tiles ENABLE TRIGGER __arches_trg_update_spatial_attributes;
            """
        )

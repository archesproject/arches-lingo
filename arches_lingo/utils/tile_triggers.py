from contextlib import contextmanager

from django.db import connection, transaction

from arches.app.etl_modules.save import disable_tile_triggers, log_event_details


@contextmanager
def tile_triggers_disabled(loadid=None):
    """Turn the per-row tile triggers off for a bulk write, as save_to_tiles does.

    ALTER TABLE ... DISABLE TRIGGER locks `tiles` against every other write
    until the transaction that ran it ends. Outside a transaction each ALTER
    commits on its own, as it does in arches' save_to_tiles, so the lock is
    released straight away; the triggers are then off for every session until
    the write finishes, which is the trade-off core's bulk loads make.

    Inside a caller's transaction, such as the AAT pipeline's, the lock lasts as
    long as that transaction whatever is done here, so the triggers are toggled
    within a savepoint instead: a failed write rolls the trigger state back with
    it. Arches' reenable_tile_triggers is not used, because its COMMIT would end
    the caller's transaction partway through.
    """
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

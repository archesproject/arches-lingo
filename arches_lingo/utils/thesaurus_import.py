from arches_lingo.etl_modules.migrate_to_lingo import LingoResourceImporter


def import_thesaurus_file(user, thesaurus_file, overwrite_option):
    """Run a SKOS file import through the Migrate to Lingo ETL module.

    Follows the Bulk Data Manager's start-then-write load event lifecycle,
    including its Celery thresholds. The importer is built without the request
    so only the file and overwrite option reach it, never CLI-only options such
    as import_identifiers.
    """
    importer = LingoResourceImporter(
        userid=user.id, overwrite_option=overwrite_option, mode="ui"
    )
    importer.start(request=None)
    importer.file = thesaurus_file
    import_result = importer.write(request=None)
    return {**import_result, "load_id": importer.loadid}

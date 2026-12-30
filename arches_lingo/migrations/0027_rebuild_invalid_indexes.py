from django.db import migrations

# Every index the earlier migrations create with CONCURRENTLY IF NOT EXISTS. A
# build that fails leaves an invalid index behind, which PostgreSQL never uses
# and IF NOT EXISTS then skips. A REINDEX CONCURRENTLY that fails leaves one too,
# named after the index with a _ccnew or _ccold suffix.
CONCURRENTLY_BUILT_INDEXES = [
    "tiles_label_content_trgm",
    "tiles_broader_concept_gin",
    "tiles_label_obj_used_gin",
    "tiles_label_actor_gin",
    "tiles_statement_obj_used_gin",
    "tiles_statement_actor_gin",
    "tiles_digital_object_name_trgm",
    "tiles_digital_object_statement_trgm",
    "tiles_uri_content_btree",
    "tiles_part_of_scheme_covering",
    "tiles_part_of_scheme_gin",
    "tiles_unaccented_label_content_trgm",
]


def rebuild_invalid_indexes(apps, schema_editor):
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT index_class.relname
              FROM pg_index
              JOIN pg_class index_class ON index_class.oid = pg_index.indexrelid
             WHERE NOT pg_index.indisvalid
               AND pg_index.indrelid = 'tiles'::regclass
               AND regexp_replace(
                       index_class.relname, '_cc(new|old)[0-9]*$', ''
                   ) = ANY(%s)
            """,
            [CONCURRENTLY_BUILT_INDEXES],
        )
        for (index_name,) in cursor.fetchall():
            quoted_index_name = schema_editor.quote_name(index_name)
            if index_name in CONCURRENTLY_BUILT_INDEXES:
                cursor.execute(f"REINDEX INDEX CONCURRENTLY {quoted_index_name}")
            else:
                cursor.execute(f"DROP INDEX CONCURRENTLY {quoted_index_name}")


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("arches_lingo", "0026_register_etl_modules"),
    ]

    operations = [
        migrations.RunPython(rebuild_invalid_indexes, migrations.RunPython.noop),
    ]

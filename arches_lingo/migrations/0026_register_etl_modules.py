from django.contrib.auth.management import create_permissions
from django.db import migrations

# Copies of the `details` in etl_modules/migrate_to_lingo.py and
# etl_modules/lingo_resource_exporter.py as of this migration. Arches only
# registers the ETL modules of the project itself, so an install that adds
# Lingo to a host project would otherwise never get these rows.
LINGO_ETL_MODULES = [
    {
        "etlmoduleid": "11cad3ca-e155-44b1-9910-c50b3def47f6",
        "name": "Migrate to Lingo",
        "description": "Migrate schemes and concepts from the RDM to Arches Lingo",
        "etl_type": "import",
        "component": "views/components/etl_modules/migrate-to-lingo",
        "componentname": "migrate-to-lingo",
        "modulename": "migrate_to_lingo.py",
        "classname": "LingoResourceImporter",
        "config": {"bgColor": "#ffa564", "circleColor": "#ffd2b1", "show": True},
        "icon": "fa fa-usb",
        "slug": "migrate-to-lingo",
        "helpsortorder": 6,
        "helptemplate": "migrate-to-lingo-help",
    },
    {
        "etlmoduleid": "4302e334-33ed-4e85-99f2-fdac7c7c32fa",
        "name": "Lingo Thesaurus Exporter",
        "description": "Export Arches Lingo schemes and concepts to a linked data file",
        "etl_type": "export",
        "component": "views/components/etl_modules/export-lingo-resources",
        "componentname": "export-lingo-resources",
        "modulename": "lingo_resource_exporter.py",
        "classname": "LingoResourceExporter",
        "config": {"bgColor": "#ffa564", "circleColor": "#ffd2b1", "show": True},
        "icon": "fa fa-usb",
        "slug": "export-lingo-resources",
        "helpsortorder": 0,
        "helptemplate": "export-lingo-resources-help",
    },
]

GRANT_LINGO_EDITOR_VIEW_PERMISSION = """
    INSERT INTO guardian_groupobjectpermission
        (object_pk, content_type_id, group_id, permission_id)
    SELECT etl_modules.etlmoduleid::text, auth_permission.content_type_id,
           auth_group.id, auth_permission.id
      FROM etl_modules
      JOIN auth_permission ON auth_permission.codename = 'view_etlmodule'
      JOIN django_content_type
        ON django_content_type.id = auth_permission.content_type_id
       AND django_content_type.app_label = 'models'
       AND django_content_type.model = 'etlmodule'
      JOIN auth_group ON auth_group.name = 'Lingo Editor'
     WHERE etl_modules.slug IN ('migrate-to-lingo', 'export-lingo-resources')
       AND NOT EXISTS (
           SELECT 1
             FROM guardian_groupobjectpermission existing_permission
            WHERE existing_permission.object_pk = etl_modules.etlmoduleid::text
              AND existing_permission.group_id = auth_group.id
              AND existing_permission.permission_id = auth_permission.id
       );
"""


def register_lingo_etl_modules(apps, schema_editor):
    ETLModule = apps.get_model("models", "ETLModule")
    for module_details in LINGO_ETL_MODULES:
        ETLModule.objects.update_or_create(
            etlmoduleid=module_details["etlmoduleid"],
            defaults={
                field: value
                for field, value in module_details.items()
                if field != "etlmoduleid"
            },
        )


def grant_lingo_editor_view_permission(apps, schema_editor):
    """Grant what migration 0007 meant to: it ran before the modules existed.

    Django creates model permissions in post_migrate, after every migration,
    so on a new database view_etlmodule has to be created here first.
    """
    models_app_config = apps.get_app_config("models")
    original_models_module = getattr(models_app_config, "models_module", None)
    # create_permissions skips an app config without a models module, which
    # every app config of the historical app registry lacks.
    models_app_config.models_module = original_models_module or True
    try:
        create_permissions(models_app_config, apps=apps, verbosity=0)
    finally:
        models_app_config.models_module = original_models_module
    schema_editor.execute(GRANT_LINGO_EDITOR_VIEW_PERMISSION)


class Migration(migrations.Migration):

    dependencies = [
        ("arches_lingo", "0025_remove_empty_node_default_values"),
    ]

    operations = [
        migrations.RunPython(register_lingo_etl_modules, migrations.RunPython.noop),
        migrations.RunPython(
            grant_lingo_editor_view_permission, migrations.RunPython.noop
        ),
    ]

import json
from itertools import batched

from django.db import migrations

# Arches 8.2 copies widget default values to nodes, including the blank ones Lingo's
# graphs kept on their widgets. The package graphs no longer have them, so this
# brings upgraded installs in line. A blank date default also fails graph
# validation, which stops the Concept and Scheme graphs from being saved.
# The reverse is a no-op: restoring blank defaults would serve no purpose.
LINGO_GRAPH_IDS = [
    "936a15f7-8873-11ee-8c66-2364610b9df3",  # Person
    "f6e89030-b4b4-11ea-84f7-3af9d3b32b71",  # Place
    "20ea7ad3-4965-11ed-bebb-bf1b0a06275c",  # Period (system)
    "06903e8f-1a65-11ee-8f04-cd21e680a247",  # place_system
    "bf73e576-4888-11ee-8a8d-11afefc4bff7",  # Concept
    "56788995-423b-11ee-8a8d-11afefc4bff7",  # Scheme
    "ce57ee93-1f08-11ee-9071-214dbb482912",  # Digital Object (system)
    "d6774bfc-b4b4-11ea-84f7-3af9d3b32b71",  # Group (system)
    "9ffb6fcc-b4b4-11ea-84f7-3af9d3b32b71",  # Person (system)
    "6dad61aa-b4b5-11ea-84f7-3af9d3b32b71",  # Textual Work (system)
]

PUBLISHED_GRAPH_BATCH_SIZE = 25


def is_empty_default_value(default_value):
    if default_value in ("", [], {}, None):
        return True
    if isinstance(default_value, dict):
        return all(
            isinstance(localized_value, dict)
            and localized_value.get("value") in ("", None)
            for localized_value in default_value.values()
        )
    return False


def remove_empty_default_value(node_config):
    if node_config and "defaultValue" in node_config:
        if is_empty_default_value(node_config["defaultValue"]):
            del node_config["defaultValue"]
            return True
    return False


def remove_empty_node_default_values(apps, schema_editor):
    PublishedGraph = apps.get_model("models", "PublishedGraph")

    # Raw SQL because Node.config is an I18n_JSONField, which hides the stored JSON.
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT nodeid, config->'defaultValue' FROM nodes
            WHERE graphid = ANY(%s::uuid[]) AND config ? 'defaultValue'
            """,
            [LINGO_GRAPH_IDS],
        )
        empty_default_nodeids = [
            nodeid
            for nodeid, default_value_json in cursor.fetchall()
            if is_empty_default_value(json.loads(default_value_json))
        ]
        cursor.execute(
            """
            UPDATE nodes SET config = config - 'defaultValue'
            WHERE nodeid = ANY(%s::uuid[])
            """,
            [empty_default_nodeids],
        )

    published_graphs = (
        PublishedGraph.objects.filter(publication__graph_id__in=LINGO_GRAPH_IDS)
        .exclude(serialized_graph__isnull=True)
        .iterator(chunk_size=PUBLISHED_GRAPH_BATCH_SIZE)
    )
    for published_graph_batch in batched(published_graphs, PUBLISHED_GRAPH_BATCH_SIZE):
        published_graphs_to_update = []
        for published_graph in published_graph_batch:
            changed = False
            for node in published_graph.serialized_graph.get("nodes", []):
                changed |= remove_empty_default_value(node.get("config"))
            if changed:
                published_graphs_to_update.append(published_graph)
        PublishedGraph.objects.bulk_update(
            published_graphs_to_update, ["serialized_graph"]
        )


class Migration(migrations.Migration):

    dependencies = [
        ("arches_lingo", "0024_add_lingo_exporter_group"),
        ("models", "8_2_0_migrations"),
    ]

    operations = [
        migrations.RunPython(
            remove_empty_node_default_values, migrations.RunPython.noop
        ),
    ]

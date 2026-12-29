import copy
import filetype
import functools
import json
import logging
import os
import re
import uuid
from datetime import datetime
from http import HTTPStatus
from collections import defaultdict

from django.core.files.storage import default_storage
from django.db import connection, transaction
from django.db.models import FilteredRelation, OuterRef, Prefetch, Q, Subquery
from django.db.models.expressions import RawSQL
from django.db.models.functions import Coalesce
from django.utils.decorators import method_decorator
from django.utils.translation import gettext as _

from arches.app.etl_modules.save import save_to_tiles
from arches.app.etl_modules.decorators import load_data_async
from arches.app.etl_modules.base_import_module import (
    BaseImportModule,
    FileValidationError,
)
from arches.app.models import models
from arches.app.models.models import LoadStaging, NodeGroup, LoadEvent
from arches.app.models.concept import Concept
from arches.app.models.system_settings import settings
from arches.app.tasks import notify_completion
from arches.app.utils.decorators import user_created_transaction_match
import arches.app.utils.task_management as task_management

import arches_lingo.tasks as tasks
import arches_lingo.const as const
from arches_lingo.models import ConceptIdentifierCounter, SchemeURITemplate
from arches_lingo.utils.concept_lifecycle import DRAFT_STATE_ID, PUBLISHED_STATE_ID
from arches_lingo.utils.aat.deferred_indexing import (
    index_resources,
    recalculate_descriptors_for_resources,
    save_to_tiles_without_indexing,
)
from arches_lingo.utils.aat.direct_tile_load import (
    TileValidationError,
    build_tiledata,
    load_resources_and_tiles,
    tiledata_for_copy,
)
from arches_lingo.utils.aat.progress import report_elapsed
from arches_lingo.utils.celery_thresholds import (
    CONCEPT_COUNT_THRESHOLD_SETTING,
    IMPORT_BYTE_SIZE_LIMIT_SETTING,
    celery_unavailable_message,
    get_celery_concept_count_threshold,
    get_import_celery_byte_size_limit,
)
from arches_lingo.utils.import_reversal import reverse_load_restoring_replaced_tiles
from arches_lingo.utils.skos_reimport import (
    ReimportBlockedError,
    TileReplacementPlan,
    delete_replaced_tiles,
    fail_load_reusing_another_resources_legacy_ids,
    keep_existing_tiles_matching,
    keep_existing_tiles_matching_staged_tiles,
    normalize_overwrite_option,
    prepare_resources_for_reimport,
    save_to_tiles_replacing_skos_sourced_tiles,
)
from arches_lingo.utils.tile_triggers import tile_triggers_disabled

logger = logging.getLogger(__name__)

REFERENCE_DATATYPE = "reference"

details = {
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
}

# Number of concepts to process per bulk_create batch in populate_staging_table.
# Larger batches reduce the number of DB round-trips: 2 000 concepts × ~8 tiles
# = ~16 000 rows per INSERT, which PostgreSQL handles comfortably while keeping
# the connection active throughout the loop.
STAGING_BATCH_CONCEPT_COUNT = 2000

# Maps the file extensions accepted by the thesaurus import onto the rdflib
# parser name for that serialization. Doubles as the allowlist of importable
# extensions. Note that ".rdf" here means RDF/XML SKOS, which is a different
# serialization than the Arches-ontology RDF produced by the "rdf" export format.
RDFLIB_FORMAT_BY_FILE_EXTENSION = {
    ".xml": "xml",
    ".rdf": "xml",
    ".ttl": "turtle",
    ".nt": "nt",
}
URL_REGEX = re.compile(
    r"https?:\/\/(www\.)?[-a-zA-Z0-9@:%._\+~#=]{1,256}\.[a-zA-Z0-9()]{1,6}\b([-a-zA-Z0-9()@:%_\+.~#?&//=]*)"
)

ONTOLOGY_PROPERTY_BY_NODE_ALIAS = {
    "top_concept_of": const.TOP_CONCEPT_OF_ONTOLOGY_PROPERTY,
    "part_of_scheme": const.PART_OF_SCHEME_ONTOLOGY_PROPERTY,
    "classification_status_ascribed_classification": const.CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_ONTOLOGY_PROPERTY,
    "relation_status_ascribed_comparate": const.RELATION_STATUS_ASCRIBED_COMPARATE_ONTOLOGY_PROPERTY,
}


class LingoResourceImporter(BaseImportModule):
    def __init__(self, request=None, loadid=None, userid=None, **kwargs):
        if request:
            moduleid = request.POST.get("module")
            loadid = request.POST.get("load_id") or request.POST.get("loadid")
            userid = request.user.id if userid is None else userid
        else:
            moduleid = kwargs.get("moduleid", None)
        if moduleid is None:
            moduleid = models.ETLModule.objects.get(slug="migrate-to-lingo").pk
        super().__init__(
            request=request,
            userid=userid,
            moduleid=moduleid,
        )
        if loadid is None and self.loadid is None:
            # Mints a loadid if one was not minted by frontend
            loadid = str(uuid.uuid4())
        self.loadid = loadid
        self.load_event = None
        self.mode = kwargs.get("mode", "cli")
        self.temp_file_path = kwargs.get("temp_file_path", None)
        self.file = None
        # Set when the import is driven by an uploaded file; the async path
        # receives it back as a kwarg because the file is read in the worker.
        self.rdf_format = kwargs.get("rdf_format", "xml")
        self.scheme_conceptid = (
            request.POST.get("scheme")
            if request
            else kwargs.get("scheme_conceptid", None)
        )
        # Only the command line sets this: it publishes the resources the
        # load creates, which is not for every user who can run an import.
        self.import_identifiers = (
            False if request else kwargs.get("import_identifiers", False)
        )
        self.namespace_template = (
            request.POST.get("namespace_template", "")
            if request
            else kwargs.get("namespace_template", "")
        )
        self.overwrite_option = normalize_overwrite_option(
            request.POST.get("overwrite_option")
            if request
            else kwargs.get("overwrite_option")
        )
        self.tile_replacement_plan = TileReplacementPlan()
        self.imported_scheme_id = None
        # See utils.skos.load_pinned_resource_ids. A Celery worker receives the
        # ids as text, and the import compares them as UUIDs.
        pinned_resource_ids = (
            {} if request else kwargs.get("pinned_resource_ids", None) or {}
        )
        self.pinned_resource_ids = {
            subject_uri: uuid.UUID(str(resource_id))
            for subject_uri, resource_id in pinned_resource_ids.items()
        }
        # Empty keeps the default published/editing behaviour.
        self.lifecycle_state_id = (
            "" if request else kwargs.get("lifecycle_state_id", "") or ""
        )

        self.skip_indexing = False if request else kwargs.get("skip_indexing", False)
        # Off for the ETL user interface, which relies on load_staging to
        # report per-row load errors back to the user.
        self.bypass_staging = False if request else kwargs.get("bypass_staging", False)
        self.language_lookup = {
            lang.code: lang.name for lang in models.Language.objects.all()
        }
        self.blank_tile_lookup = {}
        # Set by a SKOS import; see utils.skos_import_report.
        self.import_report = None
        self._prepared_value_cache = {}
        # Progress and timing messages. A management command replaces this with
        # its own stdout; the ETL user interface and celery paths have nowhere
        # to print to, so the log is where the messages belong.
        self.log = logger.info

    def reverse_load(self, loadid):
        reverse_load_restoring_replaced_tiles(loadid)

    # Arches' reverse() hands the work to its own task, which runs the base
    # module's reverse_load rather than this one.
    @method_decorator(user_created_transaction_match, name="dispatch")
    def reverse(self, request, **kwargs):
        loadid = self.loadid or request.POST.get("loadid")
        try:
            if task_management.check_if_celery_available():
                tasks.reverse_lingo_load_task.apply_async([loadid, self.userid])
            else:
                self.reverse_load(loadid)
        except Exception as error:
            logger.exception(error)
            return {
                "success": False,
                "data": {"title": _("Import not undone"), "message": str(error)},
            }
        return {"success": True, "data": ""}

    def get_schemes(self, request):
        schemes = (
            models.Concept.objects.filter(nodetype="ConceptScheme")
            .annotate(
                prefLabel=Coalesce(
                    Subquery(
                        models.Value.objects.filter(
                            valuetype_id="prefLabel",
                            concept_id=OuterRef("pk"),
                            language_id=settings.LANGUAGE_CODE,
                        ).values("value")[:1]
                    ),
                    Subquery(
                        models.Value.objects.filter(
                            valuetype_id="prefLabel",
                            concept_id=OuterRef("pk"),
                        )
                        .order_by("language_id")
                        .values("value")[:1]
                    ),
                )
            )
            .order_by("prefLabel")
        )
        schemes_json = list(schemes.values("conceptid", "prefLabel"))
        return {"success": True, "data": schemes_json}

    def extract_schemes_and_concepts_from_rdm(self, cursor, scheme_conceptid):
        schemes = self.extract_schemes_from_rdm_tables(scheme_conceptid)

        # Prefetch concept hierarchy to avoid building it multiple times
        concept_hierarchy, concepts_to_migrate = self.build_concept_hierarchy(
            cursor, self.scheme_conceptid
        )
        concepts = self.extract_concepts_from_rdm_tables(concepts_to_migrate)

        return schemes, concepts, concepts_to_migrate, concept_hierarchy

    def extract_schemes_from_rdm_tables(self, scheme_conceptid):
        schemes = []
        for concept in models.Concept.objects.filter(
            pk=scheme_conceptid
        ).prefetch_related(
            Prefetch("value_set", queryset=models.Value.objects.order_by("value"))
        ):
            scheme_to_load = {"type": "Scheme", "tile_data": []}
            for value in concept.value_set.all():
                scheme_to_load["resourceinstanceid"] = (
                    concept.pk
                )  # use old conceptid as new resourceinstanceid

                if (
                    value.valuetype_id == "identifier"
                    and str(concept.pk) in value.value
                ):
                    # Schemes with an auto-generated identifier should be marked as draft and not have their identifier treated as a URI
                    continue

                mock_tile = self.create_mock_tile_from_value(
                    value,
                    isScheme=True,
                    import_identifiers=self.import_identifiers,
                    lang_lookup=self.language_lookup,
                )
                if isinstance(mock_tile, list):
                    scheme_to_load["tile_data"].extend(mock_tile)
                elif mock_tile:
                    scheme_to_load["tile_data"].append(mock_tile)
            schemes.append(scheme_to_load)
        return schemes

    def extract_concepts_from_rdm_tables(self, concepts_to_migrate):
        concepts = []
        concepts_qs = models.Concept.objects.filter(
            nodetype="Concept", pk__in=concepts_to_migrate
        ).prefetch_related(
            Prefetch("value_set", queryset=models.Value.objects.order_by("value"))
        )
        for concept in concepts_qs:
            type_tile = {"type": {"type": "concept", "type_metatype": "classification"}}
            concept_to_load = {"type": "Concept", "tile_data": [type_tile]}
            for value in concept.value_set.all():
                concept_to_load["resourceinstanceid"] = (
                    concept.pk
                )  # use old conceptid as new resourceinstanceid

                if (
                    value.valuetype_id == "identifier"
                    and str(concept.pk) in value.value
                ):
                    # Concepts with an auto-generated identifier should be marked as draft and not have their identifier treated as a URI
                    continue

                mock_tile = self.create_mock_tile_from_value(
                    value,
                    import_identifiers=self.import_identifiers,
                    lang_lookup=self.language_lookup,
                )
                if isinstance(mock_tile, list):
                    concept_to_load["tile_data"].extend(mock_tile)
                elif mock_tile:
                    concept_to_load["tile_data"].append(mock_tile)

            concepts.append(concept_to_load)

        # Extract matched concept relationships
        mapping_types = models.DRelationType.objects.filter(
            category="Mapping Properties"
        ).values("relationtype")

        relations_for_matched_concepts = (
            models.Relation.objects.annotate(
                identifier_value=FilteredRelation(
                    "conceptto",
                    condition=Q(conceptto__values__valuetype="identifier"),
                )
            )
            .filter(
                relationtype__in=mapping_types,
            )
            .annotate(
                uri=Subquery(
                    models.Value.objects.filter(
                        concept_id=OuterRef("conceptto_id"),
                        valuetype_id="identifier",
                    ).values("value")[:1]
                )
            )
        )
        for relation in relations_for_matched_concepts:
            mock_tile = self.create_mock_tile_from_value(
                {"value": relation.uri, "valuetype_id": relation.relationtype_id},
            )
            if mock_tile:
                for concept in concepts:
                    if concept["resourceinstanceid"] == relation.conceptfrom_id:
                        concept["tile_data"].append(mock_tile)
                        break

        return concepts

    @staticmethod
    def create_mock_tile_from_value(
        value, isScheme=False, import_identifiers=False, lang_lookup=None
    ):
        # The language datatype resolves a value against both code and name and
        # takes the first match, so a name shared by several codes is ambiguous:
        # "Arabic" names both `ar` and `ar-Latn`, and AAT uses many such
        # romanised variants. Codes are unique, so the code is what gets passed.
        if isinstance(value, models.Value):
            value = {
                "value": value.value,
                "valuetype_id": value.valuetype_id,
                "language": value.language.code,
            }
        # Values coming from SKOS import are dicts
        elif isinstance(value, dict):
            language_id = value.get("language_id")
            # Relation-derived values (matched concepts) carry no language_id
            # and don't need one: they never read value["language"].
            if language_id is not None:
                language = lang_lookup.get(language_id) if lang_lookup else None
                if isinstance(language, models.Language):
                    value["language"] = language.code
                else:
                    # `language_id` is already the code; the lookup only confirms
                    # that a Language row exists for it.
                    value["language"] = language_id
        value_type_id = value["valuetype_id"]
        if value_type_id == "title":
            value_type_id = "prefLabel"
        mock_tile = {}
        if value_type_id in set(["prefLabel", "altLabel", "hiddenLabel", "title"]):
            mock_tile["appellative_status_ascribed_name_content"] = value["value"]
            mock_tile["appellative_status_ascribed_name_language"] = value["language"]
            mock_tile["appellative_status_ascribed_relation"] = value_type_id
            return {"appellative_status": mock_tile}
        elif value_type_id == "identifier":
            identifier_value = value["value"]
            if import_identifiers and URL_REGEX.match(identifier_value):
                return [
                    {
                        "uri": {
                            "uri_content": identifier_value,
                            "uri_type": value_type_id,
                        }
                    },
                    {
                        "identifier": {
                            "identifier_content": identifier_value.rstrip("/").split(
                                "/"
                            )[-1],
                            "identifier_type": value_type_id,
                        }
                    },
                ]
            elif import_identifiers:
                mock_tile["identifier_content"] = identifier_value
                mock_tile["identifier_type"] = value_type_id
                return {"identifier": mock_tile}
            elif not isScheme:
                mock_tile["match_status_ascribed_comparate"] = identifier_value
                mock_tile["match_status_ascribed_relation"] = "exactMatch"
                return {"match_status": mock_tile}
        elif value_type_id in set(
            [
                "note",
                "changeNote",
                "definition",
                "description",
                "editorialNote",
                "example",
                "historyNote",
                "scopeNote",
            ]
        ):
            mock_tile["statement_content"] = value["value"]
            mock_tile["statement_type"] = value_type_id
            mock_tile["statement_language"] = value["language"]
            return {"statement": mock_tile}
        elif value_type_id in set(
            [
                "broadMatch",
                "closeMatch",
                "exactMatch",
                "inverseOf",
                "mappingRelation",
                "narrowMatch",
                "relatedMatch",
            ]
        ):
            mock_tile["match_status_ascribed_comparate"] = value["value"]
            mock_tile["match_status_ascribed_relation"] = value_type_id
            return {"match_status": mock_tile}
        pass

    @staticmethod
    def create_mock_tile_from_relationship(relationship):
        node_alias = relationship["node_alias"]
        mock_tile = {
            node_alias: {
                "resourceId": str(relationship["resourceId"]),
                "relationship": ONTOLOGY_PROPERTY_BY_NODE_ALIAS.get(node_alias, ""),
                "resourceXresourceId": "",
                "inverseRelationship": "",
            }
        }
        return {relationship["nodegroup_alias"]: mock_tile}

    def _initial_lifecycle_state_id(self, graph_id):
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT state.id
                  FROM resource_instance_lifecycle_states state
                  JOIN graphs graph
                    ON graph.resource_instance_lifecycle_id
                       = state.resource_instance_lifecycle_id
                 WHERE graph.graphid = %s AND state.is_initial_state
                 LIMIT 1
                """,
                [graph_id],
            )
            row = cursor.fetchone()
        return row[0] if row else None

    def load_directly(self, cursor, resources_to_load, nodegroup_lookup, node_lookup):
        """Build resources and tiles in memory and write them without staging.

        Produces the rows the staging function would have produced, having
        first validated every value, so a bad value stops the load before
        anything is written rather than being recorded afterwards as a load
        error against data already in the database.
        """
        if not resources_to_load:
            return {"resources": 0, "tiles": 0}

        graph_id = (
            const.SCHEMES_GRAPH_ID
            if resources_to_load[0].get("type") == "Scheme"
            else const.CONCEPTS_GRAPH_ID
        )
        lifecycle_state_id = self._initial_lifecycle_state_id(graph_id)

        resource_rows = []
        tiles_to_write = []
        validation_errors = []
        sortorder_counter = defaultdict(lambda: defaultdict(int))

        for resource_to_load in resources_to_load:
            resource_id = resource_to_load["resourceinstanceid"]
            resource_rows.append(
                (
                    str(resource_id),
                    graph_id,
                    resource_to_load.get("legacyid") or str(resource_id),
                    str(lifecycle_state_id),
                )
            )

            for mock_tile in resource_to_load["tile_data"]:
                nodegroup_alias = next(iter(mock_tile.keys()), None)
                nodegroup_id = node_lookup[nodegroup_alias]["nodeid"]
                tile_value, passes_validation = self.create_tile_value(
                    cursor, mock_tile, nodegroup_alias, nodegroup_lookup, node_lookup
                )
                if not passes_validation:
                    validation_errors.append(
                        {
                            "nodeid": nodegroup_id,
                            "message": (
                                f"invalid value on {nodegroup_alias} for "
                                f"resource {resource_id}"
                            ),
                        }
                    )
                    continue

                sortorder = sortorder_counter[resource_id][nodegroup_id]
                sortorder_counter[resource_id][nodegroup_id] += 1
                tiles_to_write.append(
                    (
                        uuid.uuid4(),
                        resource_id,
                        nodegroup_id,
                        sortorder,
                        build_tiledata(tile_value),
                    )
                )

        if validation_errors:
            raise TileValidationError(validation_errors)

        loaded_resource_ids = [
            resource_to_load["resourceinstanceid"]
            for resource_to_load in resources_to_load
        ]
        repeated_tile_ids = self._keep_existing_tiles_matching(
            tiles_to_write, loaded_resource_ids
        )
        delete_replaced_tiles(self.tile_replacement_plan, loaded_resource_ids)
        tile_rows = [
            (
                str(tile_id),
                str(resource_id),
                nodegroup_id,
                sortorder,
                tiledata_for_copy(tiledata),
            )
            for tile_id, resource_id, nodegroup_id, sortorder, tiledata in (
                tiles_to_write
            )
            if tile_id not in repeated_tile_ids
        ]
        return load_resources_and_tiles(resource_rows, tile_rows, log=self.log)

    def _keep_existing_tiles_matching(self, tiles_to_write, loaded_resource_ids):
        replaced_resource_ids = self.tile_replacement_plan.replaced_resource_ids
        if not replaced_resource_ids.intersection(loaded_resource_ids):
            return set()
        return keep_existing_tiles_matching(
            [
                (tile_id, resource_id, nodegroup_id, tiledata)
                for tile_id, resource_id, nodegroup_id, _sortorder, tiledata in (
                    tiles_to_write
                )
                if resource_id in replaced_resource_ids
            ],
            self.tile_replacement_plan,
        )

    def populate_staging_table(
        self, cursor, concepts_to_load, nodegroup_lookup, node_lookup
    ):
        sortorder_counter = defaultdict(lambda: defaultdict(int))

        # Process concepts in batches and insert each batch immediately rather
        # than accumulating all tiles in memory before a single massive insert.
        # This keeps the database connection active throughout the loop and
        # avoids the server-side idle-connection timeout that occurs when
        # ~38k concepts are processed over 45+ minutes with no DB interaction.
        for batch_start in range(0, len(concepts_to_load), STAGING_BATCH_CONCEPT_COUNT):
            batch = concepts_to_load[
                batch_start : batch_start + STAGING_BATCH_CONCEPT_COUNT
            ]
            tiles_to_load = []
            for concept_to_load in batch:
                for mock_tile in concept_to_load["tile_data"]:
                    resourceid = concept_to_load["resourceinstanceid"]
                    nodegroup_alias = next(iter(mock_tile.keys()), None)
                    nodegroup_id = node_lookup[nodegroup_alias]["nodeid"]
                    nodegroup_depth = nodegroup_lookup[nodegroup_id]["depth"]
                    tile_id = uuid.uuid4()
                    parent_tile_id = None
                    tile_value_json, passes_validation = self.create_tile_value(
                        cursor,
                        mock_tile,
                        nodegroup_alias,
                        nodegroup_lookup,
                        node_lookup,
                    )
                    operation = "insert"
                    sortorder = sortorder_counter[resourceid][nodegroup_id]
                    sortorder_counter[resourceid][nodegroup_id] += 1
                    tiles_to_load.append(
                        LoadStaging(
                            load_event=self.load_event or LoadEvent(self.loadid),
                            nodegroup=NodeGroup(nodegroup_id),
                            resourceid=resourceid,
                            tileid=tile_id,
                            parenttileid=parent_tile_id,
                            value=tile_value_json,
                            nodegroup_depth=nodegroup_depth,
                            source_description="{0}: {1}".format(
                                concept_to_load["type"], nodegroup_alias
                            ),
                            passes_validation=passes_validation,
                            operation=operation,
                            sortorder=sortorder,
                            legacyid=concept_to_load.get("legacyid"),
                        )
                    )
            if tiles_to_load:
                LoadStaging.objects.bulk_create(tiles_to_load)

        cursor.execute(
            """
                INSERT INTO load_errors (type, source, error, loadid, nodegroupid)
                SELECT 'tile', source_description, error_message, loadid, nodegroupid
                FROM load_staging
                WHERE loadid = %s AND passes_validation = false AND error_message IS NOT null
            """,
            [self.loadid],
        )

    def create_tile_value(
        self, cursor, mock_tile, nodegroup_alias, nodegroup_lookup, node_lookup
    ):
        tile_value = self.get_blank_tile_lookup(node_lookup[nodegroup_alias]["nodeid"])
        tile_valid = False
        for node_alias in mock_tile[nodegroup_alias].keys():
            try:
                nodeid = node_lookup[node_alias]["nodeid"]
                node_details = node_lookup[node_alias]
                datatype = node_details["datatype"]
                datatype_instance = self.datatype_factory.get_instance(datatype)
                source_value = mock_tile[nodegroup_alias][node_alias]
                config = node_details["config"]
                config["loadid"] = self.loadid
                config["nodeid"] = nodeid

                value, validation_errors = self._prepared_value(
                    datatype_instance, datatype, source_value, config, nodeid
                )
                valid = True if len(validation_errors) == 0 else False
                tile_valid = True if valid else False
                error_message = ""
                for error in validation_errors:
                    error_message = error["message"]
                    cursor.execute(
                        """INSERT INTO load_errors (type, value, source, error, message, datatype, loadid, nodeid) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                        (
                            "node",
                            source_value,
                            "",
                            error["title"],
                            error["message"],
                            datatype,
                            self.loadid,
                            nodeid,
                        ),
                    )

                tile_value[nodeid]["value"] = value
                tile_value[nodeid]["valid"] = valid
                tile_value[nodeid]["source"] = source_value
                if error_message:
                    tile_value[nodeid]["notes"] = error_message
            except KeyError:
                pass

        return tile_value, tile_valid

    def _prepared_value(
        self, datatype_instance, datatype, source_value, config, nodeid
    ):
        """Resolve a source value to its tile representation, caching by value.

        Reference-datatype nodes are given a label ("prefLabel", "scopeNote")
        that has to be looked up in a controlled list, costing two queries every
        time. A vocabulary import repeats a couple of dozen distinct labels
        across millions of tiles, so the result is cached per node.

        Only scalar values on reference nodes are cached. Caching every scalar
        would hold a copy of each label and note text for the length of the
        import -- hundreds of thousands of entries for a vocabulary the size of
        the AAT -- to save a lookup that never repeats.
        """
        is_cacheable = datatype == REFERENCE_DATATYPE and isinstance(
            source_value, (str, int, float, bool, type(None))
        )
        if not is_cacheable:
            return self.prepare_data_for_loading(
                datatype_instance, source_value, config
            )

        cache_key = (nodeid, source_value)
        cached = self._prepared_value_cache.get(cache_key)
        if cached is None:
            cached = self.prepare_data_for_loading(
                datatype_instance, source_value, config
            )
            self._prepared_value_cache[cache_key] = cached

        value, validation_errors = cached
        # The cached value is written into a fresh tile envelope each time, and
        # datatypes return mutable structures, so hand back a copy.
        if isinstance(value, (dict, list)):
            value = copy.deepcopy(value)
        return value, validation_errors

    def get_blank_tile_lookup(self, nodegroupid):
        if nodegroupid not in self.blank_tile_lookup.keys():
            blank_tile = {}
            nodes = models.Node.objects.filter(nodegroup_id=nodegroupid).exclude(
                datatype="semantic"
            )
            for node in nodes:
                default_value = (node.config or {}).get("defaultValue")
                blank_tile[str(node.nodeid)] = {
                    "value": None if default_value == "" else default_value,
                    "valid": True,
                    "source": "",
                    "notes": "",
                    "datatype": node.datatype,
                }
            self.blank_tile_lookup[nodegroupid] = blank_tile
        return copy.deepcopy(self.blank_tile_lookup[nodegroupid])

    def build_concept_hierarchy(self, cursor, scheme_conceptid):
        cursor.execute(
            """
            with recursive collection_hierarchy as (
                select conceptidfrom as root_scheme,
                    conceptidto as child,
                    ARRAY[conceptidfrom] AS path,
                    0 as depth
                from relations
                where not exists (
                    select 1 from relations r2 where r2.conceptidto = relations.conceptidfrom
                ) and (relationtype = 'narrower' or relationtype = 'hasTopConcept')
                union all
                select ch.root_scheme,
                    r.conceptidto,
                    ch.path || r.conceptidfrom,
                    ch.depth + 1
                from collection_hierarchy ch
                join relations r on ch.child = r.conceptidfrom
                where relationtype = 'narrower' or relationtype = 'hasTopConcept'
            )
            select * 
            from collection_hierarchy
            where root_scheme = %s;
            """,
            (scheme_conceptid,),
        )
        results = cursor.fetchall()
        concept_hierarchy = []
        concepts_to_migrate = []
        for result in results:
            concept_dict = {
                "root_scheme": result[0],
                "concept": result[1],
                "path": result[2],
                "depth": result[3],
            }
            concepts_to_migrate.append(result[1])
            concept_hierarchy.append(concept_dict)
        return concept_hierarchy, concepts_to_migrate

    def _init_relationships(
        self, cursor, loadid, concepts_to_migrate, concept_hierarchy
    ):
        # prefetch default values for hidden nodes
        reference_datatype = self.datatype_factory.get_instance(REFERENCE_DATATYPE)
        WARRANT_ASSERTION_EVENT = json.dumps(
            reference_datatype.transform_value_for_tile(
                "warrant assertion event", controlledList=const.EVENT_TYPES_LIST_ID
            )
        )
        INFORMATIONAL_STATUS = json.dumps(
            reference_datatype.transform_value_for_tile(
                "informational status", controlledList=const.METATYPES_LIST_ID
            )
        )

        # Create top concept of scheme relationships (derived from relations with 'hasTopConcept' relationtype)
        cursor.execute(
            """
           insert into load_staging(
                value,
                resourceid,
                tileid,
                passes_validation,
                nodegroup_depth,
                source_description,
                loadid,
                nodegroupid,
                operation,
                sortorder
            )
            select 
                distinct on (conceptidfrom, conceptidto)
                json_build_object(%s::uuid,
                    json_build_object(
                        'notes', '',
                        'valid', true,
                        'value', json_build_array(json_build_object('resourceId', conceptidfrom, 'relationship', '', 'resourceXresourceId', '', 'inverseRelationship', '')),
                        'source', conceptidfrom,
                        'datatype', 'resource-instance'
                    )
                ) as value,
                conceptidto as resourceinstanceid, -- map target concept's new resourceinstanceid to its existing conceptid
                uuid_generate_v4() as tileid,
                true as passes_validation,
                0 as nodegroup_depth,
                'Scheme: top_concept_of' as source_description,
                %s::uuid as loadid,
                %s::uuid as nodegroupid,
                'insert' as operation,
                (rank() over (partition by conceptidfrom order by v.value)-1) as sortorter
            from relations r
            left join values v on r.conceptidto = v.conceptid
            where relationtype = 'hasTopConcept'
                and v.valuetype = 'prefLabel'
                and conceptidto = ANY(%s);
        """,
            (
                const.TOP_CONCEPT_OF_NODE_AND_NODEGROUP,
                loadid,
                const.TOP_CONCEPT_OF_NODE_AND_NODEGROUP,
                concepts_to_migrate,
            ),
        )

        # Create broader relationships (derived from relations with 'narrower' relationtype)
        cursor.execute(
            """
           insert into load_staging(
                value,
                resourceid,
                tileid,
                passes_validation,
                nodegroup_depth,
                source_description,
                loadid,
                nodegroupid,
                operation,
                sortorder
            )
            select distinct on (conceptidfrom, conceptidto)
                json_build_object(%s::uuid,
                    json_build_object(
                        'notes', '',
                        'valid', true,
                        'value', json_build_array(json_build_object('resourceId', conceptidfrom, 'relationship', '', 'resourceXresourceId', '', 'inverseRelationship', '')),
                        'source', conceptidfrom,
                        'datatype', 'resource-instance-list'
                    ),
                    %s::uuid, null,
                    %s::uuid, null,
                    %s::uuid, null,
                    %s::uuid, null,
                    %s::uuid, null,
                    %s::uuid, 
                    json_build_object(
                        'notes', '',
                        'valid', true,
                        'value', %s::jsonb,
                        'source', 'default value',
                        'datatype', 'reference'
                    ),
                    %s::uuid, null,
                    %s::uuid, null
                ) as value,
                conceptidto as resourceinstanceid, -- map target concept's new resourceinstanceid to its existing conceptid
                uuid_generate_v4() as tileid,
                true as passes_validation,
                0 as nodegroup_depth,
                'Concept: narrower' as source_description,
                %s::uuid as loadid,
                %s::uuid as nodegroupid,
                'insert' as operation,
                (rank() over (partition by conceptidto order by v.value)-1) as sortorter
            from relations r
            left join values v on r.conceptidto = v.conceptid
            where relationtype = 'narrower'
                and v.valuetype = 'prefLabel'
                and conceptidto = ANY(%s);
        """,
            (
                const.CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID,
                const.CLASSIFICATION_STATUS_ASCRIBED_RELATION_NODEID,
                const.CLASSIFICATION_STATUS_TYPE_NODEID,
                const.CLASSIFICATION_STATUS_TYPE_METATYPE_NODEID,
                const.CLASSIFICATION_STATUS_ASSIGNMENT_ACTOR_NODEID,
                const.CLASSIFICATION_STATUS_ASSIGNMENT_OBJ_USED_NODEID,
                const.CLASSIFICATION_STATUS_ASSIGNMENT_TYPE_NODEID,
                WARRANT_ASSERTION_EVENT,
                const.CLASSIFICATION_STATUS_TIMESPAN_END_OF_END_NODEID,
                const.CLASSIFICATION_STATUS_TIMESPAN_BEGIN_OF_BEGIN_NODEID,
                loadid,
                const.CLASSIFICATION_STATUS_NODEGROUP,
                concepts_to_migrate,
            ),
        )

        # Create related relationships (derived from relations with 'related' relationtype)
        # Related relationships are modeled with conceptidfrom as the source and conceptidto as the target
        # In Lingo, this relationship is stored on the source (conceptidfrom), pointing to the target (conceptidto)
        cursor.execute(
            """
           insert into load_staging(
                value,
                resourceid,
                tileid,
                passes_validation,
                nodegroup_depth,
                source_description,
                loadid,
                nodegroupid,
                operation,
                sortorder
            )
            select distinct on (conceptidfrom, conceptidto)
                json_build_object(%s::uuid,
                    json_build_object(
                        'notes', '',
                        'valid', true,
                        'value', json_build_array(json_build_object('resourceId', conceptidto, 'relationship', '', 'resourceXresourceId', '', 'inverseRelationship', '')),
                        'source', conceptidto,
                        'datatype', 'resource-instance-list'
                    ),
                    %s::uuid, null,
                    %s::uuid, null,
                    %s::uuid,
                    json_build_object(
                        'notes', '',
                        'valid', true,
                        'value', %s::jsonb,
                        'source', 'default value',
                        'datatype', 'reference'
                    ),
                    %s::uuid, null,
                    %s::uuid, null,
                    %s::uuid, null,
                    %s::uuid, null,
                    %s::uuid, 
                    json_build_object(
                        'notes', '',
                        'valid', true,
                        'value', %s::jsonb,
                        'source', 'default value',
                        'datatype', 'reference'
                    )
                ) as value,
                conceptidfrom as resourceinstanceid,
                uuid_generate_v4() as tileid,
                true as passes_validation,
                0 as nodegroup_depth,
                'Concept: related' as source_description,
                %s::uuid as loadid,
                %s::uuid as nodegroupid,
                'insert' as operation,
                (rank() over (partition by conceptidto order by v.value)-1) as sortorter
            from relations r
            left join values v on r.conceptidto = v.conceptid
            where relationtype = 'related'
                and v.valuetype = 'prefLabel'
                and conceptidfrom = ANY(%s);
        """,
            (
                const.RELATION_STATUS_ASCRIBED_COMPARATE_NODEID,
                const.RELATION_STATUS_ASCRIBED_RELATION_NODEID,
                const.RELATION_STATUS_STATUS_NODEID,
                const.RELATION_STATUS_STATUS_METATYPE_NODEID,
                INFORMATIONAL_STATUS,
                const.RELATION_STATUS_TIMESPAN_BEGIN_OF_THE_BEGIN_NODEID,
                const.RELATION_STATUS_TIMESPAN_END_OF_THE_END_NODEID,
                const.RELATION_STATUS_DATA_ASSIGNMENT_ACTOR_NODEID,
                const.RELATION_STATUS_DATA_ASSIGNMENT_OBJECT_USED_NODEID,
                const.RELATION_STATUS_DATA_ASSIGNMENT_TYPE_NODEID,
                WARRANT_ASSERTION_EVENT,
                loadid,
                const.RELATION_STATUS_NODEGROUP,
                concepts_to_migrate,
            ),
        )

        # Create Part of Scheme relationships - derived by recursively generating concept hierarchy & associating
        # concepts with their schemes
        part_of_scheme_tiles = []
        part_of_scheme_nodegroup = NodeGroup.objects.get(
            nodegroupid=const.CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID
        )
        concepts_with_scheme = {}
        for concept in concept_hierarchy:
            root_scheme = str(concept["root_scheme"])
            resourceinstanceid = concept["concept"]

            concept_has_part_of_scheme = resourceinstanceid in concepts_with_scheme
            existing_scheme = concepts_with_scheme.get(resourceinstanceid)
            if not concept_has_part_of_scheme:
                concepts_with_scheme[resourceinstanceid] = root_scheme
            elif concept_has_part_of_scheme and existing_scheme == root_scheme:
                continue
            elif concept_has_part_of_scheme and existing_scheme != root_scheme:
                return {
                    "status": 400,
                    "success": False,
                    "title": "Concepts may only participate in one scheme",
                    "message": _(
                        "Concept {conceptid} cannot have multiple schemes: {current_scheme} and {existing_scheme}"
                    ).format(
                        {
                            "conceptid": resourceinstanceid,
                            "current_scheme": root_scheme,
                            "existing_scheme": concepts_with_scheme[resourceinstanceid],
                        }
                    ),
                }

            value_obj = {
                str(const.CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID): {
                    "notes": "",
                    "valid": True,
                    "value": [
                        {
                            "resourceId": root_scheme,
                            "relationship": "",
                            "resourceXresourceId": "",
                            "inverseRelationship": "",
                        }
                    ],
                    "source": root_scheme,
                    "datatype": "resource-instance",
                }
            }

            staging_tile = LoadStaging(
                value=value_obj,
                resourceid=resourceinstanceid,
                tileid=uuid.uuid4(),
                passes_validation=True,
                nodegroup_depth=0,
                source_description="Concept: Part of Scheme",
                load_event=LoadEvent(self.loadid),
                nodegroup=part_of_scheme_nodegroup,
                operation="insert",
                sortorder=0,
            )
            staging_tile.full_clean()
            part_of_scheme_tiles.append(staging_tile)

        LoadStaging.objects.bulk_create(part_of_scheme_tiles)

    def _post_import_identifier_setup(self):
        """Record each concept's identifier and place the scheme in its state.

        Every loaded concept without a recorded identifier gets one, since a
        scheme can leave Draft without being published (locked, then unlocked
        into Editing) and so without being numbered. Only resources that have
        never been published change lifecycle state: those this load created,
        and those it replaced while they were still Draft. An existing scheme
        or concept past Draft keeps the state editors gave it, and a scheme
        Ignore dropped from the load keeps its namespace.

        Expressed as set-based SQL rather than a pass over resource trees: the
        only thing needed per concept is the content of its identifier tile,
        and materialising every concept with all of its tiles to read one value
        dominated the load.
        """
        loaded_resource_ids = self._loaded_resource_ids()
        if not loaded_resource_ids:
            return
        scheme_resourceid = str(
            self.imported_scheme_id or self.schemes[0]["resourceinstanceid"]
        )
        scheme_resource = models.ResourceInstance.objects.get(pk=scheme_resourceid)

        if self.namespace_template and self.schemes:
            self._create_namespace_tile(scheme_resource)

        # Concepts carrying exactly one identifier tile, matching the previous
        # behaviour of skipping any concept with none or several.
        concepts_with_one_identifier = f"""
            SELECT identifier_tile.resourceinstanceid AS concept_id,
                   min(identifier_tile.tiledata ->> '{const.IDENTIFIER_CONTENT_NODE}')
                       AS identifier
              FROM tiles identifier_tile
              JOIN tiles scheme_tile
                ON scheme_tile.resourceinstanceid = identifier_tile.resourceinstanceid
               AND scheme_tile.nodegroupid
                   = '{const.CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID}'
               AND (scheme_tile.tiledata
                    -> '{const.CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID}'
                    -> 0 ->> 'resourceId') = %(scheme_id)s
             WHERE identifier_tile.nodegroupid = '{const.IDENTIFIER_NODEGROUP}'
             GROUP BY identifier_tile.resourceinstanceid
            HAVING count(*) = 1
        """
        query_parameters = {
            "scheme_id": scheme_resourceid,
            "loaded_resource_ids": list(loaded_resource_ids),
            "resource_ids_to_set_up": self._resource_ids_to_set_up(),
        }

        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                INSERT INTO resource_identifiers
                    (resourceid_id, identifier, source, identifier_type)
                SELECT concept_id, identifier, 'arches-lingo', 'identifier'
                  FROM ({concepts_with_one_identifier}) identified
                 WHERE identifier IS NOT NULL
                   AND concept_id = ANY(%(loaded_resource_ids)s::uuid[])
                   AND NOT EXISTS (
                           SELECT 1
                             FROM resource_identifiers existing
                            WHERE existing.resourceid_id = identified.concept_id
                              AND existing.source = 'arches-lingo'
                       )
                """,
                query_parameters,
            )
            identifier_count = cursor.rowcount

            lifecycle_state_id = self.lifecycle_state_id or PUBLISHED_STATE_ID
            cursor.execute(
                f"""
                UPDATE resource_instances
                   SET resource_instance_lifecycle_state_id = %(state_id)s::uuid
                 WHERE resourceinstanceid = ANY(%(resource_ids_to_set_up)s::uuid[])
                   AND (
                           resourceinstanceid IN (
                               SELECT concept_id
                                 FROM ({concepts_with_one_identifier}) identified
                           )
                           OR resourceinstanceid = %(scheme_id)s::uuid
                       )
                """,
                {**query_parameters, "state_id": str(lifecycle_state_id)},
            )

            # Concept identifiers are assigned by the source vocabulary, so the
            # counter starts above the highest number already in use.
            cursor.execute(
                f"""
                SELECT min(identifier::bigint), max(identifier::bigint)
                  FROM ({concepts_with_one_identifier}) identified
                 WHERE identifier ~ '^[0-9]+$'
                """,
                query_parameters,
            )
            lowest_identifier, highest_identifier = cursor.fetchone()

        ConceptIdentifierCounter.objects.update_or_create(
            scheme=scheme_resource,
            defaults={
                "start_number": lowest_identifier or 1,
                "next_number": (highest_identifier + 1) if highest_identifier else 1,
            },
        )
        self.log(f"  recorded {identifier_count:,} concept identifiers")

    def _loaded_resource_ids(self):
        return {
            str(resource["resourceinstanceid"])
            for resource in self.schemes + self.concepts
        }

    def _resource_ids_to_set_up(self):
        # Nothing moves a resource back to Draft, so one the load replaced
        # while still Draft has never been published: set it up like a new one.
        past_draft_resource_ids = {
            str(resource_id)
            for resource_id in models.ResourceInstance.objects.filter(
                pk__in=self.tile_replacement_plan.replaced_resource_ids
            )
            .exclude(resource_instance_lifecycle_state_id=DRAFT_STATE_ID)
            .values_list("pk", flat=True)
        }
        return list(self._loaded_resource_ids() - past_draft_resource_ids)

    def _create_namespace_tile(self, scheme_resource):
        SchemeURITemplate.objects.update_or_create(
            scheme=scheme_resource,
            defaults={"url_template": self.namespace_template},
        )
        if models.TileModel.objects.filter(
            resourceinstance=scheme_resource, nodegroup_id=const.NAMESPACE_NODEGROUP
        ).exists():
            return
        reference_datatype = self.datatype_factory.get_instance(REFERENCE_DATATYPE)
        namespace_type_tile_value = reference_datatype.transform_value_for_tile(
            "namespaces", controlledList=const.IDENTIFIER_TYPES_LIST_ID
        )
        models.TileModel(
            resourceinstance=scheme_resource,
            data={
                const.NAMESPACE_NAME_NODE: self.namespace_template,
                const.NAMESPACE_TYPE_NODE: namespace_type_tile_value,
            },
            nodegroup_id=const.NAMESPACE_NODEGROUP,
        ).save()

    def start(self, request):
        load_details = {"operation": "Lingo Thesaurus Import"}
        if not self.loadid:
            self.loadid = request.POST.get("load_id")
        load_event = models.LoadEvent.objects.create(
            loadid=self.loadid,
            user=models.User.objects.get(id=self.userid),
            etl_module=models.ETLModule.objects.get(pk=self.moduleid),
            status="running",
            load_details=json.dumps(load_details),
            load_start_time=datetime.now(),
            complete=False,
        )
        self.load_event = load_event
        data = {
            "message": "load event created",
            "load_id": self.loadid,
            "module": self.moduleid,
        }
        return {"success": True, "data": data}

    def write(self, request):
        self.load_event = models.LoadEvent.objects.get(loadid=self.loadid)
        # scheme_conceptid is indicator of the entrypoint -
        # if it's present, we're migrating a thesaurus from the RDM
        # if absent, we're loading data from an external SKOS file
        if request:
            self.scheme_conceptid = request.POST.get("scheme", None)
            self.file = request.FILES["file"] if "file" in request.FILES else None

        if self.scheme_conceptid:
            self.thesaurus_name = (
                models.Value.objects.filter(
                    concept_id=self.scheme_conceptid, valuetype="prefLabel"
                )
                .first()
                .value
            )
            # use RawSQL to mimic behavior in _save_to_tiles method
            self.load_event.load_details = RawSQL(
                "load_details || %s::jsonb",
                [json.dumps({"thesaurus_name": self.thesaurus_name})],
            )
            self.load_event.save()

            num_concepts_to_import = len(
                Concept()
                .get(
                    id=self.scheme_conceptid,
                    include_subconcepts=True,
                    include_parentconcepts=False,
                    include_relatedconcepts=True,
                    depth_limit=None,
                    up_depth_limit=None,
                )
                .flatten()
            )
            try:
                if num_concepts_to_import <= get_celery_concept_count_threshold():
                    self.run_load_task()
                else:
                    if not task_management.check_if_celery_available():
                        return self.return_with_error(
                            task_management.CeleryNotAvailableError(),
                            threshold_setting=CONCEPT_COUNT_THRESHOLD_SETTING,
                        )
                    self.run_load_task_async(request, self.loadid)
                message = "Schemes and Concept Migration to Lingo Models Complete"
                return {"success": True, "data": message}
            except Exception as error:
                return self.return_with_error(error)

        elif self.file is not None:
            # sanitize file name
            file_name = os.path.basename(self.file.name)
            file_name, extension = os.path.splitext(file_name)
            # Do minimal file validation to mock file checking in FileValidator
            self.thesaurus_name = file_name
            guessed_file_type = filetype.guess(self.file)

            rdf_format = RDFLIB_FORMAT_BY_FILE_EXTENSION.get(extension)

            if rdf_format is None:
                message = _(
                    "File extension {extension} is not supported. Supported formats: {supported_extensions}"
                ).format(
                    extension=extension,
                    supported_extensions=", ".join(RDFLIB_FORMAT_BY_FILE_EXTENSION),
                )
                return self.return_with_error(FileValidationError(message=message))

            # guessed_file_type is None for the text-based RDF serializations we
            # accept, so a positive guess means the upload is binary content.
            if guessed_file_type is not None:
                message = _(
                    "File content appears to be {file_type}, not a text-based RDF serialization"
                ).format(file_type=guessed_file_type.extension)
                return self.return_with_error(FileValidationError(message=message))

            self.rdf_format = rdf_format

            self.load_event.load_details = RawSQL(
                "load_details || %s::jsonb", [json.dumps({"thesaurus_name": file_name})]
            )
            self.load_event.save()

            # A limit in the ETL module's config (as the packages command sets)
            # takes precedence over the setting.
            use_celery_file_size_threshold = self.config.get(
                "celeryByteSizeLimit", get_import_celery_byte_size_limit()
            )
            try:
                if self.file.size <= use_celery_file_size_threshold:
                    self.run_load_task()

                elif self.file.size > use_celery_file_size_threshold:
                    if not task_management.check_if_celery_available():
                        return self.return_with_error(
                            task_management.CeleryNotAvailableError(),
                            threshold_setting=IMPORT_BYTE_SIZE_LIMIT_SETTING,
                        )
                    self._hand_file_to_celery(request)

                message = "Schemes and Concept Migration to Lingo Models Complete"
                return {"success": True, "data": message}
            except Exception as error:
                return self.return_with_error(
                    error, threshold_setting=IMPORT_BYTE_SIZE_LIMIT_SETTING
                )

        else:
            return self.return_with_error(
                FileValidationError(
                    message=_(
                        "No file uploaded or Scheme selected. Please provide a SKOS file or select a Scheme to migrate."
                    )
                )
            )

    def _hand_file_to_celery(self, request):
        temp_dir = os.path.join(settings.UPLOADED_FILES_DIR, "tmp", str(self.loadid))
        self.temp_file_path = default_storage.save(
            os.path.join(temp_dir, self.file.name), self.file
        )
        self.file.close()
        try:
            queued = self.run_load_task_async(request, self.loadid)
            if not queued["success"]:
                raise task_management.CeleryNotAvailableError()
        except Exception:
            self._delete_temp_file()
            raise

    def _delete_temp_file(self):
        try:
            self.delete_from_default_storage(os.path.dirname(self.temp_file_path))
        except Exception:
            # The load's own outcome matters more than a leftover file.
            logger.exception("Could not delete %s", self.temp_file_path)

    def _read_skos_and_prepare_reimport(self):
        # Prevent circular import
        from arches_lingo.utils.skos import SKOSReader

        skos_reader = SKOSReader()
        rdf = self._read_uploaded_file(skos_reader)
        # Extracting adds a Language for each language tag that has none, which
        # an import that is then refused must not leave behind.
        with transaction.atomic():
            self.schemes, self.concepts = (
                skos_reader.extract_concepts_from_skos_for_lingo_import(
                    rdf,
                    import_identifiers=self.import_identifiers,
                    pinned_resource_ids=self.pinned_resource_ids,
                )
            )
            self.import_report = skos_reader.import_report
            self._prepare_skos_reimport()

    def _read_uploaded_file(self, skos_reader):
        try:
            return skos_reader.read_file(self.file, format=self.rdf_format)
        except Exception as parse_error:
            raise FileValidationError(
                message=_(
                    "{file_name} could not be read. Check that it is a complete RDF file in the format its extension names."
                ).format(file_name=os.path.basename(self.file.name))
            ) from parse_error

    def run_load_task(self):
        if not self.temp_file_path:
            self._run_load()
            return
        try:
            with default_storage.open(self.temp_file_path, "rb") as self.file:
                self._run_load()
        finally:
            self._delete_temp_file()

    def _run_load(self):
        with connection.cursor() as cursor:
            # Create node and nodegroup lookups
            schemes_nodegroup_lookup, schemes_nodes = self.get_graph_tree(
                const.SCHEMES_GRAPH_ID
            )
            schemes_node_lookup = self.get_node_lookup(schemes_nodes)
            concepts_nodegroup_lookup, concepts_nodes = self.get_graph_tree(
                const.CONCEPTS_GRAPH_ID
            )
            concepts_node_lookup = self.get_node_lookup(concepts_nodes)

            # If importing data from the RDM, extract the resources & mock tiles
            if self.scheme_conceptid:
                self.schemes, self.concepts, concepts_to_migrate, concept_hierarchy = (
                    self.extract_schemes_and_concepts_from_rdm(
                        cursor, self.scheme_conceptid
                    )
                )
            elif self.file is not None:
                self._read_skos_and_prepare_reimport()
            else:
                self._prepare_skos_reimport()

            # Writing tiles directly skips the staging round trip, which for a
            # vocabulary-sized import is the overwhelming majority of the load.
            # Only offered for the SKOS path: the RDM migration below builds its
            # relationships as staging rows.
            if self.bypass_staging and not self.scheme_conceptid:
                # Schemes and concepts are written under one transaction so a
                # failure partway through the concepts does not leave a scheme
                # behind with nothing in it.
                with report_elapsed("write schemes + concepts", log=self.log):
                    with tile_triggers_disabled(self.loadid), transaction.atomic():
                        self.load_directly(
                            cursor,
                            self.schemes,
                            schemes_nodegroup_lookup,
                            schemes_node_lookup,
                        )
                        self.load_directly(
                            cursor,
                            self.concepts,
                            concepts_nodegroup_lookup,
                            concepts_node_lookup,
                        )
                written_resource_ids = [
                    resource["resourceinstanceid"]
                    for resource in self.schemes + self.concepts
                ]
                if self.skip_indexing:
                    with report_elapsed("descriptors", log=self.log):
                        recalculate_descriptors_for_resources(
                            written_resource_ids, log=self.log
                        )
                else:
                    with report_elapsed("descriptors + indexing", log=self.log):
                        index_resources(
                            written_resource_ids,
                            recalculate_descriptors=True,
                            log=self.log,
                        )
                if self.import_identifiers:
                    with report_elapsed("identifier setup", log=self.log):
                        self._post_import_identifier_setup()
                cursor.execute(
                    "UPDATE load_event SET status = %s, indexed_time = now(), "
                    "load_end_time = now(), complete = true, successful = true "
                    "WHERE loadid = %s",
                    ("indexed", self.loadid),
                )
                self._finalize_import()
                return

            # Populate staging table with schemes and concepts
            with report_elapsed("stage schemes + concepts", log=self.log):
                self.populate_staging_table(
                    cursor, self.schemes, schemes_nodegroup_lookup, schemes_node_lookup
                )
                self.populate_staging_table(
                    cursor,
                    self.concepts,
                    concepts_nodegroup_lookup,
                    concepts_node_lookup,
                )

            # Create relationships
            if self.scheme_conceptid:
                self._init_relationships(
                    cursor, self.loadid, concepts_to_migrate, concept_hierarchy
                )

            if self.tile_replacement_plan.replaced_resource_ids:
                with report_elapsed("keep unchanged tiles", log=self.log):
                    keep_existing_tiles_matching_staged_tiles(
                        self.loadid, self.tile_replacement_plan
                    )

            # Validate and save to tiles
            with report_elapsed("validate staged rows", log=self.log):
                validation = self.validate(self.loadid)
            if len(validation["data"]) == 0:
                cursor.execute(
                    """UPDATE load_event SET status = %s WHERE loadid = %s""",
                    ("validated", self.loadid),
                )
                with report_elapsed("staging -> tiles", log=self.log):
                    save_result = self._save_staged_tiles()
                # A save that wrote the tiles but failed to index them reports
                # data "saved"; only an unwritten save is a failed import.
                if (
                    not save_result.get("success")
                    and save_result.get("data") != "saved"
                ):
                    raise Exception(save_result.get("message"))
                with report_elapsed("resource_x_resource graphids", log=self.log):
                    cursor.execute(
                        """CALL __arches_update_resource_x_resource_with_graphids();"""
                    )
                # Spatial views only matter to graphs with geometry nodes;
                # the concept and scheme graphs have none.
                if self._graphs_have_geometry_nodes(cursor):
                    cursor.execute("""SELECT __arches_refresh_spatial_views();""")
                    refresh_successful = cursor.fetchone()[0]
                    if not refresh_successful:
                        raise Exception("Unable to refresh spatial views")

                # Staged rows are consumed by now. Nothing in arches removes
                # them, so a repeated load would otherwise accumulate a copy of
                # every tile it has ever written.
                with report_elapsed("purge load_staging", log=self.log):
                    cursor.execute(
                        """DELETE FROM load_staging WHERE loadid = %s""", [self.loadid]
                    )
                if self.import_identifiers:
                    self._post_import_identifier_setup()
            else:
                cursor.execute(
                    """UPDATE load_event SET status = %s, load_end_time = %s WHERE loadid = %s""",
                    ("failed", datetime.now(), self.loadid),
                )
        self._finalize_import()

    def validate(self, loadid):
        fail_load_reusing_another_resources_legacy_ids(loadid)
        return {"success": True, "data": self.get_validation_result(loadid)}

    def _save_staged_tiles(self):
        save_function = save_to_tiles
        if self.tile_replacement_plan.replaced_resource_ids:
            save_function = functools.partial(
                save_to_tiles_replacing_skos_sourced_tiles,
                replacement_plan=self.tile_replacement_plan,
            )
        if self.skip_indexing:
            return save_to_tiles_without_indexing(
                self.userid, self.loadid, save_function=save_function
            )
        return save_function(self.userid, self.loadid)

    def _prepare_skos_reimport(self):
        # Recorded first: Ignore can drop the scheme itself from the load.
        self.imported_scheme_id = (
            self.schemes[0]["resourceinstanceid"] if self.schemes else None
        )
        resources_to_load, self.tile_replacement_plan = prepare_resources_for_reimport(
            self.schemes + self.concepts, self.overwrite_option
        )
        if self.import_report is not None:
            self.import_report.retired_concept_count = len(
                self.tile_replacement_plan.retired_concept_ids
            )
        self.schemes = [
            resource for resource in resources_to_load if resource["type"] == "Scheme"
        ]
        self.concepts = [
            resource for resource in resources_to_load if resource["type"] == "Concept"
        ]

    def _graphs_have_geometry_nodes(self, cursor):
        cursor.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM nodes
                 WHERE datatype = 'geojson-feature-collection'
                   AND graphid IN (%s::uuid, %s::uuid)
            )
            """,
            [const.CONCEPTS_GRAPH_ID, const.SCHEMES_GRAPH_ID],
        )
        return cursor.fetchone()[0]

    def _finalize_import(self):
        self.load_event = models.LoadEvent.objects.get(loadid=self.loadid)
        thesaurus_name = getattr(self, "thesaurus_name", None)
        if thesaurus_name is None and type(self.load_event.load_details) is list:
            thesaurus_name = self.load_event.load_details[1].get("thesaurus_name")
        user = models.User.objects.get(id=self.userid)
        if self.load_event.status in ("indexed", "completed"):
            message = (
                _("{} import completed").format(thesaurus_name)
                if thesaurus_name
                else _("Import completed")
            )
            if self.import_report and not self.import_report.is_empty():
                message = f"{message}. {self.import_report.summary()}"
                self._record_import_report()
        else:
            message = (
                _("{} import failed").format(thesaurus_name)
                if thesaurus_name
                else _("Import failed")
            )
        notify_completion(message, user)

    def _record_import_report(self):
        models.LoadEvent.objects.filter(loadid=self.loadid).update(
            load_details=RawSQL(
                "load_details || %s::jsonb",
                [json.dumps({"not_imported": self.import_report.as_dict()})],
            )
        )

    @load_data_async
    def run_load_task_async(self, request):
        task = tasks.load_lingo_resources_task.apply_async(
            args=[
                self.loadid,
                self.userid,
                {
                    "scheme_conceptid": self.scheme_conceptid,
                    "temp_file_path": self.temp_file_path,
                    "rdf_format": self.rdf_format,
                    "mode": self.mode,
                    "import_identifiers": self.import_identifiers,
                    "namespace_template": self.namespace_template,
                    "overwrite_option": self.overwrite_option,
                    "lifecycle_state_id": str(self.lifecycle_state_id),
                    "pinned_resource_ids": {
                        subject_uri: str(resource_id)
                        for subject_uri, resource_id in self.pinned_resource_ids.items()
                    },
                    "skip_indexing": self.skip_indexing,
                    "bypass_staging": self.bypass_staging,
                },
            ]
        )
        with connection.cursor() as cursor:
            cursor.execute(
                """UPDATE load_event SET taskid = %s WHERE loadid = %s""",
                (task.task_id, self.loadid),
            )

    def return_with_error(self, error, threshold_setting=None):
        """Record a failed load and return a response whose message is readable text.

        A FileValidationError is passed back as the response data, which the ETL
        manager reads to answer with its 400 status rather than a 500. A refused
        overwrite and a missing Celery worker carry the status the Lingo import
        endpoint answers with.
        """
        if isinstance(error, task_management.CeleryNotAvailableError):
            error_message = celery_unavailable_message(threshold_setting)
        elif isinstance(error, FileValidationError):
            error_message = error.message
        else:
            error_message = str(error)
        logger.error(error_message)
        if not self.load_event:
            self.load_event = models.LoadEvent.objects.get(loadid=self.loadid)
        self.load_event.status = "failed"
        self.load_event.error_message = error_message
        self.load_event.save()
        thesaurus_name = getattr(self, "thesaurus_name", None)
        if thesaurus_name is None and type(self.load_event.load_details) is list:
            thesaurus_name = self.load_event.load_details[1].get("thesaurus_name")
        if isinstance(error, task_management.CeleryNotAvailableError):
            notification_message = error_message
        else:
            notification_message = (
                _("{} import failed").format(thesaurus_name)
                if thesaurus_name
                else _("Import failed")
            )
        notify_completion(notification_message, models.User.objects.get(id=self.userid))
        response = {"success": False, "message": error_message}
        if isinstance(error, FileValidationError):
            response["data"] = error
        elif isinstance(error, ReimportBlockedError):
            response["http_status"] = HTTPStatus.CONFLICT
        elif isinstance(error, task_management.CeleryNotAvailableError):
            response["http_status"] = HTTPStatus.SERVICE_UNAVAILABLE
        return response

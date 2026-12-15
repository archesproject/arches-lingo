import os
import json
import logging
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from io import BytesIO
from itertools import batched
from datetime import datetime
from slugify import slugify

from django.db import connection
from django.utils.translation import get_language, gettext as _

import arches.app.utils.task_management as task_management
from arches.app.models.system_settings import settings
from arches.app.models.models import (
    ETLModule,
    LoadEvent,
    ResourceInstance,
    TempFile,
    TileModel,
    User,
)
from arches.app.utils.data_management.resources.formats.rdffile import RdfWriter
from arches.app.utils.data_management.resources.formats.rdffile import JsonLdWriter
from arches.app.utils.data_management.resources.formats.csvfile import TileCsvWriter
from arches.extensions.querysets.models import ResourceTileTree
from arches.app.tasks import notify_completion

from arches_lingo import const
from arches_lingo.utils.celery_thresholds import (
    CONCEPT_COUNT_THRESHOLD_SETTING,
    celery_unavailable_message,
    get_celery_concept_count_threshold,
)
from arches_lingo.utils.concept_builder import ConceptBuilder
from arches_lingo.utils.concept_matching import get_scheme_ids_for_concepts
from arches_lingo.utils.concept_scope import (
    ConceptScopeError,
    get_search_query_concept_ids,
    get_user_concept_set,
)
from arches_lingo.utils.display_label import get_display_label
from arches_lingo.utils.skos import SKOSWriter
from arches_lingo.utils.skos_serializer import (
    build_resource_uri_map,
    build_triples_for_resource,
    collect_referenced_resource_ids,
)

logger = logging.getLogger(__name__)

EXPORT_SCOPE_KEYS = ("resourceid", "concept_set_id", "query")
SKOS_FORMATS = {"xml": "pretty-xml", "nt": "nt", "ttl": "turtle"}
CORE_ARCHES_FORMATS = ("rdf", "csv", "jsonld")
# Fetching more at once overflows the querysets resource instance cache, after
# which every linked resource costs its own query.
CONCEPT_FETCH_BATCH_SIZE = 100

details = {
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
}


class LingoResourceExporter:
    def __init__(self, request=None):
        self.request = request

    def start(self, request, **kwargs):
        self.user = User.objects.get(id=request.user.id)
        self.moduleid = request.POST.get("module")
        if self.moduleid is None:
            self.moduleid = ETLModule.objects.get(slug="export-lingo-resources").pk

        self.loadid = request.POST.get("load_id")
        if self.loadid is None:
            # Mints a loadid if one was not minted by frontend
            self.loadid = str(uuid.uuid4())

        filename = request.POST.get("filename")
        format = request.POST.get("format", "xml")
        export_scope, scope_error = self._parse_export_scope(request.POST)

        load_details = {"operation": "Export Lingo Resources", **(export_scope or {})}
        if "resourceid" in load_details:
            load_details["scheme_resourceid"] = load_details.pop("resourceid")
        load_event = LoadEvent.objects.create(
            loadid=self.loadid,
            user=self.user,
            etl_module=ETLModule.objects.get(pk=self.moduleid),
            status="validated",
            load_details=json.dumps(load_details),
            load_start_time=datetime.now(),
            complete=False,
        )
        self.load_event = load_event

        if scope_error:
            return self._handle_error(scope_error, http_status=HTTPStatus.BAD_REQUEST)

        try:
            concept_count = self._count_concepts_in_scope(export_scope)
        except ConceptScopeError as error:
            return self._handle_error(str(error), http_status=error.http_status)
        if concept_count is None:
            error = _(
                "The selected resource could not be found and cannot be exported."
            )
            return self._handle_error(error, http_status=HTTPStatus.NOT_FOUND)

        if concept_count > get_celery_concept_count_threshold():
            if not task_management.check_if_celery_available():
                return self._handle_error(
                    celery_unavailable_message(CONCEPT_COUNT_THRESHOLD_SETTING),
                    http_status=HTTPStatus.SERVICE_UNAVAILABLE,
                )
            from arches_lingo import tasks as lingo_tasks

            task = lingo_tasks.export_lingo_resources_task.apply_async(
                args=[self.loadid, self.user.id, export_scope, filename, format],
                kwargs={"language": get_language()},
            )
            with connection.cursor() as cursor:
                cursor.execute(
                    "UPDATE load_event SET taskid = %s WHERE loadid = %s",
                    (task.task_id, self.loadid),
                )
            return {
                "success": True,
                "status": const.EXPORT_STATUS_QUEUED,
                "data": const.DELEGATED_TO_CELERY,
            }

        try:
            response = self.run_export_task(export_scope, filename, format)
            return response
        except Exception:
            logger.exception("Unexpected error during export (loadid=%s)", self.loadid)
            error = _("An unexpected error occurred during export.")
            self._handle_error(error)
            raise

    @staticmethod
    def _parse_export_scope(parameters):
        """Return ``(export_scope, error)``. The scope names exactly one of a
        scheme or concept (resourceid), a concept set, or a search query."""
        export_scope = {
            scope_key: parameters[scope_key]
            for scope_key in EXPORT_SCOPE_KEYS
            if parameters.get(scope_key) not in (None, "")
        }
        if len(export_scope) != 1:
            return None, _(
                "Choose one scheme, concept, concept set or search to export."
            )
        if "query" in export_scope:
            try:
                export_scope["query"] = json.loads(export_scope["query"])
            except (TypeError, ValueError):
                return None, _("The search query must be an object.")
        return export_scope, None

    def _count_concepts_in_scope(self, export_scope):
        if "resourceid" in export_scope:
            return self._count_concepts_for_export(export_scope["resourceid"])
        return len(self._get_concept_ids_in_scope(export_scope))

    def _get_concept_ids_in_scope(self, export_scope):
        """Return the ids of the concepts in a concept set or search, and set
        the export's name from the set or search."""
        if "concept_set_id" in export_scope:
            concept_set = get_user_concept_set(
                export_scope["concept_set_id"], self.user
            )
            self.export_name = concept_set.name
            candidate_ids = concept_set.members.values("concept_id")
        else:
            self.export_name = _("Search results")
            candidate_ids = get_search_query_concept_ids(
                export_scope["query"], self.user
            )
        return [
            str(concept_id)
            for concept_id in ResourceInstance.objects.filter(
                pk__in=candidate_ids, graph_id=const.CONCEPTS_GRAPH_ID
            )
            .order_by("pk")
            .values_list("pk", flat=True)
        ]

    def run_export_task(self, export_scope, filename=None, format="xml"):
        if "resourceid" in export_scope:
            return self._run_resource_export(
                export_scope["resourceid"], filename, format
            )

        try:
            concept_ids = self._get_concept_ids_in_scope(export_scope)
        except ConceptScopeError as error:
            return self._handle_error(str(error), http_status=error.http_status)
        if not concept_ids:
            return self._handle_error(
                _("There are no concepts to export."),
                http_status=HTTPStatus.BAD_REQUEST,
            )

        if format in SKOS_FORMATS:
            schemes, concepts = self.gather_concepts_for_export(concept_ids)
            output_files = self._serialize_as_skos(schemes, concepts, format)
        elif format in CORE_ARCHES_FORMATS:
            output_files = self._export_in_core_format([], concept_ids, format)
        else:
            return self._handle_error(
                _("The requested export format is not supported."),
                http_status=HTTPStatus.BAD_REQUEST,
            )
        return self._save_and_finalize(output_files, filename)

    def _run_resource_export(self, resourceid, filename, format):
        if format in SKOS_FORMATS:
            output_files = self._export_as_skos(resourceid, format)
        elif format in CORE_ARCHES_FORMATS:
            scheme_ids, concept_ids = self._get_resource_ids_for_export(resourceid)
            if not scheme_ids and not concept_ids:
                return {
                    "success": False,
                    "data": {"message": self.load_event.error_message},
                }
            output_files = self._export_in_core_format(scheme_ids, concept_ids, format)
        else:
            error = _("The requested export format is not supported.")
            return self._handle_error(error)

        return self._save_and_finalize(output_files, filename)

    def _export_in_core_format(self, scheme_ids, concept_ids, format):
        if format == "rdf":
            return self._export_as_arches_rdf(scheme_ids, concept_ids)
        if format == "csv":
            return self._export_as_tilecsv(scheme_ids, concept_ids)
        return self._export_as_jsonld(scheme_ids, concept_ids)

    def _save_and_finalize(self, output_files, filename):
        if not output_files:
            error = _("The thesaurus could not be exported in the requested format.")
            return self._handle_error(error)

        file = self._save_files_as_zip(output_files, filename)
        return self._finalize_export(file)

    def _make_filename(self, extension):
        """Generate a standardized filename from the export name and extension."""
        return (
            f"{slugify(self.export_name, separator='_', lowercase=False)}.{extension}"
        )

    def _export_as_skos(self, resourceid, format="xml"):
        schemes, concepts = self.gather_hierarchy_for_export(resourceid)
        return self._serialize_as_skos(schemes, concepts, format)

    def _serialize_as_skos(self, schemes, concepts, format):
        rdflib_format = SKOS_FORMATS[format]
        scheme_triples = {
            scheme.resourceinstanceid: build_triples_for_resource(scheme)
            for scheme in schemes
        }
        concept_triples = {
            concept.resourceinstanceid: build_triples_for_resource(concept)
            for concept in concepts
        }

        if len(scheme_triples) == 0 and len(concept_triples) == 0:
            error = _("The thesaurus could not be mapped to triples for export.")
            self._handle_error(error)
            return []

        resource_uri_map = self._build_export_uri_map(scheme_triples, concept_triples)

        writer = SKOSWriter()
        rdf_graph = writer.write_skos_from_triples(
            scheme_triples, concept_triples, resource_uri_map=resource_uri_map
        )
        serialized = rdf_graph.serialize(format=rdflib_format)

        file_name = self._make_filename(format)
        if isinstance(serialized, str):
            serialized = serialized.encode("utf-8")
        return [{"name": file_name, "content": serialized}]

    def _build_export_uri_map(self, scheme_triples, concept_triples):
        """Resolve public URIs for every resource in the export and everything it links to."""
        subject_ids = {str(resource_id) for resource_id in scheme_triples}
        subject_ids |= {str(resource_id) for resource_id in concept_triples}
        referenced_ids = set()
        for triples in (*scheme_triples.values(), *concept_triples.values()):
            referenced_ids |= collect_referenced_resource_ids(triples)
        return build_resource_uri_map(subject_ids | referenced_ids)

    def _count_concepts_for_export(self, resourceid):
        graph_id = (
            ResourceInstance.objects.filter(pk=resourceid)
            .values_list("graph_id", flat=True)
            .first()
        )
        if graph_id is None:
            return None

        if str(graph_id) == const.SCHEMES_GRAPH_ID:
            part_of_scheme_node = const.CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID
            return (
                TileModel.objects.filter(
                    nodegroup_id=part_of_scheme_node,
                    **{
                        f"data__{part_of_scheme_node}__contains": [
                            {"resourceId": str(resourceid)}
                        ]
                    },
                )
                .values("resourceinstance_id")
                .distinct()
                .count()
            )

        if str(graph_id) == const.CONCEPTS_GRAPH_ID:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    WITH RECURSIVE concept_and_descendants(concept_id) AS (
                        SELECT %(root_concept_id)s::uuid
                        UNION
                        SELECT narrower_tile.resourceinstanceid
                          FROM tiles narrower_tile
                          JOIN concept_and_descendants broader
                            ON narrower_tile.nodegroupid = %(nodegroup_id)s::uuid
                           AND (narrower_tile.tiledata -> %(broader_node_id)s)
                               @> jsonb_build_array(
                                   jsonb_build_object(
                                       'resourceId', broader.concept_id::text
                                   )
                               )
                    )
                    SELECT count(*) FROM concept_and_descendants
                    """,
                    {
                        "root_concept_id": str(resourceid),
                        "nodegroup_id": const.CLASSIFICATION_STATUS_NODEGROUP,
                        "broader_node_id": const.CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID,
                    },
                )
                return cursor.fetchone()[0]

        return None

    def _get_resource_ids_for_export(self, resourceid):
        """
        Return (scheme_ids, concept_ids) for use with core Arches export formats.
        For a full hierarchy, scheme_ids contains the scheme and concept_ids has all
        its concepts. For a partial hierarchy rooted at a concept, scheme_ids is empty
        and concept_ids contains the root plus all descendants.
        """
        schemes = ResourceTileTree.get_tiles(
            graph_slug="scheme", resource_ids=[resourceid]
        )
        if len(schemes) > 0:
            self.export_name = get_display_label(resourceid)
            concepts = ResourceTileTree.get_tiles(graph_slug="concept").filter(
                part_of_scheme__id=resourceid
            )
            scheme_ids = [str(resourceid)]
            concept_ids = [str(c.resourceinstanceid) for c in concepts]
            return scheme_ids, concept_ids
        else:
            root_concept = ResourceTileTree.get_tiles(
                graph_slug="concept", resource_ids=[resourceid]
            ).first()
            if root_concept is None:
                error = _(
                    "The selected resource could not be found and cannot be exported."
                )
                self._handle_error(error)
                return [], []
            part_of_scheme = root_concept.aliased_data.part_of_scheme
            if not part_of_scheme:
                error = _(
                    "The selected concept is not part of a Scheme and cannot be exported."
                )
                self._handle_error(error)
                return [], []
            scheme_id = part_of_scheme.aliased_data.part_of_scheme.pk
            self.export_name = get_display_label(resourceid)

            concept_builder = ConceptBuilder()
            all_ids = {str(resourceid)}
            potential_descendants = ResourceTileTree.get_tiles(
                graph_slug="concept"
            ).filter(part_of_scheme__id=str(scheme_id))
            for concept in potential_descendants:
                paths = concept_builder.find_paths_to_root([], str(concept.pk))
                for path in paths:
                    if resourceid in path:
                        all_ids.add(str(concept.pk))
                        break
            return [], list(all_ids)

    def _export_as_arches_rdf(self, scheme_ids, concept_ids):
        """
        Export scheme and concept resources as Arches RDF/XML using the core
        RdfWriter, which serialises tile data using each node's ontology class
        and the CIDOC-CRM property mappings stored in the graph model.
        """
        from rdflib import ConjunctiveGraph

        merged = ConjunctiveGraph()

        if scheme_ids:
            writer = RdfWriter(format="pretty-xml")
            writer.get_tiles(resourceinstanceids=scheme_ids)
            merged += writer.get_rdf_graph()

        if concept_ids:
            writer = RdfWriter(format="pretty-xml")
            writer.get_tiles(resourceinstanceids=concept_ids)
            merged += writer.get_rdf_graph()

        serialized = merged.serialize(format="pretty-xml")
        if isinstance(serialized, str):
            serialized = serialized.encode("utf-8")

        file_name = self._make_filename("rdf")
        return [{"name": file_name, "content": serialized}]

    def _export_as_tilecsv(self, scheme_ids, concept_ids):
        """
        Export scheme and concept resources as Arches TileCSV format using the
        core TileCsvWriter. Each nodegroup card becomes a separate CSV file,
        all bundled together in the output ZIP. Scheme and concept graphs share
        card names (e.g. "Label"), so their CSVs are namespaced under separate
        "scheme/" and "concept/" folders to avoid filename collisions in the ZIP.
        """
        output_files = []

        def collect_csvs(resource_ids, folder):
            writer = TileCsvWriter()
            for exported_file in writer.write_resources(
                resourceinstanceids=resource_ids
            ):
                content = exported_file["outputfile"].getvalue()
                if isinstance(content, str):
                    content = content.encode("utf-8")
                output_files.append(
                    {"name": f"{folder}/{exported_file['name']}", "content": content}
                )

        if scheme_ids:
            collect_csvs(scheme_ids, "scheme")

        if concept_ids:
            collect_csvs(concept_ids, "concept")

        return output_files

    def _export_as_jsonld(self, scheme_ids, concept_ids):
        """Export scheme and concept resources as JSON-LD using the core
        JsonLdWriter. The core writer requires one resource at a time, so
        resources are serialised in parallel via a thread pool. DB I/O
        releases the GIL, allowing genuine concurrency across threads.
        """
        all_resource_ids = list(scheme_ids) + list(concept_ids)

        def process_resource(rid):
            writer = JsonLdWriter()
            return writer.build_json(resourceinstanceids=[rid])

        with ThreadPoolExecutor(max_workers=min(len(all_resource_ids), 8)) as executor:
            documents = list(executor.map(process_resource, all_resource_ids))

        if len(documents) == 1:
            output = json.dumps(documents[0], indent=2, sort_keys=True)
        else:
            output = json.dumps(documents, indent=2, sort_keys=True)

        if isinstance(output, str):
            output = output.encode("utf-8")

        file_name = self._make_filename("jsonld")
        return [{"name": file_name, "content": output}]

    def _save_files_as_zip(self, output_files, filename=None):
        """Bundle a list of {name, content} dicts into a ZIP TempFile."""
        if filename:
            zip_name = filename if filename.endswith(".zip") else f"{filename}.zip"
        else:
            base = slugify(self.export_name, separator="_", lowercase=False)
            timestamp = slugify(str(datetime.now()))
            zip_name = f"{base}_{timestamp}.zip"
        zip_stream = BytesIO()
        with zipfile.ZipFile(zip_stream, "w") as zf:
            for f in output_files:
                zf.writestr(f["name"], f["content"])
        zip_file = TempFile(source="lingo_resource_exporter")
        zip_file.path.save(zip_name, zip_stream)
        return zip_file

    def _finalize_export(self, file):
        """Update the load event, notify the user, and return the success response."""
        if file:
            zip_filename = os.path.basename(file.path.name)
            file_url = os.path.join(settings.MEDIA_URL, zip_filename)
            existing_details = json.loads(self.load_event.load_details)
            file_details = {
                "name": zip_filename,
                "url": file_url,
                "fileid": str(file.fileid),
            }
            load_details = {
                **existing_details,
                "file": file_details,
                # The Bulk Data Manager shows this as the exported thesaurus.
                "scheme_name": self.export_name,
            }
            self.load_event.complete = True
            self.load_event.successful = True
            self.load_end_time = datetime.now()
            self.load_event.status = (
                "indexed"  # in BDM UI, 'indexed' maps to 'completed'
            )
            self.load_event.load_details = json.dumps(load_details)
            self.load_event.save()

            # Always notify user of completion
            msg = _("{name} export completed").format(name=self.export_name)
            # TODO: add notification type for Lingo exports
            notify_completion(msg, self.user, context={"files": [file_details]})

            return {
                "success": True,
                "status": const.EXPORT_STATUS_COMPLETE,
                "file": file_details,
                "data": {
                    "message": "success",
                    "load_details": json.dumps(self.load_event.load_details),
                },
            }
        else:
            error = _("File could not be saved.")
            return self._handle_error(error)

    def gather_hierarchy_for_export(self, resourceid):
        """
        Depending on whether the resourceid provided is a scheme or a concept,
        we're either exporting a full hierarchy or a partial hierarchy.
        If we're exporting a partial hierarchy, we need to map the root concept to
        `SKOS:ConceptScheme` and its children as `SKOS:HasTopConcept`'s
        """
        schemes = ResourceTileTree.get_tiles(
            graph_slug="scheme", resource_ids=[resourceid]
        )
        #  Full Hierarchy Export
        if len(schemes) > 0:
            concepts = ResourceTileTree.get_tiles(graph_slug="concept").filter(
                part_of_scheme__id=resourceid
            )
            self.export_name = get_display_label(resourceid)
        # Partial Hierarchy Export
        else:
            root_concept = ResourceTileTree.get_tiles(
                graph_slug="concept", resource_ids=[resourceid]
            ).first()
            if root_concept is None:
                error = _(
                    "The selected resource could not be found and cannot be exported."
                )
                return self._handle_error(error)
            part_of_scheme = root_concept.aliased_data.part_of_scheme
            if not part_of_scheme:
                error = _(
                    "The selected concept is not part of a Scheme and cannot be exported."
                )
                return self._handle_error(error)
            else:
                scheme_id = part_of_scheme.aliased_data.part_of_scheme.pk

            self.export_name = get_display_label(resourceid)

            # use ConceptBuilder to identify correct hierarchy to export
            concept_builder = ConceptBuilder()
            direct_descendants = set()
            indirect_descendants = set()
            # concepts can only be part of one scheme, so we can filter by scheme here
            potential_descendants = ResourceTileTree.get_tiles(
                graph_slug="concept"
            ).filter(part_of_scheme__id=str(scheme_id))
            for concept in potential_descendants:
                # direct descendants will need to be marked as top concepts
                parents_of_potential_descendants = (
                    concept.aliased_data.classification_status
                )
                for parent in parents_of_potential_descendants:
                    if (
                        root_concept.pk
                        == parent.aliased_data.classification_status_ascribed_classification.pk
                    ):
                        direct_descendants.add(concept)
                # indirect descendants do not need to mapped before export
                if concept not in direct_descendants:
                    paths = concept_builder.find_paths_to_root([], str(concept.pk))
                    for path in paths:
                        if resourceid in path:
                            indirect_descendants.add(concept)
                            break

            # CAUTION: below are only temporary modifications to the in-memory objects
            # for the purpose of export. These changes are NOT saved to the database.

            # Remove relationships held by root concept that do not apply to ConceptScheme
            del root_concept.aliased_data.part_of_scheme
            del root_concept.aliased_data.top_concept_of
            del root_concept.aliased_data.classification_status
            del root_concept.aliased_data.relation_status
            schemes = [root_concept]
            root_concept_instance = ResourceInstance.objects.get(pk=root_concept.pk)

            concepts = []
            for concept in direct_descendants:
                # mark direct descendants as top concepts & remove their parentage
                concept.aliased_data.part_of_scheme = root_concept_instance
                concept.aliased_data.top_concept_of = root_concept_instance
                concept.aliased_data.classification_status = []
                concepts.append(concept)
            for concept in indirect_descendants:
                # indirect descendants only need their scheme relationship set
                concept.aliased_data.part_of_scheme = root_concept_instance
                concepts.append(concept)

        return schemes, concepts

    def gather_concepts_for_export(self, concept_ids):
        """Return the concepts, and the schemes they belong to, so a concept
        set or search exports as valid SKOS. Only the concepts in the export
        are written as each scheme's top concepts."""
        concepts = [
            concept
            for batch_of_ids in batched(concept_ids, CONCEPT_FETCH_BATCH_SIZE)
            for concept in ResourceTileTree.get_tiles(
                graph_slug="concept", resource_ids=batch_of_ids
            )
        ]
        scheme_ids = sorted(set(get_scheme_ids_for_concepts(concept_ids).values()))
        schemes = (
            list(
                ResourceTileTree.get_tiles(graph_slug="scheme", resource_ids=scheme_ids)
            )
            if scheme_ids
            else []
        )
        return schemes, concepts

    def _handle_error(self, error, http_status=HTTPStatus.INTERNAL_SERVER_ERROR):
        self.load_event.status = "failed"
        self.load_event.error_message = str(error)
        self.load_event.save()
        logger.error(error)
        if hasattr(self, "user"):
            export_name = getattr(self, "export_name", "")
            message = (
                _("{name} export failed").format(name=export_name)
                if export_name
                else _("Export failed")
            )
            if error:
                message = f"{message}: {error}"
            notify_completion(message, self.user)
        return {"success": False, "message": error, "http_status": http_status}

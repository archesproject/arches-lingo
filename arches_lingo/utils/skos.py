import logging
import csv
import re
import uuid
from collections import defaultdict
from urllib.parse import urlsplit
from django.db.models import Q
from rdflib import Literal, Namespace, RDF, URIRef
from rdflib.namespace import SKOS, DCTERMS, OWL
from rdflib.graph import Graph
from arches.app.models import models
from arches.app.models.system_settings import settings

from arches.extensions.controlled_lists.utils.skos import SKOSReader
from arches.extensions.controlled_lists.models import List, ListItem

from arches_lingo.etl_modules.migrate_to_lingo import LingoResourceImporter
from arches_lingo.utils.skos_reimport import find_resource_ids_by_subject_uri
import arches_lingo.const as const
from arches_lingo.utils.skos_import_report import SkosImportReport

logger = logging.getLogger(__name__)

# define the ARCHES namespace
ARCHES = Namespace(settings.ARCHES_NAMESPACE_FOR_DATA_EXPORT)

# rdflib's SKOS only builds terms the SKOS spec defines, but Arches RDM also
# writes relation types such as skos:inverseOf into the skos namespace
OPEN_SKOS_NAMESPACE = Namespace(str(SKOS))

# e.g. http://vocab.getty.edu/ontology#aat2285_practiced-studied_by. The
# «related properties» controlled list stores these URIs as its item
# identifiers, so a predicate resolves to the relation type to record.
GVP_TYPED_RELATION_PREFIX = "http://vocab.getty.edu/ontology#aat"
VALID_LOCAL_NAME_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*")
PREDICATE_NAMESPACES = (str(SKOS), str(ARCHES), str(DCTERMS))
IDENTIFIER_TYPE_LIST_IDS = frozenset(
    {const.IDENTIFIER_TYPES_LIST_ID, const.SCHEME_IDENTIFIER_TYPES_LIST_ID}
)
# Lingo's reference data names each SKOS predicate it has no SKOS URI for (such
# as "description") by its English prefLabel, whatever languages are loaded.
PREDICATE_LOCAL_NAME_LANGUAGE = "en"
DEFAULT_CONCEPT_TYPE_LABEL = "concept"


def normalize_concept_type_uri(uri):
    """Getty publishes a concept at .../aat/<id> and its web page at
    .../page/aat/<id>. The term types list stores the page form, so a file may
    use either one.
    """
    return (
        str(uri).rstrip("/").replace("://vocab.getty.edu/page/", "://vocab.getty.edu/")
    )


# Statements the reader acts on without turning them into a tile of their own,
# so they are not reported as skipped. owl:sameAs comes from Lingo's own export,
# linking a public URI to the resource it was minted for.
IMPLICITLY_IMPORTED_PREDICATES = frozenset(
    {RDF.type, SKOS.inScheme, SKOS.topConceptOf, OWL.sameAs}
)

# Objects that name another scheme or concept, which may be one that exists
# already rather than one in the file.
RESOURCE_REFERENCE_PREDICATES = (
    SKOS.hasTopConcept,
    SKOS.topConceptOf,
    SKOS.broader,
    SKOS.narrower,
    SKOS.related,
)


def find_subject_uris_to_resolve(graph):
    """Return every scheme and concept URI the file describes or refers to."""
    subject_uris = {
        str(subject)
        for subject in (
            *graph.subjects(RDF.type, SKOS.ConceptScheme),
            *graph.subjects(SKOS.inScheme, None),
        )
    }
    subject_uris.update(
        str(referenced_resource)
        for _subject, predicate, referenced_resource in graph
        if isinstance(referenced_resource, URIRef)
        and (
            predicate in RESOURCE_REFERENCE_PREDICATES
            or str(predicate).startswith(GVP_TYPED_RELATION_PREFIX)
        )
    )
    return subject_uris


def find_same_as_resource_ids(graph):
    """Return {subject URI: resource id} for each `owl:sameAs <ARCHES/uuid>`."""
    arches_namespace = str(ARCHES)
    same_as_resource_ids = {}
    for subject, same_as in graph.subject_objects(OWL.sameAs):
        if not str(same_as).startswith(arches_namespace):
            continue
        try:
            same_as_resource_ids[str(subject)] = uuid.UUID(
                str(same_as).removeprefix(arches_namespace)
            )
        except ValueError:
            continue
    return same_as_resource_ids


def can_serialize_as_predicate(uri):
    """RDF/XML can only write a predicate it can split into a prefix and an XML name."""
    try:
        Graph().namespace_manager.compute_qname_strict(uri)
    except ValueError:
        return False
    return True


def subject_uri_for(resource_id, resource_uri_map=None):
    """Return the canonical RDF subject URI for a resource.

    Prefers the resource's minted public URI (a stable, resolvable identifier);
    falls back to the UUID-based ARCHES data-export URI when no public URI exists.
    """
    if resource_uri_map:
        public_uri = resource_uri_map.get(str(resource_id))
        if public_uri:
            return URIRef(public_uri)
    return ARCHES[str(resource_id)]


def is_absolute_uri(value):
    parsed = urlsplit(str(value).strip())
    return bool(parsed.scheme and (parsed.netloc or parsed.path))


def load_pinned_resource_ids(csv_path):
    """Load a {subject_uri: resourceinstanceid} map from a two-column CSV.

    Used to keep resource ids stable across a re-import. The SKOS importer
    otherwise derives ids with uuid5 from a namespace generated fresh on every
    run, so re-importing an unchanged concept would still mint a new id and
    orphan anything pointing at the old one. Supplying the ids a previous load
    assigned keeps surviving resources on their existing ids; anything absent
    from the map falls through to the normal uuid5 derivation and gets a new
    one.

    The CSV must have a header row and its first two columns must be the
    subject URI and the resource id, in that order.
    """
    pinned_ids = {}
    with open(csv_path, newline="", encoding="utf-8") as csv_file:
        reader = csv.reader(csv_file)
        next(reader, None)  # header
        for row in reader:
            if len(row) < 2:
                continue
            subject_uri, resource_id = row[0].strip(), row[1].strip()
            if not subject_uri or not resource_id:
                continue
            try:
                pinned_ids[subject_uri] = uuid.UUID(resource_id)
            except ValueError:
                logger.warning(
                    "Ignoring unparseable resource id %r for %s",
                    resource_id,
                    subject_uri,
                )
    return pinned_ids


class SKOSReader(SKOSReader):
    """
    Extends the SKOSReader class from Arches Controlled Lists to import RDF graphs as Lingo resources.
    """

    def __init__(self):
        super().__init__()
        self.schemes = []
        self.concepts = []
        self.relations = defaultdict(list)
        self.prefLabel_valuetype = models.DValueType.objects.get(valuetype="prefLabel")
        self._gvp_relation_type_lookup = None
        self._concept_type_lookup = None
        self.import_report = SkosImportReport()

    def generate_uuidv5_from_subject(self, baseuuid, subject):
        """Reuse a previously assigned resource id when one is known.

        A pinned id wins, then the id of the existing resource the subject
        describes (see find_resource_ids_by_subject_uri), so re-importing a
        file, or Lingo's own export, updates those resources rather than
        duplicating them. Otherwise falls back to the inherited derivation,
        which extracts an embedded UUID if the subject URI contains one, else
        derives a uuid5.
        """
        pinned_id = getattr(self, "pinned_resource_ids", {}).get(str(subject))
        if pinned_id is not None:
            return pinned_id
        existing_id = getattr(self, "existing_resource_ids_by_subject", {}).get(
            str(subject)
        )
        if existing_id is not None:
            return existing_id
        return super().generate_uuidv5_from_subject(baseuuid, subject)

    def _get_gvp_relation_type_lookup(self):
        """Return a {gvp_predicate_uri: list_item_id_str} mapping built from
        the related_properties controlled list.  The lookup is built lazily on
        first call and cached; an empty dict is returned when the controlled
        list is not yet loaded so the import still succeeds without type data."""
        if self._gvp_relation_type_lookup is not None:
            return self._gvp_relation_type_lookup
        try:
            self._gvp_relation_type_lookup = {
                item.uri: str(item.id)
                for item in ListItem.objects.filter(
                    list_id=const.RELATED_PROPERTIES_LIST_ID,
                    uri__startswith=GVP_TYPED_RELATION_PREFIX,
                )
            }
        except Exception:
            logger.warning(
                "Could not load related_properties controlled list; "
                "typed GVP relation types will not be set on import."
            )
            self._gvp_relation_type_lookup = {}
        return self._gvp_relation_type_lookup

    def _get_concept_type_lookup(self):
        """Return {normalized term type URI: list_item_id_str}, built on first use."""
        if self._concept_type_lookup is None:
            self._concept_type_lookup = {
                normalize_concept_type_uri(item.uri): str(item.id)
                for item in ListItem.objects.filter(
                    list_id=const.CONCEPT_TYPE_LIST_ID
                ).exclude(uri="")
            }
        return self._concept_type_lookup

    def extract_concepts_from_skos_for_lingo_import(
        self,
        graph,
        overwrite_options="overwrite",
        import_identifiers=False,
        pinned_resource_ids=None,
    ):
        baseuuid = uuid.uuid4()
        self.import_identifiers = import_identifiers
        self.pinned_resource_ids = pinned_resource_ids or {}
        self.existing_resource_ids_by_subject = (
            find_resource_ids_by_subject_uri(
                find_subject_uris_to_resolve(graph),
                same_as_resource_ids_by_subject_uri=find_same_as_resource_ids(graph),
            )
            if isinstance(graph, Graph)
            else {}
        )
        self.allowed_languages = {}
        for lang in models.Language.objects.all():
            self.allowed_languages[lang.code] = lang
        self.default_lang = settings.LANGUAGE_CODE

        if isinstance(graph, Graph):

            # Create lookups for valuetypes used during Concept processing
            value_types = models.DValueType.objects.all()
            skos_value_types = value_types.filter(
                Q(namespace="skos") | Q(namespace="arches")
            )
            skos_note_and_label_types = skos_value_types.filter(
                Q(category="note") | Q(category="label")
            )
            self.skos_value_types = skos_value_types.values_list("valuetype", flat=True)
            self.skos_note_and_label_types = skos_note_and_label_types.values_list(
                "valuetype", flat=True
            )
            self.dcterms_value_types = value_types.filter(
                namespace="dcterms"
            ).values_list("valuetype", flat=True)
            self.match_types = models.DRelationType.objects.filter(
                category="Mapping Properties"
            ).values_list("relationtype", flat=True)

            imported_concept_subjects = set()

            ### Schemes ###
            top_concept_mock_tiles = {}
            isScheme = True
            for scheme, v, o in graph.triples((None, RDF.type, SKOS.ConceptScheme)):
                scheme_pk = self.generate_uuidv5_from_subject(baseuuid, scheme)

                new_scheme = {
                    "resourceinstanceid": scheme_pk,
                    "legacyid": str(scheme),
                    "type": "Scheme",
                    "tile_data": [],
                }

                for predicate, object in graph.predicate_objects(scheme):
                    predicate_str = (
                        predicate.replace(str(ARCHES), "")
                        .replace(str(SKOS), "")
                        .replace(str(DCTERMS), "")
                    )

                    if (
                        predicate_str in self.dcterms_value_types
                        or predicate_str in self.skos_note_and_label_types
                    ):
                        mock_tile = self.map_predicate_object_to_mock_tile(
                            object, predicate_str, isScheme
                        )
                        if isinstance(mock_tile, list):
                            new_scheme["tile_data"].extend(mock_tile)
                        elif mock_tile:
                            new_scheme["tile_data"].append(mock_tile)
                        else:
                            self._record_skipped_statement(graph, predicate)

                    elif predicate == SKOS.hasTopConcept:
                        top_concept_id = self.generate_uuidv5_from_subject(
                            baseuuid, object
                        )
                        top_concept_mock_tile = (
                            LingoResourceImporter.create_mock_tile_from_relationship(
                                {
                                    "resourceId": scheme_pk,
                                    "node_alias": "top_concept_of",
                                    "nodegroup_alias": "top_concept_of",
                                    "resourceinstanceid": top_concept_id,
                                }
                            )
                        )
                        top_concept_mock_tiles[top_concept_id] = top_concept_mock_tile
                    else:
                        self._record_skipped_statement(graph, predicate)

                if "appellative_status" not in [
                    key for val in new_scheme["tile_data"] for key in val.keys()
                ]:
                    mock_tile = self.map_predicate_object_to_mock_tile(
                        str(scheme), "prefLabel", isScheme
                    )
                    if mock_tile:
                        new_scheme["tile_data"].append(mock_tile)

                self.schemes.append(new_scheme)

                ### Concepts ###
                isScheme = False
                for concept, v, o in graph.triples((None, SKOS.inScheme, scheme)):
                    imported_concept_subjects.add(concept)
                    concept_pk = self.generate_uuidv5_from_subject(baseuuid, concept)
                    new_concept = {
                        "resourceinstanceid": concept_pk,
                        "legacyid": str(concept),
                        "type": "Concept",
                        "tile_data": [],
                    }
                    concept_type = None

                    if top_concept_mock_tiles.get(concept_pk):
                        new_concept["tile_data"].append(
                            top_concept_mock_tiles.get(concept_pk)
                        )
                        new_concept["is_top_concept"] = True

                    mock_tile = (
                        LingoResourceImporter.create_mock_tile_from_relationship(
                            {
                                "resourceId": scheme_pk,
                                "node_alias": "part_of_scheme",
                                "nodegroup_alias": "part_of_scheme",
                                "resourceinstanceid": concept_pk,
                            }
                        )
                    )
                    if mock_tile:
                        new_concept["tile_data"].append(mock_tile)

                    for predicate, object in graph.predicate_objects(concept):
                        if predicate == DCTERMS.description:
                            # Cast dcterms:description to scopeNote (same behavior in RDM)
                            predicate_str = "scopeNote"
                        else:
                            predicate_str = (
                                predicate.replace(str(ARCHES), "")
                                .replace(str(SKOS), "")
                                .replace(str(DCTERMS), "")
                            )

                        if predicate == SKOS.topConceptOf and not new_concept.get(
                            "is_top_concept"
                        ):
                            # SKOS.topConceptOf is the inverse of SKOS.hasTopConcept.
                            # Some thesauri (e.g. Getty AAT) only declare this on the
                            # concept side rather than using hasTopConcept on the scheme.
                            # Guard against thesauri that declare both hasTopConcept on
                            # the scheme and topConceptOf on the concept, which would
                            # cause cardinality issues.
                            scheme_of_top_concept_pk = (
                                self.generate_uuidv5_from_subject(baseuuid, object)
                            )
                            top_concept_mock_tile = LingoResourceImporter.create_mock_tile_from_relationship(
                                {
                                    "resourceId": scheme_of_top_concept_pk,
                                    "node_alias": "top_concept_of",
                                    "nodegroup_alias": "top_concept_of",
                                    "resourceinstanceid": concept_pk,
                                }
                            )
                            new_concept["tile_data"].append(top_concept_mock_tile)
                            new_concept["is_top_concept"] = True
                        elif predicate in [
                            SKOS.broader,
                            SKOS.narrower,
                            SKOS.related,
                        ]:
                            related_concept_id = self.generate_uuidv5_from_subject(
                                baseuuid, object
                            )
                            if predicate == SKOS.broader:
                                relationship = {
                                    "resourceId": related_concept_id,
                                    "node_alias": "classification_status_ascribed_classification",
                                    "nodegroup_alias": "classification_status",
                                }
                                resourceinstanceid = concept_pk
                            elif predicate == SKOS.narrower:
                                relationship = {
                                    "resourceId": concept_pk,
                                    "node_alias": "classification_status_ascribed_classification",
                                    "nodegroup_alias": "classification_status",
                                }
                                resourceinstanceid = related_concept_id
                            elif predicate == SKOS.related:
                                # Saved on the concept that states the link, as
                                # the related concept may not be in the file.
                                relationship = {
                                    "resourceId": related_concept_id,
                                    "node_alias": "relation_status_ascribed_comparate",
                                    "nodegroup_alias": "relation_status",
                                }
                                resourceinstanceid = concept_pk
                            mock_tile = LingoResourceImporter.create_mock_tile_from_relationship(
                                relationship
                            )
                            self.relations[resourceinstanceid].append(mock_tile)
                        elif str(predicate).startswith(GVP_TYPED_RELATION_PREFIX):
                            # These relations are directional ("practiced/studied
                            # by"), and SKOSWriter exports a relation_status tile
                            # with its own concept as the subject, so the tile
                            # has to go on the subject concept for a round trip
                            # to read the same way the source did.
                            related_concept_id = self.generate_uuidv5_from_subject(
                                baseuuid, object
                            )
                            relation_type_id = self._get_gvp_relation_type_lookup().get(
                                str(predicate)
                            )
                            typed_relation_mock_tile = {
                                "relation_status": {
                                    "relation_status_ascribed_comparate": {
                                        "resourceId": str(related_concept_id),
                                        "relationship": const.RELATION_STATUS_ASCRIBED_COMPARATE_ONTOLOGY_PROPERTY,
                                        "resourceXresourceId": "",
                                        "inverseRelationship": "",
                                    }
                                }
                            }
                            if relation_type_id:
                                typed_relation_mock_tile["relation_status"][
                                    "relation_status_ascribed_relation"
                                ] = relation_type_id
                            else:
                                logger.debug(
                                    "No list item found for GVP relation predicate %s;"
                                    " relation_status_ascribed_relation will be null.",
                                    predicate,
                                )
                            self.relations[concept_pk].append(typed_relation_mock_tile)
                        elif predicate in [
                            SKOS.broadMatch,
                            SKOS.closeMatch,
                            SKOS.exactMatch,
                            OPEN_SKOS_NAMESPACE.inverseOf,
                            SKOS.mappingRelation,
                            SKOS.narrowMatch,
                            SKOS.relatedMatch,
                        ]:
                            matched_URI = self.resolve_match_comparate(graph, object)
                            if matched_URI:
                                mock_tile = self.map_predicate_object_to_mock_tile(
                                    matched_URI, predicate_str, isScheme
                                )
                                if isinstance(mock_tile, list):
                                    new_concept["tile_data"].extend(mock_tile)
                                elif mock_tile:
                                    new_concept["tile_data"].append(mock_tile)
                            else:
                                self.import_report.unresolved_match_count += 1
                        elif predicate == DCTERMS.type:
                            # The type node holds one term type, so the first
                            # one the term types list recognizes wins.
                            recognized_concept_type = (
                                self._get_concept_type_lookup().get(
                                    normalize_concept_type_uri(object)
                                )
                            )
                            if recognized_concept_type is None:
                                self.import_report.unrecognized_concept_type_counts[
                                    str(object)
                                ] += 1
                            concept_type = concept_type or recognized_concept_type
                        else:
                            mock_tile = self.map_predicate_object_to_mock_tile(
                                object, predicate_str, isScheme
                            )
                            if isinstance(mock_tile, list):
                                new_concept["tile_data"].extend(mock_tile)
                            elif mock_tile:
                                new_concept["tile_data"].append(mock_tile)
                            else:
                                self._record_skipped_statement(graph, predicate)

                    type_tile = {
                        "type": {
                            "type": concept_type or DEFAULT_CONCEPT_TYPE_LABEL,
                            "type_metatype": "classification",
                        }
                    }
                    new_concept["tile_data"].append(type_tile)
                    new_concept["has_stated_type"] = concept_type is not None

                    self.concepts.append(new_concept)

            # Map relationships to their respective concept resources
            for concept in self.concepts:
                if self.relations.get(concept["resourceinstanceid"]):
                    concept["tile_data"].extend(
                        self.relations.get(concept["resourceinstanceid"])
                    )

            self.import_report.collection_count = len(
                set(graph.subjects(RDF.type, SKOS.Collection))
            )
            self.import_report.collection_member_count = len(
                list(graph.triples((None, SKOS.member, None)))
            )
            self.import_report.concepts_outside_schemes_count = len(
                set(graph.subjects(RDF.type, SKOS.Concept)) - imported_concept_subjects
            )

            return self.schemes, self.concepts

    def resolve_match_comparate(self, graph, matched_resource):
        """Return the URI a match predicate points to, or None to skip it.

        Arches RDM exports describe the matched concept and give its URI as a
        dcterms:identifier wrapped in a JSON value, so that wins when it is a
        URI. Otherwise a plain
        reference such as <skos:closeMatch rdf:resource="..."/> is its own URI:
        Lingo's export gives a concept the number Publish assigned it as its
        dcterms:identifier, which must not replace the URI of a concept matched
        in the same file.
        """
        identifier = graph.value(matched_resource, DCTERMS.identifier)
        if identifier is not None:
            identifier = self.unwrapJsonLiteral(identifier)["value"]
            if is_absolute_uri(identifier):
                return str(identifier)
        if isinstance(matched_resource, URIRef):
            return str(matched_resource)
        logger.warning("Skipping match whose target is not a URI: %s", matched_resource)
        return None

    def _record_skipped_statement(self, graph, predicate):
        if predicate in IMPLICITLY_IMPORTED_PREDICATES:
            return
        try:
            prefix, _namespace, local_name = graph.namespace_manager.compute_qname(
                predicate, generate=False
            )
            predicate_name = f"{prefix}:{local_name}"
        except (KeyError, ValueError):
            # No prefix is bound for the namespace, so name it in full.
            predicate_name = str(predicate)
        self.import_report.skipped_predicate_counts[predicate_name] += 1

    def language_exists(self, rdf_tag, allowed_languages):
        """
        Override the parent implementation to fix two issues with extended BCP-47
        language tags (e.g. zh-latn-pinyin-x-notone):

        1. Case mismatch: arches core's capitalize_region() uppercases only the
           second subtag ('zh-latn-...' → 'zh-LATN-...'), but Language records
           stored from ensure_aat_languages.py use fully lower-case codes.  A
           case-insensitive pre-check avoids calling get_language_info when the
           language is already in the database under a differently-cased key.

        2. Unknown BCP-47 tags: Django's get_language_info() raises KeyError for
           any tag it does not recognise.  When the parent would raise, we create
           a minimal Language record and return False so the caller refreshes its
           allowed_languages cache.
        """
        if not (
            hasattr(rdf_tag, "language")
            and rdf_tag.language is not None
            and rdf_tag.language.strip() != ""
        ):
            return True

        lower_code = rdf_tag.language.lower()
        if any(code.lower() == lower_code for code in allowed_languages):
            return True

        try:
            return super().language_exists(rdf_tag, allowed_languages)
        except KeyError:
            from arches.app.utils.i18n import capitalize_region

            newlang = models.Language()
            newlang.code = capitalize_region(rdf_tag.language)
            newlang.name = rdf_tag.language
            newlang.default_direction = "ltr"
            newlang.isdefault = False
            newlang.save()
            return False

    def map_predicate_object_to_mock_tile(
        self,
        object: str | dict,
        predicate: str,
        isScheme: bool = False,
    ) -> dict | list | None:
        if (
            predicate not in self.dcterms_value_types
            and predicate not in self.skos_value_types
            and predicate not in self.match_types
        ):
            return None

        object_lang = None
        if isinstance(object, dict):
            object_lang = object.get("language")
            if object_lang and not self.language_exists(object, self.allowed_languages):
                for lang in models.Language.objects.all():
                    self.allowed_languages[lang.code] = lang
        elif isinstance(object, Literal) and object.language:
            # rdflib Literal carries the language tag directly; extract it here
            # so the mock tile receives the correct language rather than falling
            # back to self.default_lang (which would assign English to every label).
            if not self.language_exists(object, self.allowed_languages):
                for lang in models.Language.objects.all():
                    self.allowed_languages[lang.code] = lang
            # Resolve to the key actually present in allowed_languages (the DB-stored
            # code may differ in case from the rdflib tag, e.g. 'zh-latn-...' vs
            # 'zh-LATN-...').  Fall back to the raw tag if not matched.
            lower_code = object.language.lower()
            object_lang = next(
                (code for code in self.allowed_languages if code.lower() == lower_code),
                object.language,
            )

        val = self.unwrapJsonLiteral(object)
        # A concept identifier is read as an exact match only when it is a URI:
        # Lingo's export writes the number Publish assigned each concept there.
        if (
            predicate == "identifier"
            and not self.import_identifiers
            and not is_absolute_uri(val["value"])
        ):
            return None
        mock_tile = {
            "id": val["value_id"],
            # An rdflib Literal never equals the str an existing tile holds, so
            # an unchanged value would read as changed and lose its sources.
            "value": str(val["value"]),
            "language_id": object_lang or self.default_lang,
            "valuetype_id": predicate,
        }
        mock_tile = LingoResourceImporter.create_mock_tile_from_value(
            mock_tile,
            isScheme=isScheme,
            import_identifiers=self.import_identifiers,
            lang_lookup=self.allowed_languages,
        )
        return mock_tile


class SKOSWriter:
    def write_skos_from_triples(
        self, schemes_triples, concepts_triples, resource_uri_map=None
    ):
        self.resource_uri_map = resource_uri_map or {}
        rdf_graph = Graph()
        rdf_graph.bind("skos", SKOS)
        rdf_graph.bind("dcterms", DCTERMS)
        rdf_graph.bind("arches", ARCHES)
        rdf_graph.bind("owl", OWL)

        self.language_lookup = {
            lang.name: lang.code for lang in models.Language.objects.all()
        }

        for scheme_id, triples in schemes_triples.items():
            rdf_scheme_id = subject_uri_for(scheme_id, self.resource_uri_map)
            rdf_graph.add((rdf_scheme_id, RDF.type, SKOS.ConceptScheme))
            self._add_uuid_sameas(rdf_graph, rdf_scheme_id, scheme_id)
            for triple in triples:
                predicates, object = self.extract_predicate_object(triple)
                if object is None:
                    continue
                for predicate in predicates:
                    rdf_graph.add((rdf_scheme_id, predicate, object))

        for concept_id, triples in concepts_triples.items():
            rdf_concept_id = subject_uri_for(concept_id, self.resource_uri_map)
            rdf_graph.add((rdf_concept_id, RDF.type, SKOS.Concept))
            self._add_uuid_sameas(rdf_graph, rdf_concept_id, concept_id)
            for triple in triples:
                predicates, object = self.extract_predicate_object(triple)
                if object is None:
                    continue
                for predicate in predicates:
                    if predicate == SKOS.hasTopConcept:
                        rdf_graph.add((object, SKOS.hasTopConcept, rdf_concept_id))
                    else:
                        rdf_graph.add((rdf_concept_id, predicate, object))

        return rdf_graph

    def _add_uuid_sameas(self, rdf_graph, subject, resource_id):
        """Link a public-URI subject back to its UUID-based ARCHES URI via owl:sameAs.

        This keeps the UUID form discoverable for consumers that only know the
        internal identifier. No-op when the subject already is the ARCHES URI.
        """
        arches_uri = ARCHES[str(resource_id)]
        if subject != arches_uri:
            rdf_graph.add((subject, OWL.sameAs, arches_uri))

    def extract_predicate_object(self, triple):
        # Some predicates are multivalue reference datatype fields, so process all predicates
        # as lists for ease of handling
        predicates = self.transform_predicate_values(
            triple.get("predicate"), triple.get("fallback_predicate")
        )

        object = triple.get("object")
        object_language = triple.get("object_language")
        if object_language:
            object = Literal(object, lang=object_language)
        elif triple.get("object_is_uri"):
            object = self.uri_reference_or_none(object)
        if isinstance(object, models.ResourceInstance):
            object = subject_uri_for(
                object.resourceinstanceid, getattr(self, "resource_uri_map", None)
            )
        if object is not None and not isinstance(object, (Literal, URIRef)):
            object = Literal(object)

        return predicates, object

    def uri_reference_or_none(self, object):
        """Return a URIRef for a match comparate, or None to skip an unusable value.

        Match/mapping comparates hold an external (or locally-resolvable) URI rather
        than a resource instance. An empty comparate or a value that is not an
        absolute URI is skipped instead of being emitted as a bogus URI reference.
        """
        if not object:
            return None
        object_string = str(object).strip()
        if not is_absolute_uri(object_string):
            logger.warning("Skipping non-URI match comparate: %s", object_string)
            return None
        return URIRef(object_string)

    def transform_predicate_values(self, predicate_references, fallback_predicate=None):
        # Checked before str, which URIRef subclasses: a full predicate URI is
        # written as given, not read as a local name in the skos namespace.
        if isinstance(predicate_references, URIRef):
            return [predicate_references]
        if isinstance(predicate_references, str):
            return [OPEN_SKOS_NAMESPACE[predicate_references]]
        elif isinstance(predicate_references, list):
            predicates = []
            for predicate_reference in predicate_references:
                predicate = self.reformat_predicate_based_on_namespace(
                    predicate_reference, fallback_predicate
                )
                if predicate is not None:
                    predicates.append(predicate)
            return predicates
        # A value with no type, such as an untyped identifier, has no predicate to
        # write, so it is left out rather than failing the whole resource.
        return []

    def reformat_predicate_based_on_namespace(self, predicate, fallback_predicate=None):
        """Return the RDF predicate for a type list item.

        The predicate is decided by the item's URI and list, never by whichever
        label happens to come first, so translated reference data exports the
        same way as English-only data. A type that gives no predicate every RDF
        format can write falls back to the generic SKOS property for the value
        (`fallback_predicate`, such as skos:note), or is skipped without one.
        """
        uri = predicate.uri
        if uri.startswith(PREDICATE_NAMESPACES):
            return URIRef(uri)
        # Typed relations keep their own predicate, the form import reads back
        # (see GVP_TYPED_RELATION_PREFIX).
        if uri.startswith(GVP_TYPED_RELATION_PREFIX):
            return URIRef(uri)
        if str(predicate.list_id) in IDENTIFIER_TYPE_LIST_IDS:
            return DCTERMS.identifier
        local_name = self.predicate_local_name(predicate)
        if local_name is not None:
            return OPEN_SKOS_NAMESPACE[local_name]
        if can_serialize_as_predicate(uri):
            return URIRef(uri)
        if fallback_predicate:
            logger.info(
                "Writing skos:%s for a type with no RDF predicate: %s",
                fallback_predicate,
                uri,
            )
            return OPEN_SKOS_NAMESPACE[fallback_predicate]
        logger.warning("Skipping a statement whose type has no RDF predicate: %s", uri)
        return None

    @staticmethod
    def predicate_local_name(predicate):
        for label in predicate.labels:
            if (
                label.valuetype_id == "prefLabel"
                and label.language_id == PREDICATE_LOCAL_NAME_LANGUAGE
                and VALID_LOCAL_NAME_PATTERN.fullmatch(label.value)
            ):
                return label.value
        return None

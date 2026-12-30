from django.utils.translation import gettext_lazy as _

EXPORT_STATUS_QUEUED = "queued"
EXPORT_STATUS_COMPLETE = "complete"
DELEGATED_TO_CELERY = "delegated_to_celery"


### Groups ###
LINGO_EDITOR_GROUP_NAME = "Lingo Editor"
LINGO_ADMIN_GROUP_NAME = "Lingo Admin"
LINGO_EXPORTER_GROUP_NAME = "Lingo Exporter"

### Fixtures ###
LINGO_FIXTURE_GRAPH_SLUGS = [
    "concept",
    "scheme",
    "digital_object_system",
    "person_system",
    "group",
    "textual_work",
]

### Concepts Model Nodes & Nodegroups ###
CONCEPTS_GRAPH_ID = "bf73e576-4888-11ee-8a8d-11afefc4bff7"

TOP_CONCEPT_OF_NODE_AND_NODEGROUP = "bf73e5b9-4888-11ee-8a8d-11afefc4bff7"

# classification_status
CLASSIFICATION_STATUS_NODEGROUP = "f3f7bbea-0eb9-11ef-93db-0a58a9feac02"
CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_NODEID = (
    "0b531a82-0eba-11ef-93db-0a58a9feac02"
)
CLASSIFICATION_STATUS_ASCRIBED_RELATION_NODEID = "70c66e14-0eba-11ef-93db-0a58a9feac02"
CLASSIFICATION_STATUS_TYPE_NODEID = "734ef3e4-0ebb-11ef-93db-0a58a9feac02"
CLASSIFICATION_STATUS_TYPE_METATYPE_NODEID = "8f32ed04-0ebb-11ef-93db-0a58a9feac02"
CLASSIFICATION_STATUS_ASSIGNMENT_ACTOR_NODEID = "d728d3ac-0ebc-11ef-93db-0a58a9feac02"
CLASSIFICATION_STATUS_ASSIGNMENT_OBJ_USED_NODEID = (
    "d728d49c-0ebc-11ef-93db-0a58a9feac02"
)
CLASSIFICATION_STATUS_ASSIGNMENT_TYPE_NODEID = "defdcb92-1771-11ef-b270-0a58a9feac02"
CLASSIFICATION_STATUS_TIMESPAN_END_OF_END_NODEID = (
    "c86ec544-0eba-11ef-93db-0a58a9feac02"
)
CLASSIFICATION_STATUS_TIMESPAN_BEGIN_OF_BEGIN_NODEID = (
    "f92a16de-0eba-11ef-93db-0a58a9feac02"
)

# type (concept type – e.g. guide term)
CONCEPT_TYPE_NODEGROUP = "74d4d2cc-0f5d-11ef-9493-0a58a9feac02"
CONCEPT_TYPE_NODEID = "74d4d2cc-0f5d-11ef-9493-0a58a9feac02"

# appellative_status
CONCEPT_NAME_NODEGROUP = "ab9fee9c-0eb6-11ef-93db-0a58a9feac02"
# appellative_status_ascribed_name_content
CONCEPT_NAME_CONTENT_NODE = "7357993a-0eb7-11ef-93db-0a58a9feac02"
# appellative_status_ascribed_name_language
CONCEPT_NAME_LANGUAGE_NODE = "a8ecaf54-0eb7-11ef-93db-0a58a9feac02"
# appellative_status_ascribed_relation
CONCEPT_NAME_TYPE_NODE = "1ddffab4-0eb8-11ef-93db-0a58a9feac02"

CONCEPTS_PART_OF_SCHEME_NODEGROUP_ID = "bf73e60a-4888-11ee-8a8d-11afefc4bff7"

# Associated Concepts Nodegroup and Nodes
RELATION_STATUS_NODEGROUP = "807ef412-0ebe-11ef-9493-0a58a9feac02"
RELATION_STATUS_ASCRIBED_COMPARATE_NODEID = "9a33fc0e-0ebe-11ef-9493-0a58a9feac02"
RELATION_STATUS_ASCRIBED_RELATION_NODEID = "799ba8ce-0ed3-11ef-9493-0a58a9feac02"
RELATION_STATUS_STATUS_NODEID = "556e34f6-0ed5-11ef-9493-0a58a9feac02"
RELATION_STATUS_STATUS_METATYPE_NODEID = "556e37a8-0ed5-11ef-9493-0a58a9feac02"
RELATION_STATUS_TIMESPAN_BEGIN_OF_THE_BEGIN_NODEID = (
    "5223819e-0ed4-11ef-9493-0a58a9feac02"
)
RELATION_STATUS_TIMESPAN_END_OF_THE_END_NODEID = "522380c2-0ed4-11ef-9493-0a58a9feac02"
RELATION_STATUS_DATA_ASSIGNMENT_ACTOR_NODEID = "ad93bf72-0ed3-11ef-9493-0a58a9feac02"
RELATION_STATUS_DATA_ASSIGNMENT_OBJECT_USED_NODEID = (
    "ad93c04e-0ed3-11ef-9493-0a58a9feac02"
)
RELATION_STATUS_DATA_ASSIGNMENT_TYPE_NODEID = "09aa0568-1772-11ef-b270-0a58a9feac02"

### Scheme Model Nodes & Nodegroups ###
SCHEMES_GRAPH_ID = "56788995-423b-11ee-8a8d-11afefc4bff7"

# uri
SCHEME_URI_NODEGROUP = "7fdc87bb-6ef9-4a74-8e84-4bde69557eef"
SCHEME_URI_CONTENT_NODE = "1bd0f20b-b945-4231-b872-cba02cc4bc25"

# appellative_status
SCHEME_NAME_NODEGROUP = "ef87ac28-11de-11ef-9493-0a58a9feac02"
# appellative_status_ascribed_name_content
SCHEME_NAME_CONTENT_NODE = "ef87b132-11de-11ef-9493-0a58a9feac02"
# appellative_status_ascribed_name_language
SCHEME_NAME_LANGUAGE_NODE = "ef87b43e-11de-11ef-9493-0a58a9feac02"
# appellative_status_ascribed_relation
SCHEME_NAME_TYPE_NODE = "ef87b588-11de-11ef-9493-0a58a9feac02"
SCHEME_NAME_DATA_ASSIGNMENT_ACTOR_NODE = "ef87b1d2-11de-11ef-9493-0a58a9feac02"
SCHEME_NAME_DATA_ASSIGNMENT_OBJ_USED_NODE = "ef87b4de-11de-11ef-9493-0a58a9feac02"

# identifier
SCHEME_IDENTIFIER_NODEGROUP = "8e34b47f-423c-11ee-8a8d-11afefc4bff7"
SCHEME_IDENTIFIER_CONTENT_NODE = "8e34b483-423c-11ee-8a8d-11afefc4bff7"
SCHEME_IDENTIFIER_LABEL_NODE = "8e34b485-423c-11ee-8a8d-11afefc4bff7"
SCHEME_IDENTIFIER_TYPE_NODE = "ab983648-0f65-11ef-9493-0a58a9feac02"
SCHEME_IDENTIFIER_TYPE_LIST_ITEM_ID = "9baf3cd5-33d4-4fbc-b1d1-a2d218732f1e"

# statement (notes)
SCHEME_STATEMENT_NODEGROUP = "7131bc72-11e0-11ef-9493-0a58a9feac02"
SCHEME_STATEMENT_DATA_ASSIGNMENT_ACTOR_NODE = "7131c83e-11e0-11ef-9493-0a58a9feac02"
SCHEME_STATEMENT_DATA_ASSIGNMENT_OBJ_USED_NODE = "7131c8ca-11e0-11ef-9493-0a58a9feac02"


### Lists and List Items ###
EVENT_TYPES_LIST_ID = "6eaa2c6f-af83-464c-9200-051c4cfe7e8e"
IDENTIFIER_TYPES_LIST_ID = "a8da34eb-575b-498c-ada7-161ee745fd16"
LABEL_LIST_ID = "deb847fc-f4c3-4e82-be19-04641579f129"
METATYPES_LIST_ID = "ef69e772-de53-45fe-98d4-bf3e7b10eb57"
MAPPING_PROPERTIES_LIST_ID = "769fa072-6247-4e23-b638-4e801f8c50dc"
SCHEME_IDENTIFIER_TYPES_LIST_ID = "38fc54d4-67ef-4183-8934-66669f1f504c"

# Individual list items written directly by server-side logic (concept merge).
PREF_LABEL_LIST_ITEM_ID = "2e3a2045-b44e-47fc-a27b-3078b17e08e4"
ALT_LABEL_LIST_ITEM_ID = "19376b93-4bdc-4d48-a22a-71121506b70b"
EXACT_MATCH_LIST_ITEM_ID = "cce4ce1c-0e47-453e-8a12-3e23c3dbb472"
CLOSE_MATCH_LIST_ITEM_ID = "ed044298-b4a1-4455-b11a-81561fbf2fd8"
RELATED_MATCH_LIST_ITEM_ID = "5ca7196a-2e9a-449c-b6fe-8ed42f604cba"
RELATED_PROPERTIES_LIST_ID = "ed3f8d46-c372-4c99-a326-8f726076fb97"

# Match types that may be written as links. Only symmetric relations: a concept
# matching pair has no direction, so broadMatch / narrowMatch would be applied the
# wrong way round for half of a bulk selection.
MATCH_TYPE_EXACT = "exactMatch"
LINKABLE_MATCH_TYPES = {
    MATCH_TYPE_EXACT: EXACT_MATCH_LIST_ITEM_ID,
    "closeMatch": CLOSE_MATCH_LIST_ITEM_ID,
    "relatedMatch": RELATED_MATCH_LIST_ITEM_ID,
}
CONCEPT_TYPE_LIST_ID = "4f9b2c82-59c6-4173-99ea-2a6bfbab6aa2"


### URIs ###
GUIDE_TERM_URI = "http://vocab.getty.edu/page/aat/300386700"
DEFAULT_CONCEPT_TYPE_URI = "http://vocab.getty.edu/page/aat/300387329"
HIERARCHY_NAME_URI = "http://vocab.getty.edu/ontology#HierarchyNode"
FACET_URI = "http://vocab.getty.edu/ontology#Facet"

### Ontology Properties
TOP_CONCEPT_OF_ONTOLOGY_PROPERTY = "http://www.w3.org/2004/02/skos/core#topConceptOf"
PART_OF_SCHEME_ONTOLOGY_PROPERTY = (
    "http://www.cidoc-crm.org/cidoc-crm/P71i_is_listed_in"
)
CLASSIFICATION_STATUS_ASCRIBED_CLASSIFICATION_ONTOLOGY_PROPERTY = (
    "https://ontology.swissartresearch.net/aaao/ZP12_ascribes_classification"
)
RELATION_STATUS_ASCRIBED_COMPARATE_ONTOLOGY_PROPERTY = (
    "https://ontology.swissartresearch.net/aaao/ZP44_ascribes_similarity_target"
)


# statement (notes)
STATEMENT_NODEGROUP = "bf73e5d7-4888-11ee-8a8d-11afefc4bff7"
STATEMENT_CONTENT_NODE = "bf73e6ab-4888-11ee-8a8d-11afefc4bff7"
STATEMENT_LANGUAGE_NODE = "da0c9d52-0f5b-11ef-9493-0a58a9feac02"
STATEMENT_TYPE_NODE = "fbfc89d6-0f5b-11ef-9493-0a58a9feac02"
STATEMENT_DATA_ASSIGNMENT_ACTOR_NODE = "bf73e650-4888-11ee-8a8d-11afefc4bff7"
STATEMENT_DATA_ASSIGNMENT_OBJ_USED_NODE = "bf73e652-4888-11ee-8a8d-11afefc4bff7"

CONCEPT_NAME_DATA_ASSIGNMENT_ACTOR_NODE = "0acd2982-0eb9-11ef-93db-0a58a9feac02"
CONCEPT_NAME_DATA_ASSIGNMENT_OBJ_USED_NODE = "df980c50-0eb8-11ef-93db-0a58a9feac02"

# namespace
NAMESPACE_NODEGROUP = "92c68f1d-423c-11ee-8a8d-11afefc4bff7"
NAMESPACE_NAME_NODE = "92c68f21-423c-11ee-8a8d-11afefc4bff7"
NAMESPACE_TYPE_NODE = "915ad9fc-0f65-11ef-9493-0a58a9feac02"
NAMESPACE_TYPE_LIST_ITEM_ID = "de263fe8-5ebd-4d6c-a7c7-8068598ba962"

# uri
URI_NODEGROUP = "bf73e598-4888-11ee-8a8d-11afefc4bff7"
URI_CONTENT_NODE = "bf73e64a-4888-11ee-8a8d-11afefc4bff7"

# identifier
IDENTIFIER_NODEGROUP = "bf73e5d1-4888-11ee-8a8d-11afefc4bff7"
IDENTIFIER_CONTENT_NODE = "bf73e6ba-4888-11ee-8a8d-11afefc4bff7"
IDENTIFIER_SOURCE = "arches-lingo"

# match_status
MATCH_STATUS_NODEGROUP = "4cfaaa64-0ed7-11ef-9493-0a58a9feac02"
MATCH_STATUS_RELATION_NODE = "4cfaad48-0ed7-11ef-9493-0a58a9feac02"
MATCH_STATUS_COMPARATE_NODE = "4cfaae24-0ed7-11ef-9493-0a58a9feac02"

# depicting_digital_asset (concept -> image relationships)
# Internal: resource-instance-list pointing to Digital Object resources.
DEPICTING_DIGITAL_ASSET_INTERNAL_NODEGROUP = "bf73e628-4888-11ee-8a8d-11afefc4bff7"
DEPICTING_DIGITAL_ASSET_INTERNAL_NODE = "bf73e628-4888-11ee-8a8d-11afefc4bff7"
# External: url pointing directly at an image outside of Arches.
DEPICTING_DIGITAL_ASSET_EXTERNAL_NODEGROUP = "bf73e577-4888-11ee-8a8d-11afefc4bff7"
DEPICTING_DIGITAL_ASSET_EXTERNAL_NODE = "bf73e577-4888-11ee-8a8d-11afefc4bff7"

### Digital Object Model Nodes & Nodegroups ###
DIGITAL_OBJECT_GRAPH_ID = "ce57ee93-1f08-11ee-9071-214dbb482912"
# content (file-list holding the uploaded image file(s))
DIGITAL_OBJECT_CONTENT_NODEGROUP = "f522c448-1778-11ef-b270-0a58a9feac02"
DIGITAL_OBJECT_CONTENT_NODE = "f522c448-1778-11ef-b270-0a58a9feac02"
# name (title)
DIGITAL_OBJECT_NAME_NODEGROUP = "78fc1ff8-11e8-11ef-9493-0a58a9feac02"
DIGITAL_OBJECT_NAME_CONTENT_NODE = "95522790-08fc-11f0-9797-b33468cba848"
# statement (description)
DIGITAL_OBJECT_STATEMENT_NODEGROUP = "8278e3c2-11e8-11ef-9493-0a58a9feac02"
DIGITAL_OBJECT_STATEMENT_CONTENT_NODE = "4e995163-08fc-11f0-b111-b33468cba848"


# status (lifecycle/status)
STATUS_NODEGROUP = "152321b6-0f5e-11ef-9493-0a58a9feac02"

### URIs ###
PREF_LABEL_URI = "http://www.w3.org/2004/02/skos/core#prefLabel"
ALT_LABEL_URI = "http://www.w3.org/2004/02/skos/core#altLabel"
HIDDEN_LABEL_URI = "http://www.w3.org/2004/02/skos/core#hiddenLabel"
SCOPE_NOTE_URI = "http://www.w3.org/2004/02/skos/core#scopeNote"
DEFINITION_URI = "http://www.w3.org/2004/02/skos/core#definition"

EDIT_TYPE_LABELS = {
    "create": _("Resource Created"),
    "delete": _("Resource Deleted"),
    "tile delete": _("Tile Deleted"),
    "tile create": _("Tile Created"),
    "tile edit": _("Tile Updated"),
    "bulk_create": _("Resource Created"),
    "update_resource_instance_lifecycle_state": _("Resource Lifecycle State Updated"),
}

TILE_EDIT_TYPE_LABEL_TEMPLATES = {
    "tile delete": _("%(name)s Deleted"),
    "tile create": _("%(name)s Created"),
    "tile edit": _("%(name)s Updated"),
}

### Permissions ###
PERSON_GRAPH_ID = "9ffb6fcc-b4b4-11ea-84f7-3af9d3b32b71"
GROUP_GRAPH_ID = "d6774bfc-b4b4-11ea-84f7-3af9d3b32b71"
TEXTUAL_WORK_GRAPH_ID = "6dad61aa-b4b5-11ea-84f7-3af9d3b32b71"

LINGO_GRAPH_IDS = [
    CONCEPTS_GRAPH_ID,
    SCHEMES_GRAPH_ID,
    DIGITAL_OBJECT_GRAPH_ID,
    PERSON_GRAPH_ID,
    GROUP_GRAPH_ID,
    TEXTUAL_WORK_GRAPH_ID,
]

### Datatypes ###
RESOURCE_INSTANCE_DATATYPES = frozenset({"resource-instance", "resource-instance-list"})
REFERENCE_DATATYPE = "reference"

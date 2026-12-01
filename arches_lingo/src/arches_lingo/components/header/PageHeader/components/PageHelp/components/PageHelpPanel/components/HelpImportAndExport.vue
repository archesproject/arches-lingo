<script setup lang="ts">
import HelpInterpolatedText from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpInterpolatedText.vue";
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
import HelpTip from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpTip.vue";

const SKOS_TERM_CODE_VALUES = {
    aboutAttribute: "rdf:about",
    collectionClass: "skos:Collection",
    typeProperty: "dcterms:type",
};
</script>

<template>
    <HelpSection
        icon="pi-arrow-right-arrow-left"
        :title="$gettext('Import & Export')"
    >
        <HelpList>
            <HelpListItem
                icon="pi-upload"
                :term="$gettext('Import Thesauri')"
            >
                {{
                    $gettext(
                        "Editors select Import Thesauri on the New Scheme card in the Schemes list. The Import Lingo Resources from SKOS File dialog accepts RDF/XML (.xml, .rdf), Turtle (.ttl) and N-Triples (.nt).",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-sync"
                :term="$gettext('Overwrite Options')"
            >
                <HelpInterpolatedText
                    :message="
                        $gettext(
                            'Ignore skips schemes and concepts that already exist and adds the new ones. Overwrite finds existing ones by their %{aboutAttribute} URI and replaces their labels, notes, matches and relationships, keeping the concept type, images and anything else SKOS does not carry.',
                        )
                    "
                    :code-values="SKOS_TERM_CODE_VALUES"
                />
            </HelpListItem>
            <HelpListItem
                icon="pi-exclamation-triangle"
                :term="$gettext('What Overwrite leaves alone')"
            >
                {{
                    $gettext(
                        "Overwrite refuses resources that are Published, Retired or Locked. Resources imported through the interface before Lingo 1.2 cannot be matched.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-bell"
                :term="$gettext('Import results')"
            >
                <HelpInterpolatedText
                    :message="
                        $gettext(
                            'Imports run in the background and report through Notifications. The completion notice lists anything that could not be imported, such as %{collectionClass} resources, concepts that are not in any scheme, or unsupported properties.',
                        )
                    "
                    :code-values="SKOS_TERM_CODE_VALUES"
                />
            </HelpListItem>
            <HelpListItem
                icon="pi-download"
                :term="$gettext('Export')"
            >
                {{
                    $gettext(
                        "Select Export in the scheme header or concept toolbar, or the export button on a tree row. Exporting needs export permission, which anonymous visitors have only if the site allows it.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-file-export"
                :term="$gettext('Export Thesauri')"
            >
                {{
                    $gettext(
                        "Choose an Export Format (SKOS/XML, Turtle, N-Triples, RDF/XML, CSV or JSON-LD) and, if you like, a file name. Editors can also choose Reconciliation worksheet (OpenRefine).",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-clock"
                :term="$gettext('Large exports')"
            >
                {{
                    $gettext(
                        "A large thesaurus is exported in the background, and a download link appears in the Notifications panel when it is ready.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-file"
                :term="$gettext('Get as...')"
            >
                {{
                    $gettext(
                        "The button beside a scheme's or concept's URI downloads just that resource as JSON-LD, Turtle, N-Triples or RDF/XML.",
                    )
                }}
            </HelpListItem>
        </HelpList>
        <HelpTip>
            <HelpInterpolatedText
                :message="
                    $gettext(
                        'Concept types (guide term, hierarchy name and facet) are exported and imported as %{typeProperty}, so they survive a round trip.',
                    )
                "
                :code-values="SKOS_TERM_CODE_VALUES"
            />
        </HelpTip>
    </HelpSection>
</template>

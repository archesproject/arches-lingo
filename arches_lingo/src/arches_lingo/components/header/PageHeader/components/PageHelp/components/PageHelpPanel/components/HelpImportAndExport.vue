<script setup lang="ts">
import HelpInterpolatedText from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpInterpolatedText.vue";
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
import HelpTip from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpTip.vue";

const SKOS_TERM_CODE_VALUES = {
    aboutAttribute: "rdf:about",
    sameAsProperty: "owl:sameAs",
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
                            'Lingo finds schemes and concepts that already exist through %{sameAsProperty}, which its own exports include, or through their %{aboutAttribute} URI. Ignore leaves what they have unchanged, and adds the new ones and any missing relationships. Overwrite replaces their labels, notes, matches and relationships. Values the file repeats unchanged keep their sources, contributors and dates, and images and anything else SKOS does not carry are kept.',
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
                        "Overwrite refuses the whole file if any scheme or concept it matches is Published or Locked, so move the scheme back to Editing first. Retired concepts are left as they are. To update content imported before Lingo 1.2, export it from Lingo, edit the export and import that.",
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
                            'Imports run in the background and report through Notifications. The completion notice lists anything that could not be imported, such as %{collectionClass} resources, concepts that are not in any scheme, unknown concept types or unsupported properties. An import can be undone from the Bulk Data Manager, which also restores what an Overwrite replaced.',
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
                        "Select Export in the scheme header or concept toolbar, on a tree row, on a concept set's member list, or above Advanced Search results. Exporting needs export permission, which anonymous visitors have only if the site allows it.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-file-export"
                :term="$gettext('Export Thesauri')"
            >
                {{
                    $gettext(
                        "Choose an Export Format (SKOS/XML, Turtle, N-Triples, RDF/XML, CSV or JSON-LD) and, if you like, a file name. Editors exporting a scheme, a concept set or search results can also choose Reconciliation worksheet (OpenRefine).",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-clock"
                :term="$gettext('Large exports')"
            >
                {{
                    $gettext(
                        "A large export runs in the background, and a download link appears in the Notifications panel when it is ready. A SKOS export of a concept set or search results also includes the schemes its concepts belong to.",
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

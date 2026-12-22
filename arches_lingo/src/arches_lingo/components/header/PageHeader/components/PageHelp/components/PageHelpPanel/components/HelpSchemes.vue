<script setup lang="ts">
import HelpInterpolatedText from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpInterpolatedText.vue";
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";

const URI_PLACEHOLDER_CODE_VALUES = {
    exampleIdentifier: "GETT",
    schemePlaceholder: "<scheme_identifier>",
    conceptPlaceholder: "<concept_identifier>",
};
</script>

<template>
    <HelpSection
        icon="pi-folder"
        :title="$gettext('Schemes')"
    >
        <template #summary>
            {{
                $gettext(
                    "A scheme is the top-level container for a vocabulary and holds all of its concepts. Editors create one from the New Scheme card on the Schemes list.",
                )
            }}
        </template>
        <HelpList>
            <HelpListItem
                icon="pi-hashtag"
                :term="$gettext('Identifier')"
            >
                <HelpInterpolatedText
                    :message="
                        $gettext(
                            'A short code for the scheme, such as %{exampleIdentifier}. It fills the %{schemePlaceholder} placeholder in the URI template, and no two schemes can share one, even with different capitalization. Use only letters, numbers, hyphens and underscores.',
                        )
                    "
                    :code-values="URI_PLACEHOLDER_CODE_VALUES"
                />
            </HelpListItem>
            <HelpListItem
                icon="pi-link"
                :term="$gettext('URI template')"
            >
                <HelpInterpolatedText
                    :message="
                        $gettext(
                            'The pattern used to build a URI for each concept when the scheme is published. Use the %{schemePlaceholder} and %{conceptPlaceholder} placeholders.',
                        )
                    "
                    :code-values="URI_PLACEHOLDER_CODE_VALUES"
                />
            </HelpListItem>
            <HelpListItem
                icon="pi-sort-numeric-up"
                :term="$gettext('Concept counter')"
            >
                {{
                    $gettext(
                        "The first number used for concept identifiers. Set it before you publish, because it cannot be changed once identifiers have been assigned.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-user-edit"
                :term="$gettext('Attribution')"
            >
                {{
                    $gettext(
                        "How the vocabulary should be credited when others reuse it.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-copy"
                :term="$gettext('URI')"
            >
                {{
                    $gettext(
                        "Once assigned, the URI appears in the header with a Copy URI button. Get as... downloads the scheme as JSON-LD, Turtle, N-Triples or RDF/XML.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-info-circle"
                :term="$gettext('Header details')"
            >
                {{
                    $gettext(
                        "The header also shows the scheme's Languages with their label counts, its Owner and its Life cycle state.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-tag"
                :term="$gettext('Scheme Labels and Scheme Notes')"
            >
                {{
                    $gettext(
                        "Name the scheme in one or more languages and describe its scope. Add a scheme label first, because the other sections need one.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-verified"
                :term="$gettext('Scheme Standards')"
            >
                {{
                    $gettext(
                        "Select Add Standard to record the standards the scheme implements.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-shield"
                :term="$gettext('Scheme Rights')"
            >
                {{
                    $gettext(
                        "Select Add Rights to record the Rights Statement or license that applies to the scheme.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-sitemap"
                :term="$gettext('Top Concepts')"
            >
                {{
                    $gettext(
                        "Lists the concepts at the top of the hierarchy. Editors add one with Add Top Concept in the scheme header.",
                    )
                }}
            </HelpListItem>
        </HelpList>
    </HelpSection>
</template>

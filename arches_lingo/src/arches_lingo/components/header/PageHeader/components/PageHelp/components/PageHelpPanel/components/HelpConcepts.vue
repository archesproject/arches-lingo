<script setup lang="ts">
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
import HelpTip from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpTip.vue";
</script>

<template>
    <HelpSection
        icon="pi-lightbulb"
        :title="$gettext('Concepts')"
    >
        <template #summary>
            {{
                $gettext(
                    "A concept is a single idea in a scheme. Concepts form a hierarchy, and a concept can sit under more than one parent (polyhierarchy).",
                )
            }}
        </template>
        <HelpList>
            <HelpListItem
                icon="pi-info-circle"
                :term="$gettext('Concept header')"
            >
                {{
                    $gettext(
                        "Shows the concept's Identifier, URI (with Copy URI and Get as...), Scheme, Life cycle state, Parent Concept(s) and Owner.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-tags"
                :term="$gettext('Concept type')"
            >
                {{
                    $gettext(
                        "Editors set the type in the concept header: concept, guide term, hierarchy name or facet.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-sitemap"
                :term="$gettext('Hierarchical Position')"
            >
                {{
                    $gettext(
                        "Shows every path from the concept up to its scheme. Select Add Hierarchical Parent to place the concept under another parent as well.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-arrow-down"
                :term="$gettext('Top Concept Of and Narrower Concepts')"
            >
                {{
                    $gettext(
                        "Show whether the concept is at the top of a scheme and which concepts sit directly beneath it.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-align-left"
                :term="
                    $gettext('Concept Labels, Concept Notes and Concept Images')
                "
            >
                {{
                    $gettext(
                        "Give the concept names in any number of languages, add notes that define and explain it, and attach images that illustrate it.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-arrows-h"
                :term="$gettext('Associated Concepts')"
            >
                {{
                    $gettext(
                        "Select Add Associated Concept to link concepts in the same scheme that are related without being broader or narrower.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-external-link"
                :term="$gettext('Matched Concepts')"
            >
                {{
                    $gettext(
                        "Select Add Matched Concept to link to an equivalent concept elsewhere by its URI, as an exactMatch, closeMatch, broadMatch, narrowMatch or relatedMatch.",
                    )
                }}
            </HelpListItem>
        </HelpList>
        <HelpTip>
            {{
                $gettext(
                    "To add a narrower concept, select Add Child in the concept toolbar or the Add child (+) button on its row in the tree.",
                )
            }}
        </HelpTip>
    </HelpSection>
</template>

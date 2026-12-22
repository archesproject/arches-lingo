<script setup lang="ts">
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
</script>

<template>
    <HelpSection
        icon="pi-search"
        :title="$gettext('Advanced Search')"
    >
        <template #summary>
            {{
                $gettext(
                    "Build detailed queries that find concepts across every scheme.",
                )
            }}
        </template>
        <HelpList>
            <HelpListItem
                icon="pi-filter"
                :term="$gettext('Conditions')"
            >
                {{
                    $gettext(
                        "Each condition searches one facet, grouped as Labels and notes, Classification and grouping, Scheme and lifecycle, Relationships, URIs and identifiers, and Provenance. Long lists of values can be filtered by typing.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-sliders-h"
                :term="$gettext('Matching')"
            >
                {{
                    $gettext(
                        "Pick a match mode (Contains, Exact, Starts with, Ends with or Exists) and turn on NOT to exclude matches. For a Hierarchical Relationship, Include all also takes in every level, not just the direct parent or child.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-objects-column"
                :term="$gettext('Groups')"
            >
                {{
                    $gettext(
                        "Use Add Condition and Add Group to build nested queries, and set each group to combine its conditions with AND or OR.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-save"
                :term="$gettext('Saved searches and concept sets')"
            >
                {{
                    $gettext(
                        "Select Show Saved Searches & Sets to open the side panel. Save Current keeps a query that has at least one condition under Saved, and New Set creates a named concept set under Concept Sets.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-check-square"
                :term="$gettext('Results')"
            >
                {{
                    $gettext(
                        "Select results one by one or with Select All, then use Add to Set or Remove from Set. Choose New set… in the Add to Set dialog to create a set as you add to it. Each result shows its lifecycle state, and expanding a row shows its Identifier and Notes.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-table"
                :term="$gettext('Reconciliation worksheet')"
            >
                {{
                    $gettext(
                        "Select Export to download the results in any export format. A concept set's member list has an Export button too.",
                    )
                }}
            </HelpListItem>
        </HelpList>
    </HelpSection>
</template>

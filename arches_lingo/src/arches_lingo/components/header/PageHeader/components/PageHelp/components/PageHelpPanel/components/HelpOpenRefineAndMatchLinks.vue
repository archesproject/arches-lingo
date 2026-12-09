<script setup lang="ts">
import HelpInterpolatedText from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpInterpolatedText.vue";
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";

const MATCH_LINK_COLUMN_CODE_VALUES = {
    conceptIdColumn: "concept_id",
    matchUriColumn: "match_uri",
    matchTypeColumn: "match_type",
};
</script>

<template>
    <HelpSection
        icon="pi-share-alt"
        :title="$gettext('OpenRefine & Match Links')"
    >
        <template #summary>
            {{
                $gettext(
                    "When your site enables it, Lingo works as an OpenRefine reconciliation service, so you can match your own data against its vocabularies.",
                )
            }}
        </template>
        <HelpList>
            <HelpListItem
                icon="pi-copy"
                :term="$gettext('OpenRefine service')"
            >
                {{
                    $gettext(
                        "Published and locked schemes show an OpenRefine service address in their header that you can copy. The Use in OpenRefine panel on the Dashboard offers one too.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-table"
                :term="$gettext('Reconciliation worksheet')"
            >
                {{
                    $gettext(
                        "Editors can download a worksheet of concepts to reconcile by choosing Reconciliation worksheet (OpenRefine) in the Export dialog of a scheme, a concept set or Advanced Search results.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-link"
                :term="$gettext('Import Match Links')"
            >
                <HelpInterpolatedText
                    :message="
                        $gettext(
                            'Select Import Match Links in the scheme header or on the Find Matching Concepts page and upload a CSV file with %{conceptIdColumn} and %{matchUriColumn} columns, plus an optional %{matchTypeColumn} column.',
                        )
                    "
                    :code-values="MATCH_LINK_COLUMN_CODE_VALUES"
                />
            </HelpListItem>
            <HelpListItem
                icon="pi-eye"
                :term="$gettext('Preview first')"
            >
                {{
                    $gettext(
                        "Lingo checks the file and shows a preview before anything changes. Importing only ever adds links and never removes any.",
                    )
                }}
            </HelpListItem>
        </HelpList>
    </HelpSection>
</template>

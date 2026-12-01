<script setup lang="ts">
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
import HelpTip from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpTip.vue";
</script>

<template>
    <HelpSection
        icon="pi-home"
        :title="$gettext('Dashboard')"
    >
        <template #summary>
            {{
                $gettext(
                    "The Dashboard gives you an overview of your vocabulary data.",
                )
            }}
        </template>
        <HelpList>
            <HelpListItem icon="pi-chart-bar">
                {{
                    $gettext(
                        "The cards at the top count Schemes, Concepts and Labels, and show the average number of labels per concept (Labels / Concept).",
                    )
                }}
            </HelpListItem>
            <HelpListItem icon="pi-chart-pie">
                {{
                    $gettext(
                        "Label Metrics breaks the totals down into Concepts by Type, Labels by Type and Labels by Language.",
                    )
                }}
            </HelpListItem>
            <HelpListItem icon="pi-history">
                {{
                    $gettext(
                        "Recent Activity lists the latest edits. Choose a Time frame to widen or narrow it, and select a resource to open it.",
                    )
                }}
            </HelpListItem>
            <HelpListItem icon="pi-language">
                {{
                    $gettext(
                        "Missing Translations lists the concepts that have no preferred label in the language you select.",
                    )
                }}
            </HelpListItem>
            <HelpListItem icon="pi-share-alt">
                {{
                    $gettext(
                        "When the OpenRefine service is enabled, the Use in OpenRefine panel shows its address, with a Copy URL button.",
                    )
                }}
            </HelpListItem>
        </HelpList>
        <HelpTip>
            {{
                $gettext(
                    "Use the Schemes filter at the top of the Dashboard to limit the statistics, Recent Activity and Missing Translations to one or more schemes.",
                )
            }}
        </HelpTip>
    </HelpSection>
</template>

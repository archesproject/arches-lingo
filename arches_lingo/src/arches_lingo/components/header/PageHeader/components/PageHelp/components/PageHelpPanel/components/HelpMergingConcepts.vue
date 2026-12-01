<script setup lang="ts">
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
import HelpTip from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpTip.vue";
</script>

<template>
    <HelpSection
        icon="pi-sign-in"
        :title="$gettext('Merging Concepts')"
    >
        <template #summary>
            {{
                $gettext(
                    "Merging copies chosen values from one concept into another and records the link between them.",
                )
            }}
        </template>
        <HelpList>
            <HelpListItem
                icon="pi-list"
                :term="$gettext('Merge Concepts')"
            >
                {{
                    $gettext(
                        "Editors select Merge in the concept toolbar. The concept you start from stays: choose the concept to merge into it, choose the values to bring across, then confirm.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-trash"
                :term="$gettext('Within one scheme')"
            >
                {{
                    $gettext(
                        "The merged-away concept is retired, or deleted if it is still a draft. You choose whether its children move to the surviving concept or their existing parents, or are retired or deleted with it.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-arrows-h"
                :term="$gettext('Across schemes')"
            >
                {{
                    $gettext(
                        "Values that belong to the other scheme are not copied, and the other concept is left where it is, unchanged.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-external-link"
                :term="$gettext('Exact match link')"
            >
                {{
                    $gettext(
                        "You can also record an exactMatch between the two concepts, so the merged-away concept's URI still leads somewhere meaningful.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-history"
                :term="$gettext('Merge history')"
            >
                {{
                    $gettext(
                        "The concept header notes past merges, for example Merged from or Merged into another concept.",
                    )
                }}
            </HelpListItem>
        </HelpList>
        <HelpTip>
            {{ $gettext("Merges cannot be undone.") }}
        </HelpTip>
    </HelpSection>
</template>

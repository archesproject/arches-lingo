<script setup lang="ts">
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
import HelpTip from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpTip.vue";
</script>

<template>
    <HelpSection
        icon="pi-clone"
        :title="$gettext('Finding Matches')"
    >
        <template #summary>
            {{
                $gettext(
                    "Find Matches looks for pairs of concepts that probably mean the same thing. Editors open it from the sidebar or a concept's toolbar.",
                )
            }}
        </template>
        <HelpList>
            <HelpListItem
                icon="pi-sliders-h"
                :term="$gettext('Compare')"
            >
                {{
                    $gettext(
                        "Look for labels that match exactly, labels that are merely similar (set How similar? to tune it) or concepts sharing a URI. You can limit a run to labels in the same language, to pairs spanning two schemes, or to the schemes you pick.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-server"
                :term="$gettext('Runs')"
            >
                {{
                    $gettext(
                        "Each run works on the server, so you can leave the page. Pairs appear as they are found.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-check-square"
                :term="$gettext('Review')"
            >
                {{
                    $gettext(
                        "Work through the To review, Linked, Merged and Dismissed tabs. Select pairs and choose Link as (exact, close or related match), Merge, Dismiss or Restore.",
                    )
                }}
            </HelpListItem>
        </HelpList>
        <HelpTip>
            {{
                $gettext(
                    "Decisions carry over between runs. A pair you dismiss stays dismissed in every later run that finds it, until you restore it.",
                )
            }}
        </HelpTip>
    </HelpSection>
</template>

<script setup lang="ts">
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
</script>

<template>
    <HelpSection
        icon="pi-history"
        :title="$gettext('Edit History')"
    >
        <HelpList>
            <HelpListItem icon="pi-list">
                {{
                    $gettext(
                        "Select History in a scheme or concept header to see who changed what, and when.",
                    )
                }}
            </HelpListItem>
            <HelpListItem icon="pi-undo">
                {{
                    $gettext(
                        "Editors can select Revert to here on an entry to undo every change made after it.",
                    )
                }}
            </HelpListItem>
        </HelpList>
    </HelpSection>
</template>

<script setup lang="ts">
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
</script>

<template>
    <HelpSection
        icon="pi-bell"
        :title="$gettext('Notifications')"
    >
        <HelpList>
            <HelpListItem icon="pi-bell">
                {{
                    $gettext(
                        "The bell in the header opens the Notifications panel, where imports, exports, match runs and match link imports report when they finish.",
                    )
                }}
            </HelpListItem>
            <HelpListItem icon="pi-filter">
                {{
                    $gettext(
                        "Use Show Unread Only to hide what you have seen, and Dismiss All to clear the list.",
                    )
                }}
            </HelpListItem>
            <HelpListItem icon="pi-download">
                {{
                    $gettext(
                        "Select Download Zip File on a finished export to download it.",
                    )
                }}
            </HelpListItem>
        </HelpList>
    </HelpSection>
</template>

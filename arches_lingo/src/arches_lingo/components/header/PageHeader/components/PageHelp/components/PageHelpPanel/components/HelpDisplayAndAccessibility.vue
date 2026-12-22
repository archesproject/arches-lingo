<script setup lang="ts">
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
</script>

<template>
    <HelpSection
        icon="pi-palette"
        :title="$gettext('Display & Accessibility')"
    >
        <HelpList>
            <HelpListItem
                icon="pi-sun"
                :term="$gettext('Theme')"
            >
                {{
                    $gettext(
                        "In the user menu, choose a Bright or Dark Theme, and turn on Increase Contrast if you need stronger contrast.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-globe"
                :term="$gettext('Language')"
            >
                {{
                    $gettext(
                        "When more than one language is available, the language selector in the header changes the language Lingo is shown in. The page switches in place, and asks first if you have unsaved edits.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-arrow-right"
                :term="$gettext('Keyboard')"
            >
                {{
                    $gettext(
                        "Press Tab when a page loads to reach the Skip to main content link. In the hierarchy tree, use the arrow keys to move between concepts and press Tab to reach a row's actions.",
                    )
                }}
            </HelpListItem>
        </HelpList>
    </HelpSection>
</template>

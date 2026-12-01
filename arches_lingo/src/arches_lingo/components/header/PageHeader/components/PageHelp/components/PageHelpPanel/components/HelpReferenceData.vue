<script setup lang="ts">
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
</script>

<template>
    <HelpSection
        icon="pi-database"
        :title="$gettext('Reference Data')"
    >
        <template #summary>
            {{
                $gettext(
                    "The Reference Data section of the sidebar holds the supporting records that vocabulary content can point to.",
                )
            }}
        </template>
        <HelpList>
            <HelpListItem
                icon="pi-user-edit"
                :term="$gettext('Contributors')"
            >
                {{
                    $gettext(
                        "Select Add Contributor and choose a Contributor Type of Person or Group to record who contributes to your vocabularies.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-bookmark"
                :term="$gettext('Sources')"
            >
                {{
                    $gettext(
                        "Select Add Source to record a publication or authority file that supports your content.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-list"
                :term="$gettext('Controlled List Manager')"
            >
                {{
                    $gettext(
                        "Staff users also find the Controlled List Manager here, which manages the lists behind options such as label and note types.",
                    )
                }}
            </HelpListItem>
        </HelpList>
    </HelpSection>
</template>

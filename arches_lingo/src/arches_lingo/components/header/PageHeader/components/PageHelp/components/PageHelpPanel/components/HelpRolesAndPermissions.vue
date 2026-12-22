<script setup lang="ts">
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
</script>

<template>
    <HelpSection
        icon="pi-users"
        :title="$gettext('Roles & Permissions')"
    >
        <template #summary>
            {{
                $gettext(
                    "What you can do depends on the groups your account belongs to. Ask your administrator if you need more access.",
                )
            }}
        </template>
        <HelpList>
            <HelpListItem
                icon="pi-pencil"
                :term="$gettext('Lingo Editor')"
            >
                {{
                    $gettext(
                        "Can create and edit schemes and concepts, import thesauri, export, merge concepts and find matches.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-lock"
                :term="$gettext('Lingo Admin')"
            >
                {{
                    $gettext(
                        "Can lock and unlock schemes, import thesauri, add match links to concepts in a locked scheme, and see who made each change in the edit history.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-download"
                :term="$gettext('Lingo Exporter')"
            >
                {{
                    $gettext(
                        "Can export without being able to edit. Editors and admins can export too.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-eye"
                :term="$gettext('Everyone else')"
            >
                {{
                    $gettext(
                        "Other signed-in users can browse and search but not edit. Visitors who are not signed in can browse only if the site allows it.",
                    )
                }}
            </HelpListItem>
        </HelpList>
    </HelpSection>
</template>

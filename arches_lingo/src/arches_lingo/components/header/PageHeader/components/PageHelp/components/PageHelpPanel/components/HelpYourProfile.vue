<script setup lang="ts">
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
</script>

<template>
    <HelpSection
        icon="pi-user"
        :title="$gettext('Your Profile')"
    >
        <template #summary>
            {{
                $gettext(
                    "Open your profile from Settings > Profile in the sidebar, or from My Profile in the user menu.",
                )
            }}
        </template>
        <HelpList>
            <HelpListItem
                icon="pi-id-card"
                :term="$gettext('Personal Information')"
            >
                {{
                    $gettext(
                        "Update your First Name, Last Name, Email and Phone, then select Save Profile. Your Username cannot be changed.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-key"
                :term="$gettext('Change Password')"
            >
                {{
                    $gettext(
                        "Enter your Current Password, then your New Password twice (the second time in Confirm New Password), and select Update Password.",
                    )
                }}
            </HelpListItem>
        </HelpList>
    </HelpSection>
</template>

<script setup lang="ts">
import LifecycleStateBadge from "@/arches_lingo/components/generic/LifecycleStateBadge.vue";
import HelpBadgeRow from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpBadgeRow.vue";
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
import HelpTip from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpTip.vue";

import {
    DRAFT_LIFECYCLE_STATE_ID,
    EDITING_LIFECYCLE_STATE_ID,
    LOCKED_LIFECYCLE_STATE_ID,
    PUBLISHED_LIFECYCLE_STATE_ID,
    RETIRED_LIFECYCLE_STATE_ID,
} from "@/arches_lingo/constants.ts";
</script>

<template>
    <HelpSection
        icon="pi-refresh"
        :title="$gettext('Lifecycle States')"
    >
        <template #summary>
            {{
                $gettext(
                    "Every scheme and concept has a lifecycle state that decides whether it can be edited.",
                )
            }}
        </template>
        <HelpList>
            <HelpBadgeRow>
                <template #badge>
                    <LifecycleStateBadge
                        :lifecycle-state-id="DRAFT_LIFECYCLE_STATE_ID"
                        :lifecycle-state-name="$gettext('Draft')"
                    />
                </template>
                {{
                    $gettext(
                        "The starting state. Draft content can be edited and deleted, and has no identifiers or URIs yet.",
                    )
                }}
            </HelpBadgeRow>
            <HelpBadgeRow>
                <template #badge>
                    <LifecycleStateBadge
                        :lifecycle-state-id="PUBLISHED_LIFECYCLE_STATE_ID"
                        :lifecycle-state-name="$gettext('Published')"
                    />
                </template>
                {{
                    $gettext(
                        "Released and read-only. Its URIs are authoritative.",
                    )
                }}
            </HelpBadgeRow>
            <HelpBadgeRow>
                <template #badge>
                    <LifecycleStateBadge
                        :lifecycle-state-id="EDITING_LIFECYCLE_STATE_ID"
                        :lifecycle-state-name="$gettext('Editing')"
                    />
                </template>
                {{
                    $gettext(
                        "Reopened for changes after publication, ready to be published again. A retired scheme or concept also returns to Editing when it is reinstated.",
                    )
                }}
            </HelpBadgeRow>
            <HelpBadgeRow>
                <template #badge>
                    <LifecycleStateBadge
                        :lifecycle-state-id="RETIRED_LIFECYCLE_STATE_ID"
                        :lifecycle-state-name="$gettext('Retired')"
                    />
                </template>
                {{
                    $gettext(
                        "No longer in active use but kept for reference. Its URI still resolves.",
                    )
                }}
            </HelpBadgeRow>
            <HelpBadgeRow>
                <template #badge>
                    <LifecycleStateBadge
                        :lifecycle-state-id="LOCKED_LIFECYCLE_STATE_ID"
                        :lifecycle-state-name="$gettext('Locked')"
                    />
                </template>
                {{
                    $gettext(
                        "Frozen by a Lingo Admin. Nothing in the scheme or its concepts can be edited until it is unlocked, which returns it to Editing.",
                    )
                }}
            </HelpBadgeRow>
        </HelpList>
        <HelpList>
            <HelpListItem
                icon="pi-folder"
                :term="$gettext('Scheme actions')"
            >
                {{
                    $gettext(
                        "In the scheme header, editors can Publish a draft or edited scheme, Edit a published one, and Retire it, which retires all of its concepts too. Selecting Edit on a retired scheme reinstates it, either on its own or with all of its concepts.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-send"
                :term="$gettext('Publishing')"
            >
                {{
                    $gettext(
                        "Publishing gives draft concepts their identifiers and builds their URIs from the scheme's identifier, URI template and concept counter. Changing the state of a large scheme runs in the background.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-trash"
                :term="$gettext('Deleting a scheme')"
            >
                {{
                    $gettext(
                        "Only a Draft scheme can be deleted. Its concepts are deleted with it, and the confirmation tells you how many.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-lock"
                :term="$gettext('Locking')"
            >
                {{
                    $gettext(
                        "Lingo Admin users can Lock a published or editing scheme from its header, and Unlock it again.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-lightbulb"
                :term="$gettext('Concept actions')"
            >
                {{
                    $gettext(
                        "While the scheme is in Draft or Editing, Delete removes a draft concept for good, and Retire opens the Deprecate Concept dialog for a concept in Editing. Both ask whether to attach its children to its parent or to delete or deprecate them all. Deprecating children leaves alone any child that still has another active parent.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-replay"
                :term="$gettext('Reinstating a concept')"
            >
                {{
                    $gettext(
                        "Selecting Edit on a retired concept reinstates it, either on its own or together with all of its descendants.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-ban"
                :term="$gettext('In the tree')"
            >
                {{
                    $gettext(
                        "Schemes always show their state. Concepts show a badge only when they are Draft or Retired, and retired concepts are struck through with a ban icon.",
                    )
                }}
            </HelpListItem>
        </HelpList>
        <HelpTip>
            {{
                $gettext(
                    "Filter by lifecycle state in the Explore panel or in Advanced Search, for example to review every draft concept before you publish.",
                )
            }}
        </HelpTip>
    </HelpSection>
</template>

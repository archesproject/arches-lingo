<script setup lang="ts">
import HelpInterpolatedText from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpInterpolatedText.vue";
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpListItem from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpListItem.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
import HelpTip from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpTip.vue";

const IDENTIFIER_LINK_CODE_VALUES = {
    schemeAddress: "/schemes/<scheme identifier>",
    conceptAddress:
        "/schemes/<scheme identifier>/concepts/<concept identifier>",
};
</script>

<template>
    <HelpSection
        icon="pi-compass"
        :title="$gettext('Getting Around')"
    >
        <HelpList>
            <HelpListItem
                icon="pi-bars"
                :term="$gettext('Sidebar')"
            >
                {{
                    $gettext(
                        "The sidebar links to the Dashboard, Schemes & Concepts, Advanced Search, Find Matches (for editors), Reference Data and Settings. On narrow screens, open it with the Menu button.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-sitemap"
                :term="$gettext('Explore')"
            >
                {{
                    $gettext(
                        "Select Explore in the header to open the hierarchy beside the page. The Explore Hierarchies tab shows the tree of schemes and concepts, and the Concept Sets tab lists concept sets when you are signed in.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-filter"
                :term="$gettext('Hierarchy tree')"
            >
                {{
                    $gettext(
                        "Type in the Filter concepts box to find concepts by label, switch between A to Z and Z to A sorting, and use Filter by lifecycle state to show only the states you choose.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-ellipsis-h"
                :term="$gettext('Tree row actions')"
            >
                {{
                    $gettext(
                        "Focus shows only one branch of the tree and Unfocus brings the rest back. Export appears if you can export, and editors see an Add child (+) button on every concept that can still be edited.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-search"
                :term="$gettext('Search')"
            >
                {{
                    $gettext(
                        "Select Search in the header and type in the Quick Search box to find a concept by its labels. Use Advanced Search for detailed queries.",
                    )
                }}
            </HelpListItem>
            <HelpListItem
                icon="pi-link"
                :term="$gettext('Links by identifier')"
            >
                <HelpInterpolatedText
                    :message="
                        $gettext(
                            'Addresses such as %{schemeAddress} and %{conceptAddress} open a scheme or concept by its identifier. If nothing matches, a not-found page links you back to the schemes and the dashboard.',
                        )
                    "
                    :code-values="IDENTIFIER_LINK_CODE_VALUES"
                />
            </HelpListItem>
        </HelpList>
        <HelpTip>
            {{
                $gettext(
                    "If you try to leave a page with unsaved edits, the Unsaved Changes dialog asks first. Choose Discard Changes to leave or Keep Editing to stay. If part of a page can't be loaded, it shows a message with Retry.",
                )
            }}
        </HelpTip>
    </HelpSection>
</template>

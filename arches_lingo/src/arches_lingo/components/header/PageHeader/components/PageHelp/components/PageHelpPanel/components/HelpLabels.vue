<script setup lang="ts">
import Tag from "openvue/tag";

import HelpBadgeRow from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpBadgeRow.vue";
import HelpList from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpList.vue";
import HelpSection from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSection.vue";
import HelpTip from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpTip.vue";

import { INFO, SECONDARY } from "@/arches_lingo/constants.ts";
</script>

<template>
    <HelpSection
        icon="pi-tag"
        :title="$gettext('Labels')"
    >
        <template #summary>
            {{
                $gettext(
                    "Labels name a concept or scheme. Add them in as many languages as you need, and give each concept a preferred label. A new label starts in the interface language, as the preferred label unless there already is one in that language.",
                )
            }}
        </template>
        <HelpList>
            <HelpBadgeRow>
                <template #badge>
                    <Tag
                        class="label-type-badge"
                        :severity="INFO"
                        :value="$gettext('Preferred label')"
                    />
                </template>
                {{
                    $gettext(
                        "The main name shown throughout Lingo. Each language can have at most one preferred label.",
                    )
                }}
            </HelpBadgeRow>
            <HelpBadgeRow>
                <template #badge>
                    <Tag
                        class="label-type-badge"
                        :severity="SECONDARY"
                        :value="$gettext('Alternative label')"
                    />
                </template>
                {{
                    $gettext(
                        "A synonym, abbreviation or variant spelling that helps people find the concept.",
                    )
                }}
            </HelpBadgeRow>
            <HelpBadgeRow>
                <template #badge>
                    <Tag
                        class="label-type-badge"
                        :severity="SECONDARY"
                        :value="$gettext('Hidden label')"
                    />
                </template>
                {{
                    $gettext(
                        "A form that is not meant for display, such as a common misspelling. It helps search find the concept and is exported as skos:hiddenLabel.",
                    )
                }}
            </HelpBadgeRow>
        </HelpList>
        <HelpTip>
            {{
                $gettext(
                    "Use Missing Translations on the Dashboard to find concepts that still need a preferred label in a given language.",
                )
            }}
        </HelpTip>
    </HelpSection>
</template>

<style scoped>
.label-type-badge {
    padding: 0.25rem 0.75rem;
    font-size: var(--p-lingo-font-size-xxsmall);
    white-space: nowrap;
    border-radius: 1rem;
}
</style>

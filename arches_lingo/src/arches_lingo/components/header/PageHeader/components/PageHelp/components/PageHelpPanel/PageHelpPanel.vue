<script setup lang="ts">
import Drawer from "openvue/drawer";

import HelpAdvancedSearch from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpAdvancedSearch.vue";
import HelpConcepts from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpConcepts.vue";
import HelpDashboard from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpDashboard.vue";
import HelpDisplayAndAccessibility from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpDisplayAndAccessibility.vue";
import HelpEditHistory from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpEditHistory.vue";
import HelpFindingMatches from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpFindingMatches.vue";
import HelpGettingAround from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpGettingAround.vue";
import HelpImportAndExport from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpImportAndExport.vue";
import HelpLabels from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpLabels.vue";
import HelpLifecycleStates from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpLifecycleStates.vue";
import HelpMergingConcepts from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpMergingConcepts.vue";
import HelpNotifications from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpNotifications.vue";
import HelpOpenRefineAndMatchLinks from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpOpenRefineAndMatchLinks.vue";
import HelpReferenceData from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpReferenceData.vue";
import HelpRolesAndPermissions from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpRolesAndPermissions.vue";
import HelpSchemes from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSchemes.vue";
import HelpSupportAndResources from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpSupportAndResources.vue";
import HelpYourProfile from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpYourProfile.vue";

const emit = defineEmits(["after-hide"]);

const shouldShowPageHelpPanel = defineModel("shouldShowPageHelpPanel", {
    type: Boolean,
    default: false,
});
</script>

<template>
    <Drawer
        v-model:visible="shouldShowPageHelpPanel"
        position="right"
        style="min-width: min(32rem, 100%)"
        :header="$gettext('Help')"
        :pt="{
            content: {
                style: {
                    padding: '0',
                    display: 'flex',
                    flexDirection: 'column',
                    fontFamily: 'var(--p-lingo-font-family)',
                },
            },
            header: {
                style: {
                    display: 'flex',
                    justifyContent: 'space-between',
                    backgroundColor: 'var(--p-header-toolbar-background)',
                    borderBottom:
                        '0.0625rem solid var(--p-header-toolbar-border)',
                    padding: '0.25rem 0.75rem',
                    fontFamily: 'var(--p-lingo-font-family)',
                },
            },
        }"
        @after-hide="emit('after-hide')"
    >
        <div class="help-container">
            <div class="introduction">
                <div class="icon">
                    <i
                        class="pi pi-book"
                        aria-hidden="true"
                    />
                </div>
                <div>
                    <h2 class="title">
                        {{ $gettext("Arches Lingo") }}
                    </h2>
                    <p class="description">
                        {{
                            $gettext(
                                "A web-based tool for creating and managing controlled vocabularies and thesauri.",
                            )
                        }}
                    </p>
                </div>
            </div>

            <HelpGettingAround />
            <HelpDashboard />
            <HelpSchemes />
            <HelpConcepts />
            <HelpLabels />
            <HelpLifecycleStates />
            <HelpRolesAndPermissions />
            <HelpImportAndExport />
            <HelpOpenRefineAndMatchLinks />
            <HelpMergingConcepts />
            <HelpFindingMatches />
            <HelpAdvancedSearch />
            <HelpEditHistory />
            <HelpNotifications />
            <HelpReferenceData />
            <HelpYourProfile />
            <HelpDisplayAndAccessibility />
            <HelpSupportAndResources />
        </div>
    </Drawer>
</template>

<style scoped>
.help-container {
    display: flex;
    flex-direction: column;
    height: 100%;
    overflow-y: auto;
    font-size: var(--p-lingo-font-size-smallnormal);
    color: var(--p-text-color);
}

.help-container .introduction {
    display: flex;
    align-items: flex-start;
    gap: 0.75rem;
    padding: 1.25rem 1rem;
    background: var(--p-highlight-background);
    border-block-end: 0.0625rem solid var(--p-header-toolbar-border);
}

.help-container .introduction .icon {
    display: flex;
    align-items: center;
    justify-content: center;
    width: 2.5rem;
    height: 2.5rem;
    min-width: 2.5rem;
    font-size: 1.125rem;
    color: var(--p-lingo-accent-badge-soft-color);
    background: var(--p-primary-100);
    border-radius: 50%;
}

.help-container .introduction .title {
    margin: 0 0 0.25rem;
    font-size: var(--p-lingo-font-size-medium);
    font-weight: var(--p-lingo-font-weight-normal);
    color: var(--p-text-color);
}

.help-container .introduction .description {
    margin: 0;
    font-size: var(--p-lingo-font-size-small);
    line-height: 1.5;
    color: var(--p-help-panel-intro-color);
}
</style>

<script setup lang="ts">
import { onMounted, provide, ref, watch, watchEffect } from "vue";
import { useRouter, useRoute } from "vue-router";
import { useGettext } from "vue3-gettext";
import type { RouteLocationNormalized } from "vue-router";

import Splitter from "openvue/splitter";
import SplitterPanel from "openvue/splitterpanel";
import ConfirmDialog from "openvue/confirmdialog";
import Toast from "openvue/toast";

import SchemeHierarchy from "@/arches_lingo/components/header/PageHeader/components/SchemeHierarchy/SchemeHierarchy.vue";
import LiveAnnouncer from "@/arches_lingo/components/generic/LiveAnnouncer.vue";

import {
    HIERARCHY_PANEL_ID,
    MAIN_CONTENT_ID,
} from "@/arches_lingo/constants.ts";
import {
    TOAST_MESSAGE_PASS_THROUGH,
    useAccessibleToasts,
} from "@/arches_lingo/composables/useAccessibleToasts.ts";
import { usePageTitle } from "@/arches_lingo/composables/usePageTitle.ts";
import { useRouteChangeFocus } from "@/arches_lingo/composables/useRouteChangeFocus.ts";
import { useUnsavedChangesGuard } from "@/arches_lingo/composables/useUnsavedChangesGuard.ts";
import { useConceptStore } from "@/arches_lingo/stores/useConceptStore.ts";
import { getSplitterGutterPassThrough } from "@/arches_lingo/utils.ts";
import { useLanguageStore } from "@/arches_lingo/stores/useLanguageStore.ts";
import PageHeader from "@/arches_lingo/components/header/PageHeader/PageHeader.vue";
import SideNav from "@/arches_lingo/components/sidenav/SideNav.vue";

const PRESERVED_QUERY_PARAMS = ["filter", "sort", "hierarchy", "lifecycle"];

const conceptStore = useConceptStore();
const languageStore = useLanguageStore();

const router = useRouter();
const route = useRoute();
const { $gettext } = useGettext();

const { pageTitleDetail } = usePageTitle(route);
useRouteChangeFocus(router, pageTitleDetail);
const { onToastKeydown, onToastClose } = useAccessibleToasts();

const isNavExpanded = ref(false);
const schemeHierarchyKey = ref(0);
const shouldShowHierarchy = ref(
    Boolean(route.meta.shouldShowNavigation) && route.query.hierarchy === "1",
);

provide("refreshSchemeHierarchy", refreshSchemeHierarchy);

watchEffect(() => {
    document.documentElement.lang = languageStore.selectedLanguage.code;
    document.documentElement.dir =
        languageStore.selectedLanguage.default_direction ?? "ltr";
    document.body.dir = document.documentElement.dir;
});

onMounted(function () {
    languageStore.initialize();
    useUnsavedChangesGuard(router);

    router.beforeEach((to, from, next) => {
        const carriedQuery = getCarriedQuery(to, from);
        if (carriedQuery) {
            return next({ ...to, query: carriedQuery });
        }
        next();
    });
});

watch(shouldShowHierarchy, (isOpen) => {
    if (isOpen) {
        router.replace({ query: { ...route.query, hierarchy: "1" } });
        return;
    }
    const queryWithoutHierarchyParams = Object.fromEntries(
        Object.entries(route.query).filter(
            ([key]) => !PRESERVED_QUERY_PARAMS.includes(key),
        ),
    );
    router.replace({ query: queryWithoutHierarchyParams });
});

watch(
    () => route.name,
    () => {
        if (!route.meta.shouldShowNavigation) {
            shouldShowHierarchy.value = false;
        }
    },
);

// Text the server localized, such as lifecycle states and the labels it
// picked for the request language, is only refreshed by fetching it again.
watch(
    () => languageStore.languageSwitchCount,
    () => {
        refreshSchemeHierarchy();
    },
);

watch(
    () => route.params.id,
    (newId, oldId) => {
        if (oldId === "new" && newId && newId !== "new") {
            refreshSchemeHierarchy();
        }
    },
);

function getCarriedQuery(
    to: RouteLocationNormalized,
    from: RouteLocationNormalized,
) {
    if (to.path === from.path) return null;

    const missingParams = PRESERVED_QUERY_PARAMS.filter(
        (param) =>
            from.query[param] !== undefined && to.query[param] === undefined,
    );

    if (!missingParams.length) {
        return null;
    }

    return {
        ...to.query,
        ...Object.fromEntries(
            missingParams.map((param) => [param, from.query[param]]),
        ),
    };
}

function refreshSchemeHierarchy() {
    // The store keeps the error for the hierarchy to show.
    conceptStore.refresh().catch(() => undefined);
    schemeHierarchyKey.value++;
}

function focusMainContent() {
    document.getElementById(MAIN_CONTENT_ID)?.focus();
}
</script>

<template>
    <div class="app-shell">
        <a
            :href="`#${MAIN_CONTENT_ID}`"
            class="skip-link"
            @click.prevent="focusMainContent"
        >
            {{ $gettext("Skip to main content") }}
        </a>

        <SideNav
            v-if="route.meta.shouldShowNavigation"
            @update:is-nav-expanded="isNavExpanded = $event"
        />

        <div class="app-content">
            <PageHeader
                v-if="route.meta.shouldShowNavigation"
                v-model="shouldShowHierarchy"
                :is-nav-expanded="isNavExpanded"
            />
            <Splitter
                class="main-splitter"
                :pt="
                    getSplitterGutterPassThrough({
                        label: $gettext('Resize the Explore panel'),
                        primaryPanelId: HIERARCHY_PANEL_ID,
                        isVisible: shouldShowHierarchy,
                    })
                "
            >
                <SplitterPanel
                    v-show="shouldShowHierarchy"
                    :size="25"
                >
                    <aside
                        :id="HIERARCHY_PANEL_ID"
                        class="hierarchy-panel"
                        :aria-label="$gettext('Explore')"
                    >
                        <SchemeHierarchy
                            v-if="route.meta.shouldShowNavigation"
                            :key="schemeHierarchyKey"
                            :is-open="shouldShowHierarchy"
                            @should-show-hierarchy="
                                shouldShowHierarchy = $event
                            "
                        />
                    </aside>
                </SplitterPanel>
                <SplitterPanel :size="75">
                    <!-- The page remounts when a language switch applies, so
                    input is blocked until then rather than lost. -->
                    <main
                        :id="MAIN_CONTENT_ID"
                        class="page-content"
                        tabindex="-1"
                        :inert="languageStore.isSwitchingLanguage"
                        :aria-busy="languageStore.isSwitchingLanguage"
                    >
                        <RouterView
                            :key="`${route.path}:${languageStore.languageSwitchCount}`"
                        />
                    </main>
                </SplitterPanel>
            </Splitter>
        </div>
    </div>
    <LiveAnnouncer />
    <Toast
        :pt="{
            root: { onKeydown: onToastKeydown },
            message: TOAST_MESSAGE_PASS_THROUGH,
            summary: { fontSize: 'medium' },
            detail: { fontSize: 'small' },
            messageIcon: {
                style: { marginTop: 'var(--p-toast-messageicon-margintop)' },
            },
        }"
        @close="onToastClose"
    />
    <ConfirmDialog group="unsaved-changes" />
    <ConfirmDialog group="logout" />
</template>

<style scoped>
.app-shell {
    height: 100vh;
    height: 100dvh;
    width: 100vw;
    overflow: hidden;
    display: flex;
}

.skip-link {
    position: absolute;
    inset-block-start: 0.5rem;
    inset-inline-start: 0.5rem;
    z-index: 1200;
    padding: 0.5rem 1rem;
    background: var(--p-content-background);
    color: var(--p-text-color);
    border: 0.125rem solid var(--p-text-color);
    border-radius: 0.25rem;
    transform: translateY(-200%);
}

.skip-link:focus {
    transform: none;
}

.app-content {
    display: flex;
    flex-direction: column;
    flex: 1 1 auto;
    overflow: hidden;
}

.main-splitter {
    height: 100%;
    border: none;
    overflow: hidden;
    border-radius: 0;
}

.hierarchy-panel {
    height: 100%;
    display: flex;
    flex-direction: column;
}

.page-content {
    height: 100%;
    overflow: auto;
}

/* <main> only takes focus programmatically (skip link, route changes) and
   is not a control, so it needs no focus indicator. */
.page-content:focus {
    outline: none;
}
</style>

<style>
@import url("arches/arches/app/media/fonts/openSans.css");
@import url("./themes/high_contrast.css");

:root {
    --p-font-family: var(--p-lingo-font-family);
}

html,
body {
    font-family: var(--p-lingo-font-family);
}

.p-component {
    font-family: var(--p-lingo-font-family);
}

/* OpenVue's drawer style omits a border width, so browsers fall back to 3px. */
.p-drawer {
    border-width: 0.0625rem;
}

.p-multiselect .button-container a {
    display: none;
}

.resource-instance-link {
    color: inherit;
    text-decoration: none;
    pointer-events: none;
}
</style>

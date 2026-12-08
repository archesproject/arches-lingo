<script setup lang="ts">
import {
    computed,
    markRaw,
    nextTick,
    onMounted,
    provide,
    ref,
    useId,
    watch,
} from "vue";

import { useRoute, useRouter } from "vue-router";
import { useGettext } from "vue3-gettext";

import Splitter from "openvue/splitter";
import SplitterPanel from "openvue/splitterpanel";

import ComponentEditor from "@/arches_lingo/components/generic/ComponentManager/components/ComponentEditor.vue";

import {
    createResourceStore,
    provideResourceStore,
} from "@/arches_lingo/composables/useResourceStore.ts";

import {
    CLOSED,
    EDIT,
    MAXIMIZED,
    MINIMIZED,
    NARROW_SCREEN_MEDIA_QUERY,
    NEW,
    VIEW,
    openPanelComponentKey,
} from "@/arches_lingo/constants.ts";
import { useAnnouncer } from "@/arches_lingo/composables/useAnnouncer.ts";
import { useMediaQuery } from "@/arches_lingo/composables/useMediaQuery.ts";
import {
    useConfirmDiscard,
    useEditorDirtyState,
} from "@/arches_lingo/composables/useEditorDirtyState.ts";
import { useEscapeToCloseEditor } from "@/arches_lingo/composables/useEscapeToCloseEditor.ts";

import { fetchResourceInstanceLifecycleState } from "@/arches_lingo/api.ts";
import { getNotFoundLocation } from "@/arches_lingo/routes.ts";
import {
    focusWithoutScrolling,
    getCurrentResourceId,
} from "@/arches_lingo/utils.ts";
import { getSplitterGutterPassThrough } from "@/arches_lingo/utils.ts";

import type { Component } from "vue";

const props = defineProps<{
    componentData: {
        component: Component;
        componentName: string;
        sectionTitle: string;
        graphSlug: string;
        nodegroupAlias: string;
    }[];
}>();

const route = useRoute();
const router = useRouter();
const { $gettext } = useGettext();
const { isEditorDirty } = useEditorDirtyState();
const { confirmDiscard } = useConfirmDiscard();
const { announce } = useAnnouncer();
const isNarrowScreen = useMediaQuery(NARROW_SCREEN_MEDIA_QUERY);

const splitterLayout = computed(() =>
    isNarrowScreen.value ? "vertical" : "horizontal",
);

const SECTIONS_PANEL_SIZE = 68;
const EDITOR_PANEL_SIZE = 100 - SECTIONS_PANEL_SIZE;

const sectionsPanelId = useId();

const processedComponentData = ref(
    props.componentData.map(function (item) {
        return {
            ...item,
            component: markRaw(item.component),
            key: 0,
        };
    }),
);

const editorKey = ref(0);
const editorTileId = ref();
const editorState = ref(CLOSED);
const selectedComponentDatum = ref();
const isFormEditor = ref(true);
const isEditorLoading = ref(false);
const componentManagerRef = ref<HTMLElement | null>(null);

let editorTriggerElement: HTMLElement | null = null;
let pendingSectionRefresh: Promise<void> | undefined;

const resourceInstanceLifecycleState = ref<object | undefined>(undefined);
const isFetchingResourceInstanceLifecycleState = ref(false);
const resourceInstanceLifecycleStateFetchError = ref<unknown>();

const resourceInstanceId = computed<string | undefined>(() => {
    const currentResourceId = getCurrentResourceId(route);
    return currentResourceId === NEW ? undefined : currentResourceId;
});

const graphSlug = props.componentData[0]?.graphSlug;
const resourceStore = createResourceStore(graphSlug, resourceInstanceId.value);
provideResourceStore(resourceStore);

watch(resourceStore.isNotFound, (isNotFound) => {
    if (isNotFound) {
        router.replace(getNotFoundLocation(route));
    }
});

const firstComponentDatum = computed(() => {
    return processedComponentData.value[0];
});
const remainingComponentData = computed(() => {
    return processedComponentData.value.slice(1);
});

onMounted(async () => {
    await loadResourceInstanceLifecycleState();
});

watch(resourceInstanceId, async () => {
    await loadResourceInstanceLifecycleState();
});

onMounted(() => {
    if (route.params.id === NEW) {
        initNewLabel();
    }
});

useEscapeToCloseEditor({
    isEditorOpen: () => editorState.value !== CLOSED,
    closeEditor,
});

provide("openEditor", openEditor);
provide("closeEditor", closeEditorAfterSave);
provide("updateAfterComponentDeletion", updateAfterComponentDeletion);
provide("refreshReportSection", refreshReportSection);
provide("resourceInstanceLifecycleState", resourceInstanceLifecycleState);
// The concept and scheme headers show this error inline, with Retry.
provide(
    "resourceInstanceLifecycleStateFetchError",
    resourceInstanceLifecycleStateFetchError,
);
provide(
    "retryResourceInstanceLifecycleStateFetch",
    loadResourceInstanceLifecycleState,
);

function rememberEditorTrigger() {
    const activeElement = document.activeElement;
    const editorPanel = componentManagerRef.value?.querySelector(
        ".splitter-panel-parent",
    );
    if (
        activeElement instanceof HTMLElement &&
        activeElement !== document.body &&
        !editorPanel?.contains(activeElement)
    ) {
        editorTriggerElement = activeElement;
    }
}

function closeEditor() {
    const closedComponentName = selectedComponentDatum.value?.componentName;
    selectedComponentDatum.value = null;
    editorState.value = CLOSED;
    editorTileId.value = null;
    isEditorLoading.value = false;
    returnFocusFromEditor(closedComponentName);
}

// Editors call the injected closeEditor only once a save has succeeded.
function closeEditorAfterSave() {
    const savedSectionTitle = selectedComponentDatum.value?.sectionTitle;
    if (savedSectionTitle) {
        announce(
            $gettext("%{section} saved", { section: savedSectionTitle }, true),
        );
    }
    closeEditor();
}

async function returnFocusFromEditor(closedComponentName?: string) {
    const triggerElement = editorTriggerElement;
    editorTriggerElement = null;

    await pendingSectionRefresh?.catch(() => undefined);
    await nextTick();

    const isFocusLost =
        !document.activeElement || document.activeElement === document.body;
    if (editorState.value !== CLOSED || !isFocusLost) {
        return;
    }
    if (triggerElement?.isConnected) {
        triggerElement.focus();
    } else if (closedComponentName) {
        focusSectionHeading(closedComponentName);
    }
}

function doOpenEditor(componentName: string, tileId?: string) {
    rememberEditorTrigger();
    isEditorLoading.value = true;
    const componentDatum = processedComponentData.value.find(
        (componentDatum) => {
            return componentDatum.componentName === componentName;
        },
    );

    if (componentDatum) {
        selectedComponentDatum.value = componentDatum;
    }

    editorKey.value += 1;
    editorTileId.value = tileId;
    editorState.value = MINIMIZED;
    isFormEditor.value = true;

    nextTick(() => {
        isEditorDirty.value = false;
    });
}

function openEditor(componentName: string, tileId?: string) {
    if (editorState.value !== CLOSED && isEditorDirty.value) {
        confirmDiscard({
            onDiscard: () => doOpenEditor(componentName, tileId),
        });
    } else {
        doOpenEditor(componentName, tileId);
    }
}

function updateEditorLoadingState(isLoading: boolean) {
    isEditorLoading.value = isLoading;
}

function maximizeEditor() {
    editorState.value = MAXIMIZED;
}

function minimizeEditor() {
    editorState.value = MINIMIZED;
}

function updateAfterComponentDeletion(componentName: string, tileId: string) {
    if (tileId === editorTileId.value) {
        closeEditor();
        doOpenEditor(componentName);
    }
}

function refreshReportSection(componentName: string) {
    pendingSectionRefresh = doRefreshReportSection(componentName);
    return pendingSectionRefresh;
}

async function doRefreshReportSection(componentName: string) {
    if (componentName === "all") {
        await Promise.all([
            resourceStore.refreshResource(),
            loadResourceInstanceLifecycleState(),
        ]);
        return;
    }

    const componentDatum = processedComponentData.value.find(
        (componentDatum) => {
            return componentDatum.componentName === componentName;
        },
    );

    if (componentDatum) {
        if (componentDatum.nodegroupAlias) {
            await resourceStore.refreshNodegroup(componentDatum.nodegroupAlias);
        } else {
            await resourceStore.refreshResource();
        }
        componentDatum.key += 1;
    }
}

async function loadResourceInstanceLifecycleState() {
    if (isFetchingResourceInstanceLifecycleState.value) {
        return;
    }

    isFetchingResourceInstanceLifecycleState.value = true;
    resourceInstanceLifecycleStateFetchError.value = undefined;

    try {
        if (!resourceInstanceId.value) {
            resourceInstanceLifecycleState.value = undefined;
            return;
        }

        resourceInstanceLifecycleState.value =
            await fetchResourceInstanceLifecycleState(resourceInstanceId.value);
    } catch (error) {
        resourceInstanceLifecycleState.value = undefined;

        // A missing resource gets the not-found page instead.
        await resourceStore.initialLoad;
        if (resourceStore.isNotFound.value) {
            return;
        }

        resourceInstanceLifecycleStateFetchError.value = error;
    } finally {
        isFetchingResourceInstanceLifecycleState.value = false;
    }
}

function openPanelComponent(
    component: Component,
    componentName: string,
    sectionTitle: string,
    graphSlug: string = "",
    nodegroupAlias: string = "",
) {
    rememberEditorTrigger();
    selectedComponentDatum.value = {
        component: markRaw(component),
        componentName,
        sectionTitle,
        graphSlug,
        nodegroupAlias,
        key: 0,
    };
    editorKey.value += 1;
    editorTileId.value = null;
    editorState.value = MINIMIZED;
    isFormEditor.value = false;
}

function initNewLabel() {
    const labelComponent = processedComponentData.value.filter(
        (componentDatum) => componentDatum.componentName.includes("Label"),
    );
    openEditor(labelComponent[0].componentName);
}

provide(openPanelComponentKey, openPanelComponent);
provide("focusSectionHeading", focusSectionHeading);

async function focusSectionHeading(componentName: string) {
    await nextTick();
    const sectionHeading =
        componentManagerRef.value?.querySelector<HTMLElement>(
            `[data-component-name="${componentName}"] h2`,
        );
    if (sectionHeading) {
        focusWithoutScrolling(sectionHeading);
    }
}
</script>

<template>
    <div
        ref="componentManagerRef"
        class="component-manager"
    >
        <Splitter
            class="component-splitter"
            :class="`component-splitter-${splitterLayout}`"
            :layout="splitterLayout"
            :pt="
                getSplitterGutterPassThrough({
                    label: $gettext('Resize the editor panel'),
                    primaryPanelId: sectionsPanelId,
                    layout: splitterLayout,
                    isVisible:
                        editorState !== CLOSED && editorState !== MAXIMIZED,
                })
            "
        >
            <SplitterPanel
                v-show="editorState !== MAXIMIZED"
                class="content"
                :size="SECTIONS_PANEL_SIZE"
            >
                <div
                    :id="sectionsPanelId"
                    class="splitter-panel-content"
                >
                    <component
                        :is="firstComponentDatum.component"
                        :graph-slug="firstComponentDatum.graphSlug"
                        :nodegroup-alias="firstComponentDatum.nodegroupAlias"
                        :resource-instance-id="resourceInstanceId"
                        :section-title="firstComponentDatum.sectionTitle"
                        :component-name="firstComponentDatum.componentName"
                        :mode="VIEW"
                    />

                    <div class="scroll-container">
                        <div
                            v-for="componentDatum in remainingComponentData"
                            :key="
                                componentDatum.componentName +
                                '-' +
                                componentDatum.key
                            "
                            class="report-section"
                            :data-component-name="componentDatum.componentName"
                        >
                            <component
                                :is="componentDatum.component"
                                :graph-slug="componentDatum.graphSlug"
                                :nodegroup-alias="componentDatum.nodegroupAlias"
                                :resource-instance-id="resourceInstanceId"
                                :section-title="componentDatum.sectionTitle"
                                :component-name="componentDatum.componentName"
                                :mode="VIEW"
                            />
                        </div>
                    </div>
                </div>
            </SplitterPanel>

            <!-- OpenVue's Splitter re-measures its panels before the DOM updates
            when the panel count changes, so the editor panel is always rendered
            and only its content is unmounted while the editor is closed. -->
            <SplitterPanel
                v-show="editorState !== CLOSED"
                :size="EDITOR_PANEL_SIZE"
                class="splitter-panel-parent"
            >
                <ComponentEditor
                    v-if="editorState !== CLOSED"
                    :key="editorKey"
                    class="splitter-panel-content"
                    :is-editor-maximized="editorState === MAXIMIZED"
                    :is-form-editor="isFormEditor"
                    :is-editor-loading="isEditorLoading"
                    :header-title="selectedComponentDatum.sectionTitle"
                    @maximize="maximizeEditor"
                    @minimize="minimizeEditor"
                    @close="closeEditor"
                >
                    <component
                        :is="selectedComponentDatum.component"
                        :graph-slug="selectedComponentDatum.graphSlug"
                        :nodegroup-alias="selectedComponentDatum.nodegroupAlias"
                        :resource-instance-id="resourceInstanceId"
                        :tile-id="editorTileId"
                        :section-title="selectedComponentDatum.sectionTitle"
                        :component-name="selectedComponentDatum.componentName"
                        :mode="EDIT"
                        @update:is-editor-loading="
                            updateEditorLoadingState($event)
                        "
                    />
                </ComponentEditor>
            </SplitterPanel>
        </Splitter>
    </div>
</template>

<style scoped>
.component-manager {
    height: 100%;
    min-height: 0;
}

.component-splitter {
    height: 100%;
    min-height: 0;
    border: none;
}

.content {
    overflow: auto;
}

.splitter-panel-content {
    display: flex;
    flex-direction: column;
    height: 100%;
    min-height: 0;
}

.scroll-container {
    flex: 1;
    overflow-y: auto;
    min-height: 0;
}

.report-section {
    display: contents;
}

:deep(.viewer-section) {
    padding: 1rem 1rem 1.25rem 1rem;
}

:deep(.section-message) {
    padding: 0.5rem 0;
    color: var(--p-inputtext-placeholder-color);
    font-weight: var(--p-lingo-font-weight-light);
}

:deep(.section-header) {
    display: flex;
    justify-content: space-between;
    align-items: center;
    border-bottom: 0.0625rem solid var(--p-lingo-divider-color);
    padding-bottom: 0.5rem;
}

:deep(.section-header h2) {
    margin: 0;
    font-size: var(--p-lingo-font-size-medium);
    font-weight: var(--p-lingo-font-weight-normal);
    color: var(--p-lingo-muted-strong-color);
}

:deep(.section-header .section-title) {
    display: flex;
    align-items: center;
    gap: 0.5rem;
}

:deep(.section-header .add-button) {
    font-size: var(--p-lingo-font-size-xsmall);
    font-weight: var(--p-lingo-font-weight-normal);
    border-color: var(--p-button-primary-active-border-color);
    border-radius: 0.125rem;
    min-width: 12rem;

    &.wide {
        min-width: 14rem;
    }
}

:deep(.concept-header .p-button),
:deep(.scheme-header .p-button) {
    font-size: var(--p-lingo-font-size-small);
    border-radius: 0.125rem;
}

:deep(.concept-header .add-button),
:deep(.scheme-header .add-button) {
    background: var(--p-header-button-background);
    color: var(--p-header-button-color);
    border-color: var(--p-header-button-border);
    border-radius: 0.125rem;
}

:deep(.concept-header .add-button:hover),
:deep(.scheme-header .add-button:hover) {
    background: var(--p-highlight-background);
    color: var(--p-text-hover-muted-color);
}

.p-splitter .p-splitterpanel .splitter-panel-content .p-skeleton {
    min-height: 9rem;
    margin-top: 1rem;
}

:deep(
        .component-splitter-horizontal
            .p-splitterpanel:has(> .splitter-panel-content)
    ) {
    overflow-y: auto;
    width: 12rem;
}
</style>

<script setup lang="ts">
import { ref, useTemplateRef } from "vue";
import { storeToRefs } from "pinia";
import { useGettext } from "vue3-gettext";

import Button from "openvue/button";
import Select from "openvue/select";
import Skeleton from "openvue/skeleton";

import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";
import ResourceListEditor from "@/arches_lingo/components/generic/ResourceListEditor/ResourceListEditor.vue";
import ResourceNameCard from "@/arches_lingo/components/generic/ResourceNameCard/ResourceNameCard.vue";
import { useResourceNameEditor } from "@/arches_lingo/composables/useResourceNameEditor.ts";
import {
    useConfirmDiscard,
    useEditorDirtyState,
} from "@/arches_lingo/composables/useEditorDirtyState.ts";
import { fetchContributors } from "@/arches_lingo/api.ts";
import { useUserStore } from "@/arches_lingo/stores/useUserStore.ts";

import type { ResourceSummary } from "@/arches_lingo/types";

interface GraphTypeOption {
    label: string;
    value: string;
}

const { $gettext } = useGettext();
const { isEditor } = storeToRefs(useUserStore());
const { isEditorDirty } = useEditorDirtyState();
const { confirmDiscard } = useConfirmDiscard();

const graphTypeOptions: GraphTypeOption[] = [
    { label: $gettext("Person"), value: "person_system" },
    { label: $gettext("Group"), value: "group" },
];

const resourceListEditorRef = useTemplateRef("resourceListEditorRef");
const refreshTrigger = ref(0);
const selectedGraphSlug = ref<string>("person_system");
const newGraphSlug = ref<GraphTypeOption>(graphTypeOptions[0]);
const {
    selectedResourceInstanceId,
    selectedTileId,
    isLoadingTile,
    tileFetchError,
    editorKey,
    selectResource,
    retrySelectResource,
    clearSelection,
    NAME_NODEGROUP_ALIAS,
} = useResourceNameEditor();

async function onSelectResource(resource: ResourceSummary) {
    selectedGraphSlug.value = resource.graph_slug;
    await selectResource(resource);
}

function onCreateResource() {
    selectedGraphSlug.value = newGraphSlug.value.value;
    clearSelection();
}

function applyNewGraphType() {
    selectedGraphSlug.value = newGraphSlug.value.value;
    editorKey.value++;
}

function revertNewGraphType() {
    newGraphSlug.value =
        graphTypeOptions.find(
            (option) => option.value === selectedGraphSlug.value,
        ) ?? graphTypeOptions[0];
}

// Changing the type swaps in a different form, so ask before discarding
// anything already entered.
function onNewGraphTypeChange() {
    if (isEditorDirty.value) {
        confirmDiscard({
            onDiscard: applyNewGraphType,
            onKeepEditing: revertNewGraphType,
        });
    } else {
        applyNewGraphType();
    }
}

function onSave(savedTileData: {
    resourceinstance: string;
    tileid: string | null;
}) {
    selectedResourceInstanceId.value = savedTileData.resourceinstance;
    selectedTileId.value = savedTileData.tileid;
    resourceListEditorRef.value?.afterSave(savedTileData.resourceinstance);
    refreshTrigger.value++;
}
</script>

<template>
    <ResourceListEditor
        ref="resourceListEditorRef"
        :page-title="$gettext('Contributors')"
        :fetch-resources="fetchContributors"
        :refresh-trigger="refreshTrigger"
        :show-graph-type="true"
        :editor-enabled="isEditor"
        :is-editor-loading="isLoadingTile"
        @select-resource="onSelectResource"
        @create-resource="onCreateResource"
    >
        <template #list-actions="{ openBlankEditor }">
            <Button
                v-if="isEditor"
                :label="$gettext('Add Contributor')"
                icon="pi pi-plus-circle"
                class="add-button"
                @click="openBlankEditor()"
            />
        </template>

        <template #editor="{ isCreatingNew }">
            <div
                v-if="isCreatingNew"
                class="new-contributor-type-selector"
            >
                <label
                    id="contributor-type-label"
                    for="contributor-type-select"
                    class="widget-label type-selector-label"
                >
                    <span>{{ $gettext("Contributor Type") }}</span>
                    <i
                        aria-hidden="true"
                        class="pi pi-asterisk required-asterisk"
                    />
                </label>
                <Select
                    v-model="newGraphSlug"
                    label-id="contributor-type-select"
                    aria-labelledby="contributor-type-label"
                    :pt="{ label: { 'aria-required': 'true' } }"
                    :options="graphTypeOptions"
                    option-label="label"
                    :placeholder="$gettext('Select type')"
                    class="type-selector"
                    @change="onNewGraphTypeChange"
                />
            </div>

            <Skeleton
                v-if="isLoadingTile"
                height="10rem"
            />
            <FetchErrorMessage
                v-else-if="tileFetchError && !isCreatingNew"
                :summary="$gettext('The name could not be fetched.')"
                :error="tileFetchError"
                @retry="retrySelectResource"
            />
            <ResourceNameCard
                v-else
                :key="editorKey"
                :graph-slug="selectedGraphSlug"
                :nodegroup-alias="NAME_NODEGROUP_ALIAS"
                :resource-instance-id="
                    isCreatingNew ? undefined : selectedResourceInstanceId
                "
                :tile-id="isCreatingNew ? undefined : selectedTileId"
                @save="onSave"
            />
        </template>
    </ResourceListEditor>
</template>

<style scoped>
.add-button {
    font-size: var(--p-lingo-font-size-xsmall);
    font-weight: var(--p-lingo-font-weight-normal);
    background: var(--p-header-button-background);
    color: var(--p-header-button-color);
    border-color: var(--p-header-button-border);
    border-radius: 0.125rem;
}

.add-button:hover {
    background: var(--p-highlight-background);
    color: var(--p-highlight-color);
}

.new-contributor-type-selector {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    margin-bottom: 1rem;
}

.type-selector-label {
    display: flex;
    font-size: var(--p-lingo-font-size-smallnormal);
    font-weight: 600;
}

.required-asterisk {
    font-size: 0.75rem;
    padding-top: 0.25rem;
}

.type-selector {
    width: 100%;
    border-radius: 0.125rem;
}

:deep(.widget) {
    margin-bottom: 1rem;
}
</style>

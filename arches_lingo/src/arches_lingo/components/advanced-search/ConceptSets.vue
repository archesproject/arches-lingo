<script setup lang="ts">
import { computed, ref, useId, useTemplateRef, watch } from "vue";
import { storeToRefs } from "pinia";
import { useGettext } from "vue3-gettext";
import { useToast } from "openvue/usetoast";
import { useConfirm } from "openvue/useconfirm";

import Button from "openvue/button";
import ConfirmDialog from "openvue/confirmdialog";
import Dialog from "openvue/dialog";
import InputText from "openvue/inputtext";
import Select from "openvue/select";
import Textarea from "openvue/textarea";

import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";

import { executeAdvancedSearch } from "@/arches_lingo/api.ts";
import {
    DANGER,
    DEFAULT_ERROR_TOAST_LIFE,
    DEFAULT_TOAST_LIFE,
    ERROR,
    SECONDARY,
    SUCCESS,
} from "@/arches_lingo/constants.ts";
import { useUserStore } from "@/arches_lingo/stores/useUserStore.ts";
import { useConceptSetStore } from "@/arches_lingo/stores/useConceptSetStore.ts";
import { focusNeighborAfterRemoval } from "@/arches_lingo/utils.ts";
import { useFetchState } from "@/arches_lingo/composables/useFetchState.ts";

import type {
    AdvancedSearchQuery,
    ConceptSetItem,
} from "@/arches_lingo/types.ts";

const { $gettext } = useGettext();
const toast = useToast();
const confirm = useConfirm();
const { isAnonymous } = storeToRefs(useUserStore());

const conceptSetStore = useConceptSetStore();
const { conceptSets } = storeToRefs(conceptSetStore);

const props = withDefaults(
    defineProps<{
        selectedConceptIds: Set<string>;
        activeConceptSetId: number | null;
        allResultsSelected?: boolean;
        currentQueryForSet?: AdvancedSearchQuery | null;
        totalResults?: number;
    }>(),
    {
        allResultsSelected: false,
        currentQueryForSet: null,
        totalResults: 0,
    },
);

const emit = defineEmits<{
    (event: "load-set", conceptSetId: number): void;
    (event: "concepts-removed"): void;
}>();

const DELETE_CONCEPT_SET_CONFIRM_GROUP = "delete-search-concept-set";
const NEW_SET_OPTION_ID = -1;

const targetSetLabelId = useId();
const showCreateDialog = ref(false);
const showAddToSetDialog = ref(false);
const newSetName = ref("");
const newSetDescription = ref("");
const targetSetId = ref<number | null>(null);
const newSetNameForAdd = ref("");
const newSetNameInputId = useId();
const newSetDescriptionForAdd = ref("");
const newSetDescriptionInputId = useId();
const isLoading = ref(false);
const { fetchError: conceptSetsFetchError, trackFetch: trackConceptSetsFetch } =
    useFetchState();
const conceptSetsElement = useTemplateRef<HTMLElement>("conceptSetsElement");

function focusInConceptSets(selector: string) {
    conceptSetsElement.value?.querySelector<HTMLElement>(selector)?.focus();
}

async function loadConceptSets() {
    await trackConceptSetsFetch(async () => {
        await conceptSetStore.loadConceptSets();
    });
}

async function createNewSet() {
    const name = newSetName.value.trim();
    if (!name) return;

    isLoading.value = true;
    try {
        await conceptSetStore.createSet(name, newSetDescription.value);
        showCreateDialog.value = false;
        newSetName.value = "";
        newSetDescription.value = "";
        toast.add({
            severity: SUCCESS,
            life: DEFAULT_TOAST_LIFE,
            summary: $gettext("Concept set created."),
        });
    } catch (error) {
        toast.add({
            severity: ERROR,
            life: DEFAULT_ERROR_TOAST_LIFE,
            summary: $gettext("Failed to create concept set."),
            detail: error instanceof Error ? error.message : undefined,
        });
    } finally {
        isLoading.value = false;
    }
}

async function deleteSet(setItem: ConceptSetItem) {
    try {
        const deletedSetIndex = conceptSets.value.findIndex(
            (item) => item.id === setItem.id,
        );
        await conceptSetStore.deleteSet(setItem.id);
        await focusNeighborAfterRemoval({
            remainingItems: conceptSets.value,
            removedIndex: deletedSetIndex,
            focusItem: (remainingSet) =>
                focusInConceptSets(
                    `[data-concept-set-id="${remainingSet.id}"]`,
                ),
            focusWhenEmpty: () => focusInConceptSets(".new-set-button"),
        });
        toast.add({
            severity: SUCCESS,
            life: DEFAULT_TOAST_LIFE,
            summary: $gettext("Concept set deleted."),
        });
    } catch (error) {
        toast.add({
            severity: ERROR,
            life: DEFAULT_ERROR_TOAST_LIFE,
            summary: $gettext("Failed to delete concept set."),
            detail: error instanceof Error ? error.message : undefined,
        });
    }
}

function confirmDeleteSet(setItem: ConceptSetItem) {
    confirm.require({
        group: DELETE_CONCEPT_SET_CONFIRM_GROUP,
        header: $gettext("Delete concept set?"),
        message: $gettext(
            'The concept set "%{name}" will be deleted. The concepts in it are not affected.',
            { name: setItem.name },
            true,
        ),
        accept: () => deleteSet(setItem),
        rejectProps: {
            label: $gettext("Cancel"),
            severity: SECONDARY,
            outlined: true,
        },
        acceptProps: {
            label: $gettext("Delete"),
            severity: DANGER,
        },
    });
}

async function resolveSelectedConceptIds(
    selectedIds: Set<string>,
): Promise<string[]> {
    if (props.allResultsSelected && props.currentQueryForSet) {
        const allResults = await executeAdvancedSearch(
            props.currentQueryForSet,
            1,
            props.totalResults,
        );
        return allResults.data.map((item) => item.id);
    }
    return Array.from(selectedIds);
}

const isCreatingSetForAdd = computed(
    () => targetSetId.value === NEW_SET_OPTION_ID,
);

const addToSetOptions = computed(() => [
    { id: NEW_SET_OPTION_ID, name: $gettext("New set…") },
    ...conceptSets.value,
]);

const canConfirmAddToSet = computed(() => {
    if (targetSetId.value === null) return false;
    if (isCreatingSetForAdd.value) {
        return newSetNameForAdd.value.trim() !== "";
    }
    return true;
});

function resetAddToSetDialog() {
    targetSetId.value = null;
    newSetNameForAdd.value = "";
    newSetDescriptionForAdd.value = "";
}

async function handleAddToSet(selectedIds: Set<string>) {
    const chosenSetId = targetSetId.value;
    if (chosenSetId === null || !canConfirmAddToSet.value) return;
    if (!props.allResultsSelected && selectedIds.size === 0) return;

    isLoading.value = true;
    try {
        const conceptIdsToAdd = await resolveSelectedConceptIds(selectedIds);
        let setId = chosenSetId;
        if (chosenSetId === NEW_SET_OPTION_ID) {
            const createdSet = await conceptSetStore.createSet(
                newSetNameForAdd.value.trim(),
                newSetDescriptionForAdd.value,
            );
            setId = createdSet.id;
            // If the add below fails, a retry adds to this set instead of
            // creating another one with the same name.
            targetSetId.value = createdSet.id;
        }
        const result = await conceptSetStore.addConcepts(
            setId,
            conceptIdsToAdd,
        );
        showAddToSetDialog.value = false;
        resetAddToSetDialog();
        toast.add({
            severity: SUCCESS,
            life: DEFAULT_TOAST_LIFE,
            summary: $gettext("%{count} concepts added to set.", {
                count: String(result.added),
            }),
        });
    } catch (error) {
        toast.add({
            severity: ERROR,
            life: DEFAULT_ERROR_TOAST_LIFE,
            summary: $gettext("Failed to add concepts to set."),
            detail: error instanceof Error ? error.message : undefined,
        });
    } finally {
        isLoading.value = false;
    }
}

const removeFromActiveSetLabel = computed(() => {
    const activeSet = conceptSets.value.find(
        (setItem) => setItem.id === props.activeConceptSetId,
    );
    const count = String(
        props.allResultsSelected
            ? props.totalResults
            : props.selectedConceptIds.size,
    );
    if (!activeSet) {
        return $gettext("Remove from Set (%{count})", { count }, true);
    }
    return $gettext(
        "Remove from %{name} (%{count})",
        { name: activeSet.name, count },
        true,
    );
});

function getActiveSetAriaCurrent(setItem: ConceptSetItem) {
    if (setItem.id === props.activeConceptSetId) {
        return "true";
    }
    return undefined;
}

function loadSet(setItem: ConceptSetItem) {
    emit("load-set", setItem.id);
}

async function handleRemoveFromSet(setId: number, selectedIds: Set<string>) {
    if (!props.allResultsSelected && selectedIds.size === 0) return;
    isLoading.value = true;
    try {
        const conceptIdsToRemove = await resolveSelectedConceptIds(selectedIds);
        await conceptSetStore.removeConcepts(setId, conceptIdsToRemove);
        toast.add({
            severity: SUCCESS,
            life: DEFAULT_TOAST_LIFE,
            summary: $gettext("%{count} concepts removed from set.", {
                count: String(conceptIdsToRemove.length),
            }),
        });
        emit("concepts-removed");
    } catch (error) {
        toast.add({
            severity: ERROR,
            life: DEFAULT_ERROR_TOAST_LIFE,
            summary: $gettext("Failed to remove concepts from set."),
            detail: error instanceof Error ? error.message : undefined,
        });
    } finally {
        isLoading.value = false;
    }
}

defineExpose({
    handleAddToSet,
    loadConceptSets,
});

watch(
    isAnonymous,
    (isAnonymous) => {
        if (!isAnonymous) {
            loadConceptSets();
        }
    },
    { immediate: true },
);
</script>

<template>
    <div
        ref="conceptSetsElement"
        class="concept-sets"
    >
        <div class="section-actions">
            <Button
                :label="$gettext('Add to Set')"
                icon="pi pi-plus-circle"
                size="small"
                :disabled="
                    !props.allResultsSelected && selectedConceptIds.size === 0
                "
                @click="showAddToSetDialog = true"
            />
            <Button
                v-if="activeConceptSetId !== null"
                :label="removeFromActiveSetLabel"
                icon="pi pi-minus-circle"
                size="small"
                severity="danger"
                :disabled="!allResultsSelected && selectedConceptIds.size === 0"
                :loading="isLoading"
                @click="
                    handleRemoveFromSet(activeConceptSetId!, selectedConceptIds)
                "
            />
            <Button
                :label="$gettext('New Set')"
                icon="pi pi-folder"
                size="small"
                outlined
                class="new-set-button"
                @click="showCreateDialog = true"
            />
        </div>

        <FetchErrorMessage
            v-if="conceptSetsFetchError"
            :subject="$gettext('concept sets')"
            :error="conceptSetsFetchError"
            @retry="loadConceptSets"
        />
        <div
            v-else-if="conceptSets.length === 0"
            class="empty-message"
        >
            {{ $gettext("No concept sets yet.") }}
        </div>

        <div
            v-for="setItem in conceptSets"
            :key="setItem.id"
            class="set-item"
            :class="{ 'set-item--active': setItem.id === activeConceptSetId }"
        >
            <Button
                text
                plain
                class="set-info"
                :data-concept-set-id="setItem.id"
                :aria-current="getActiveSetAriaCurrent(setItem)"
                :pt="{
                    root: {
                        style: {
                            flexDirection: 'column',
                            alignItems: 'flex-start',
                            justifyContent: 'flex-start',
                            padding: '0.375rem 0',
                            gap: '0.125rem',
                        },
                    },
                }"
                @click="loadSet(setItem)"
            >
                <span class="set-name">
                    <i
                        class="pi pi-folder"
                        aria-hidden="true"
                    />
                    <span>{{ setItem.name }}</span>
                </span>
                <span class="set-meta">
                    {{
                        $gettext("%{count} concepts", {
                            count: String(setItem.member_count),
                        })
                    }}
                    &middot;
                    {{ new Date(setItem.updated).toLocaleDateString() }}
                </span>
                <span
                    v-if="setItem.description"
                    class="set-description"
                >
                    {{ setItem.description }}
                </span>
            </Button>
            <Button
                icon="pi pi-trash"
                severity="danger"
                text
                rounded
                size="small"
                :aria-label="
                    $gettext('Delete %{name}', { name: setItem.name }, true)
                "
                @click="confirmDeleteSet(setItem)"
            />
        </div>

        <!-- Create Set Dialog -->
        <Dialog
            v-model:visible="showCreateDialog"
            :header="$gettext('New Concept Set')"
            modal
            :style="{ width: 'min(25rem, 100%)' }"
        >
            <div class="dialog-content">
                <label for="set-name">{{ $gettext("Name") }}</label>
                <InputText
                    id="set-name"
                    v-model="newSetName"
                    :placeholder="$gettext('Set name')"
                    autofocus
                    class="full-width"
                />

                <label for="set-description">{{
                    $gettext("Description")
                }}</label>
                <Textarea
                    id="set-description"
                    v-model="newSetDescription"
                    :placeholder="$gettext('Optional description')"
                    :rows="3"
                    class="full-width"
                />
            </div>
            <template #footer>
                <Button
                    :label="$gettext('Cancel')"
                    text
                    @click="showCreateDialog = false"
                />
                <Button
                    :label="$gettext('Create')"
                    icon="pi pi-check"
                    :loading="isLoading"
                    :disabled="!newSetName.trim()"
                    @click="createNewSet"
                />
            </template>
        </Dialog>

        <!-- Add to Set Dialog -->
        <Dialog
            v-model:visible="showAddToSetDialog"
            :header="
                props.allResultsSelected
                    ? $gettext('Add all %{count} results to set', {
                          count: String(props.totalResults),
                      })
                    : $gettext('Add %{count} concepts to set', {
                          count: String(selectedConceptIds.size),
                      })
            "
            modal
            :style="{ width: 'min(25rem, 100%)' }"
            @hide="resetAddToSetDialog"
        >
            <div class="dialog-content">
                <label :id="targetSetLabelId">
                    {{ $gettext("Select Set") }}
                </label>
                <Select
                    v-model="targetSetId"
                    :aria-labelledby="targetSetLabelId"
                    :options="addToSetOptions"
                    option-label="name"
                    option-value="id"
                    :placeholder="$gettext('Choose a concept set')"
                    class="full-width"
                />
                <template v-if="isCreatingSetForAdd">
                    <label :for="newSetNameInputId">
                        {{ $gettext("Name") }}
                    </label>
                    <InputText
                        :id="newSetNameInputId"
                        v-model="newSetNameForAdd"
                        :placeholder="$gettext('Set name')"
                        class="full-width"
                    />
                    <label :for="newSetDescriptionInputId">
                        {{ $gettext("Description") }}
                    </label>
                    <Textarea
                        :id="newSetDescriptionInputId"
                        v-model="newSetDescriptionForAdd"
                        :placeholder="$gettext('Optional description')"
                        :rows="3"
                        class="full-width"
                    />
                </template>
            </div>
            <template #footer>
                <Button
                    :label="$gettext('Cancel')"
                    text
                    @click="showAddToSetDialog = false"
                />
                <Button
                    :label="$gettext('Add')"
                    icon="pi pi-plus"
                    :loading="isLoading"
                    :disabled="!canConfirmAddToSet"
                    @click="handleAddToSet(selectedConceptIds)"
                />
            </template>
        </Dialog>
        <ConfirmDialog :group="DELETE_CONCEPT_SET_CONFIRM_GROUP" />
    </div>
</template>

<style scoped>
.concept-sets {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    font-family: var(--p-lingo-font-family);
}

.section-actions {
    display: flex;
    flex-wrap: wrap;
    justify-content: flex-end;
    padding-bottom: 0.5rem;
    border-bottom: 0.0625rem solid var(--p-lingo-divider-color);
    gap: 0.375rem;
}

.section-actions :deep(.p-button) {
    font-size: var(--p-lingo-font-size-xsmall);
    font-weight: var(--p-lingo-font-weight-normal);
    border-radius: 0.125rem;
}

.empty-message {
    text-align: center;
    padding: 1rem;
    color: var(--p-text-muted-color);
    font-size: var(--p-lingo-font-size-small);
}

.set-item {
    display: flex;
    align-items: flex-start;
    justify-content: space-between;
    padding: 0.5rem;
    border-radius: 0.125rem;
}

.set-item:hover {
    background-color: var(--p-highlight-background);
}

.set-item--active {
    background-color: var(--p-highlight-background);
    border-left: 0.1875rem solid var(--p-lingo-selection-indicator-color);
}

.set-info {
    flex: 1;
    min-width: 0;
    font-family: var(--p-lingo-font-family);
}

.set-name {
    font-weight: var(--p-lingo-font-weight-normal);
    font-size: var(--p-lingo-font-size-smallnormal);
    display: flex;
    align-items: center;
    gap: 0.375rem;
}

.set-meta {
    font-size: var(--p-lingo-font-size-xsmall);
    color: var(--p-text-muted-color);
    margin-top: 0.125rem;
}

.set-description {
    max-width: 100%;
    font-size: var(--p-lingo-font-size-small);
    color: var(--p-text-muted-color);
    margin-top: 0.25rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.dialog-content {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
}

.full-width {
    width: 100%;
}
</style>

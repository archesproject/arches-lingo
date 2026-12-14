<script setup lang="ts">
import { ref, useTemplateRef } from "vue";
import { storeToRefs } from "pinia";
import { useGettext } from "vue3-gettext";

import Button from "openvue/button";
import Dialog from "openvue/dialog";
import InputText from "openvue/inputtext";
import Textarea from "openvue/textarea";

import { useLanguageStore } from "@/arches_lingo/stores/useLanguageStore.ts";

import type { ConceptSetItem } from "@/arches_lingo/types.ts";

const { $gettext, interpolate } = useGettext();
const { selectedLanguage } = storeToRefs(useLanguageStore());

defineProps<{
    conceptSets: ConceptSetItem[];
}>();

const emit = defineEmits<{
    (event: "select-set", setItem: ConceptSetItem): void;
    (event: "create-set", name: string, description: string): void;
    (event: "delete-set", setItem: ConceptSetItem): void;
}>();

const setListRoot = useTemplateRef<HTMLElement>("setListRoot");
const showCreateDialog = ref(false);
const newSetName = ref("");
const newSetDescription = ref("");

function formatSetMetadata(setItem: ConceptSetItem): string {
    return interpolate(
        $gettext("%{count} concepts · %{updated}"),
        {
            count: String(setItem.member_count),
            updated: new Date(setItem.updated).toLocaleDateString(
                selectedLanguage.value.code,
            ),
        },
        true,
    );
}

function focusSet(setId: ConceptSetItem["id"]) {
    setListRoot.value
        ?.querySelector<HTMLElement>(`[data-set-id="${setId}"]`)
        ?.focus();
}

function focusNewSetButton() {
    setListRoot.value?.querySelector<HTMLElement>(".new-set-button")?.focus();
}

defineExpose({ focusSet, focusNewSetButton });

function submitCreateSet() {
    const name = newSetName.value.trim();
    if (!name) return;
    emit("create-set", name, newSetDescription.value);
    showCreateDialog.value = false;
    newSetName.value = "";
    newSetDescription.value = "";
}

function cancelCreateDialog() {
    showCreateDialog.value = false;
    newSetName.value = "";
    newSetDescription.value = "";
}
</script>

<template>
    <div
        ref="setListRoot"
        class="concept-set-list"
    >
        <div class="list-actions">
            <Button
                class="new-set-button"
                :label="$gettext('New Set')"
                icon="pi pi-folder"
                size="small"
                @click="showCreateDialog = true"
            />
        </div>

        <!-- Replaces the list when the sets failed to fetch. -->
        <slot
            v-if="$slots['fetch-error']"
            name="fetch-error"
        />
        <div
            v-else-if="conceptSets.length === 0"
            class="empty-message"
        >
            {{ $gettext("No concept sets yet.") }}
        </div>

        <ul
            v-else
            class="sets-list"
        >
            <li
                v-for="setItem in conceptSets"
                :key="setItem.id"
                class="set-item"
            >
                <Button
                    text
                    plain
                    class="set-info"
                    :data-set-id="setItem.id"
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
                    @click="emit('select-set', setItem)"
                >
                    <div class="set-name">
                        <i
                            class="pi pi-folder"
                            aria-hidden="true"
                        />
                        <span>{{ setItem.name }}</span>
                    </div>
                    <div
                        v-if="setItem.description"
                        class="set-description"
                    >
                        {{ setItem.description }}
                    </div>
                    <div class="set-meta">
                        <span>{{ formatSetMetadata(setItem) }}</span>
                    </div>
                </Button>
                <Button
                    icon="pi pi-trash"
                    severity="danger"
                    text
                    rounded
                    size="small"
                    :aria-label="
                        $gettext(
                            'Delete set %{name}',
                            { name: setItem.name },
                            true,
                        )
                    "
                    @click="emit('delete-set', setItem)"
                />
            </li>
        </ul>

        <Dialog
            v-model:visible="showCreateDialog"
            :header="$gettext('New Concept Set')"
            modal
            :style="{ width: 'min(25rem, 100%)' }"
        >
            <div class="dialog-content">
                <label for="new-set-name">{{ $gettext("Name") }}</label>
                <InputText
                    id="new-set-name"
                    v-model="newSetName"
                    :placeholder="$gettext('Set name')"
                    autofocus
                    class="full-width"
                />
                <label for="new-set-description">
                    {{ $gettext("Description") }}
                </label>
                <Textarea
                    id="new-set-description"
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
                    @click="cancelCreateDialog"
                />
                <Button
                    :label="$gettext('Create')"
                    icon="pi pi-check"
                    :disabled="!newSetName.trim()"
                    @click="submitCreateSet"
                />
            </template>
        </Dialog>
    </div>
</template>

<style scoped>
.concept-set-list {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    height: 100%;
    overflow: hidden;
    font-family: var(--p-lingo-font-family);
}

.list-actions {
    display: flex;
    justify-content: flex-end;
    padding: 0.5rem;
    border-bottom: 0.0625rem solid var(--p-lingo-divider-color);
    flex-shrink: 0;
}

.list-actions :deep(.p-button) {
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

.sets-list {
    flex: 1 1 auto;
    overflow-y: auto;
    list-style: none;
    margin: 0;
    padding: 0;
}

.set-item {
    display: flex;
    align-items: center;
    padding: 0 0.25rem 0 0.5rem;
    border-radius: 0.125rem;
}

.set-item:hover {
    background-color: var(--p-highlight-background);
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
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    max-width: 100%;
}

.set-description {
    font-size: var(--p-lingo-font-size-xsmall);
    text-align: start;
    overflow-wrap: anywhere;
}

.set-meta {
    font-size: var(--p-lingo-font-size-xsmall);
    color: var(--p-text-muted-color);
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

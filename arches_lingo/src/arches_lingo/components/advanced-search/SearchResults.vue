<script setup lang="ts">
import { computed, ref, useId, useTemplateRef, watch } from "vue";
import { useGettext } from "vue3-gettext";
import { useRouter } from "vue-router";
import { storeToRefs } from "pinia";

import Button from "openvue/button";
import Checkbox from "openvue/checkbox";
import Paginator from "openvue/paginator";

import LifecycleStateBadge from "@/arches_lingo/components/generic/LifecycleStateBadge.vue";
import DisabledReasonButton from "@/arches_lingo/components/generic/DisabledReasonButton.vue";
import ReconciliationWorksheetExportButton from "@/arches_lingo/components/generic/ReconciliationWorksheetExportButton.vue";

import { useAnnouncer } from "@/arches_lingo/composables/useAnnouncer.ts";
import { useRovingListFocus } from "@/arches_lingo/composables/useRovingListFocus.ts";
import { getItemLabel } from "@/arches_controlled_lists/utils.ts";
import { getConceptIcon, getParentLabels } from "@/arches_lingo/utils.ts";
import { useLanguageStore } from "@/arches_lingo/stores/useLanguageStore.ts";
import { routeNames } from "@/arches_lingo/routes.ts";

import type {
    AdvancedSearchQuery,
    AdvancedSearchResponse,
} from "@/arches_lingo/types.ts";

const { $gettext } = useGettext();
const router = useRouter();
const { announce } = useAnnouncer();

const { selectedLanguage, systemLanguage } = storeToRefs(useLanguageStore());

const props = defineProps<{
    results: AdvancedSearchResponse | null;
    loading: boolean;
    selectedIds: Set<string>;
    allResultsSelected?: boolean;
    // Null hides the worksheet download, e.g. for users who are not editors.
    worksheetQuery: AdvancedSearchQuery | null;
}>();

const emit = defineEmits<{
    (event: "page-change", page: number): void;
    (event: "toggle-select", id: string): void;
    (event: "select-page"): void;
    (event: "select-all"): void;
    (event: "deselect-all"): void;
}>();

const expandedRows = ref<Set<string>>(new Set());
const hasResults = computed(() => Boolean(props.results?.total_results));
const resultsList = useTemplateRef<HTMLUListElement>("resultsList");
const resultActionsHintId = useId();
const {
    activeItemIndex: activeResultIndex,
    getItemTabIndex: getResultTabIndex,
    onListFocusIn: onResultsFocusIn,
    onListKeydown: onResultsKeydown,
} = useRovingListFocus(getResultRows);

watch(
    () => props.results,
    () => {
        activeResultIndex.value = 0;
    },
);

watch(
    () => props.loading,
    (isLoading) => {
        if (isLoading) {
            announce($gettext("Searching..."));
        } else if (props.results?.total_results === 0) {
            announce($gettext("No results found."));
        } else if (props.results) {
            announce(
                $gettext("%{count} results found", {
                    count: String(props.results.total_results),
                }),
            );
        }
    },
    { immediate: true },
);

function getResultLabel(item: AdvancedSearchResponse["data"][number]) {
    return getItemLabel(
        item,
        selectedLanguage.value.code,
        systemLanguage.value.code,
    ).value;
}

function getResultAccessibleName(item: AdvancedSearchResponse["data"][number]) {
    return [getResultLabel(item), item.resource_instance_lifecycle_state_name]
        .filter(Boolean)
        .join(", ");
}

function isResultSelected(id: string) {
    return props.allResultsSelected || props.selectedIds.has(id);
}

function getResultRows() {
    return [
        ...(resultsList.value?.querySelectorAll<HTMLElement>(":scope > li") ??
            []),
    ];
}

function toggleExpand(id: string) {
    const newSet = new Set(expandedRows.value);
    if (newSet.has(id)) {
        newSet.delete(id);
    } else {
        newSet.add(id);
    }
    expandedRows.value = newSet;
}

function navigateToConcept(id: string) {
    const route = router.resolve({
        name: routeNames.concept,
        params: { id },
    });
    window.open(route.href, "_blank");
}

function onPageChange(event: { page: number }) {
    emit("page-change", event.page + 1);
}
</script>

<template>
    <div class="search-results">
        <div
            v-if="results"
            class="results-header"
        >
            <span class="results-count">
                {{
                    $gettext("%{count} results found", {
                        count: String(results.total_results),
                    })
                }}
            </span>
            <span
                role="status"
                class="all-results-status"
            >
                <template v-if="allResultsSelected">
                    {{ $gettext("All results selected") }}
                </template>
            </span>
            <div class="results-actions">
                <ReconciliationWorksheetExportButton
                    v-if="worksheetQuery && results.total_results > 0"
                    :scope="{ query: worksheetQuery }"
                />
                <DisabledReasonButton
                    :label="$gettext('Select Page')"
                    size="small"
                    text
                    :disabled="loading"
                    :is-disabled="!hasResults"
                    :disabled-reason="$gettext('The search found no results.')"
                    @click="$emit('select-page')"
                />
                <DisabledReasonButton
                    :label="$gettext('Select All')"
                    size="small"
                    text
                    :disabled="loading"
                    :is-disabled="!hasResults"
                    :disabled-reason="$gettext('The search found no results.')"
                    @click="$emit('select-all')"
                />
                <DisabledReasonButton
                    :label="$gettext('Deselect All')"
                    size="small"
                    text
                    :disabled="loading"
                    :is-disabled="!hasResults"
                    :disabled-reason="$gettext('The search found no results.')"
                    @click="$emit('deselect-all')"
                />
            </div>
        </div>

        <div
            v-if="loading"
            class="loading-indicator"
        >
            <i
                class="pi pi-spin pi-spinner"
                aria-hidden="true"
            />
            {{ $gettext("Searching...") }}
        </div>

        <div
            v-else-if="results && results.data.length === 0"
            class="no-results"
        >
            {{ $gettext("No results found.") }}
        </div>

        <ul
            v-else-if="results"
            ref="resultsList"
            class="results-list"
            :aria-label="$gettext('Search results')"
            @focusin="onResultsFocusIn"
            @keydown="onResultsKeydown"
        >
            <li
                v-for="(item, resultIndex) in results.data"
                :key="item.id"
                class="result-item"
                :tabindex="getResultTabIndex(resultIndex)"
                :aria-label="getResultAccessibleName(item)"
                :aria-describedby="resultActionsHintId"
            >
                <div class="result-row">
                    <Checkbox
                        :model-value="isResultSelected(item.id)"
                        binary
                        :tabindex="getResultTabIndex(resultIndex)"
                        :aria-label="
                            $gettext(
                                'Select %{label} to add to a concept set',
                                { label: getResultLabel(item) },
                                true,
                            )
                        "
                        @update:model-value="$emit('toggle-select', item.id)"
                    />

                    <Button
                        :icon="
                            expandedRows.has(item.id)
                                ? 'pi pi-chevron-down'
                                : 'pi pi-chevron-right'
                        "
                        text
                        rounded
                        size="small"
                        :aria-label="
                            $gettext(
                                'Details for %{label}',
                                { label: getResultLabel(item) },
                                true,
                            )
                        "
                        :aria-expanded="expandedRows.has(item.id)"
                        :tabindex="getResultTabIndex(resultIndex)"
                        @click="toggleExpand(item.id)"
                    />

                    <div class="result-main">
                        <div class="result-label">
                            <i
                                :class="[getConceptIcon(item), 'concept-icon']"
                                aria-hidden="true"
                            />
                            <span>{{ getResultLabel(item) }}</span>
                            <LifecycleStateBadge
                                :lifecycle-state-id="
                                    item.resource_instance_lifecycle_state_id
                                "
                                :lifecycle-state-name="
                                    item.resource_instance_lifecycle_state_name
                                "
                            />
                        </div>
                        <div class="result-hierarchy">
                            [{{
                                getParentLabels(
                                    item,
                                    selectedLanguage.code,
                                    systemLanguage.code,
                                )
                            }}]
                        </div>
                        <div
                            v-if="item.uri"
                            class="result-uri"
                        >
                            {{ item.uri }}
                        </div>
                    </div>

                    <Button
                        :label="$gettext('View')"
                        icon="pi pi-arrow-right"
                        icon-pos="right"
                        size="small"
                        text
                        class="view-concept-button"
                        :tabindex="getResultTabIndex(resultIndex)"
                        :aria-label="
                            $gettext(
                                'View concept %{label}',
                                { label: getResultLabel(item) },
                                true,
                            )
                        "
                        @click="navigateToConcept(item.id)"
                    />
                </div>

                <div
                    v-if="expandedRows.has(item.id)"
                    class="result-details"
                >
                    <div
                        v-if="item.identifier"
                        class="detail-row"
                    >
                        <span class="detail-label">{{
                            $gettext("Identifier:")
                        }}</span>
                        <span>{{ item.identifier }}</span>
                    </div>

                    <div
                        v-if="item.notes && item.notes.length > 0"
                        class="detail-section"
                    >
                        <span class="detail-label">{{
                            $gettext("Notes:")
                        }}</span>
                        <div
                            v-for="(note, noteIdx) in item.notes"
                            :key="noteIdx"
                            class="note-item"
                        >
                            <span
                                v-if="note.type"
                                class="note-type"
                                >{{ note.type }}</span
                            >
                            <span
                                v-if="note.language"
                                class="note-language"
                                >[{{ note.language }}]</span
                            >
                            <span class="note-content">{{ note.content }}</span>
                        </div>
                    </div>
                </div>
            </li>
        </ul>

        <span
            :id="resultActionsHintId"
            class="p-hidden-accessible"
        >
            {{ $gettext("Press Tab for actions") }}
        </span>

        <Paginator
            v-if="results && results.total_pages > 1"
            :rows="results.results_per_page"
            :total-records="results.total_results"
            :first="(results.current_page - 1) * results.results_per_page"
            @page="onPageChange"
        />
    </div>
</template>

<style scoped>
.search-results {
    display: flex;
    flex-direction: column;
    gap: 0.5rem;
    font-family: var(--p-lingo-font-family);
    flex: 1 1 auto;
    overflow: hidden;
    min-height: 0;
}

.results-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: 0.5rem 0;
    border-bottom: 0.0625rem solid var(--p-lingo-divider-color);
    flex-shrink: 0;
}

.results-count {
    font-weight: var(--p-lingo-font-weight-normal);
    font-size: var(--p-lingo-font-size-smallnormal);
    color: var(--p-text-color);
}

.all-results-status {
    font-size: var(--p-lingo-font-size-xsmall);
    color: var(--p-lingo-accent-color);
}

.results-actions {
    display: flex;
    gap: 0.25rem;
}

.results-actions :deep(.p-button) {
    font-size: var(--p-lingo-font-size-xsmall);
    border-radius: 0.125rem;
}

.loading-indicator {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 0.5rem;
    padding: 2rem;
    color: var(--p-text-muted-color);
    font-size: var(--p-lingo-font-size-small);
}

.no-results {
    text-align: center;
    padding: 2rem;
    color: var(--p-text-muted-color);
    font-size: var(--p-lingo-font-size-small);
}

.results-list {
    display: flex;
    flex-direction: column;
    flex: 1 1 auto;
    overflow-y: auto;
    min-height: 0;
    margin: 0;
    padding: 0;
    list-style: none;
    border: 0.0625rem solid var(--p-lingo-divider-color);
    border-radius: 0.125rem;
}

:deep(.p-paginator) {
    flex-shrink: 0;
}

.result-item {
    border-bottom: 0.0625rem solid var(--p-lingo-divider-color);
}

.result-item:focus-visible {
    outline: 0.125rem solid var(--p-focus-ring-color);
    outline-offset: -0.125rem;
}

.result-item:hover {
    background-color: var(--p-highlight-background);
}

.result-row {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    padding: 0.5rem 0.25rem;
}

.result-main {
    flex: 1;
    min-width: 0;
}

.result-label {
    font-size: var(--p-lingo-font-size-smallnormal);
    font-weight: var(--p-lingo-font-weight-normal);
}

.concept-icon {
    font-size: 0.625rem;
    margin-right: 0.25rem;
}

.result-hierarchy {
    font-size: var(--p-lingo-font-size-xsmall);
    color: var(--p-text-muted-color);
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.result-uri {
    font-size: var(--p-lingo-font-size-xsmall);
    color: var(--p-lingo-accent-color);
    overflow-wrap: break-word;
    word-break: break-all;
    margin-top: 0.125rem;
}

.view-concept-button {
    flex-shrink: 0;
}

.view-concept-button :deep(.p-button) {
    font-size: var(--p-lingo-font-size-small);
    border-radius: 0.125rem;
}

.result-details {
    padding: 0.5rem 0.75rem 0.75rem 3.5rem;
    background-color: var(--p-highlight-background);
    font-size: var(--p-lingo-font-size-small);
    display: flex;
    flex-direction: column;
    gap: 0.375rem;
}

.detail-row {
    display: flex;
    gap: 0.5rem;
}

.detail-label {
    font-weight: var(--p-lingo-font-weight-normal);
    color: var(--p-lingo-muted-strong-color);
    flex-shrink: 0;
}

.detail-section {
    display: flex;
    flex-direction: column;
    gap: 0.25rem;
}

.note-item {
    padding-left: 0.75rem;
    display: flex;
    gap: 0.375rem;
    flex-wrap: wrap;
}

.note-type {
    font-style: italic;
    color: var(--p-lingo-accent-color);
}

.note-language {
    color: var(--p-text-muted-color);
    font-size: var(--p-lingo-font-size-xsmall);
}

.note-content {
    word-break: break-word;
}
</style>

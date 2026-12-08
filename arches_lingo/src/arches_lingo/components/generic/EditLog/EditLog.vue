<script setup lang="ts">
import { computed, inject, nextTick, onMounted, ref } from "vue";
import { storeToRefs } from "pinia";

import { useGettext } from "vue3-gettext";
import { useToast } from "openvue/usetoast";

import Button from "openvue/button";
import Dialog from "openvue/dialog";
import Skeleton from "openvue/skeleton";

import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";

import {
    fetchResourceEditLog,
    revertResourceToTimestamp,
} from "@/arches_lingo/api.ts";
import {
    DANGER,
    DEFAULT_ERROR_TOAST_LIFE,
    DEFAULT_TOAST_LIFE,
    ERROR,
    SUCCESS,
} from "@/arches_lingo/constants.ts";
import { useUserStore } from "@/arches_lingo/stores/useUserStore.ts";
import { focusWithoutScrolling } from "@/arches_lingo/utils.ts";
import { useFetchState } from "@/arches_lingo/composables/useFetchState.ts";

import type { DataComponentMode, EditLogEntry } from "@/arches_lingo/types.ts";

const props = defineProps<{
    mode: DataComponentMode;
    sectionTitle: string;
    componentName: string;
    graphSlug: string;
    resourceInstanceId: string | undefined;
    nodegroupAlias: string;
}>();

const refreshReportSection = inject<(componentName: string) => void>(
    "refreshReportSection",
);

const resourceInstanceLifecycleState = inject<{
    value:
        | {
              can_edit_resource_instances: boolean;
              can_delete_resource_instances: boolean;
          }
        | undefined;
}>("resourceInstanceLifecycleState");

const toast = useToast();
const { $gettext } = useGettext();
const { isEditor } = storeToRefs(useUserStore());

const canEditResourceInstances = computed(() => {
    return Boolean(
        resourceInstanceLifecycleState?.value?.can_edit_resource_instances,
    );
});

const { isLoading, fetchError, trackFetch } = useFetchState({
    initiallyLoading: true,
});
const isReverting = ref(false);

const edits = ref([] as EditLogEntry[]);
const pendingRevertTimestamp = ref<string | null>(null);
const editLogEntriesRef = ref<HTMLElement | null>(null);

const isRevertDialogVisible = computed(
    () => pendingRevertTimestamp.value !== null,
);

const dateTimeFormatter = new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "medium",
});

const tileEditTypes = new Set(["tile create", "tile edit", "tile delete"]);
const nonRevertableEditTypes = new Set(["create", "bulk_create", "delete"]);

const editTypeIconByType = {
    create: "pi-plus-circle",
    bulk_create: "pi-plus-circle",
    delete: "pi-trash",
    "tile create": "pi-plus",
    "tile edit": "pi-pencil",
    "tile delete": "pi-minus-circle",
    update_resource_instance_lifecycle_state: "pi-sync",
} as const;

const editTypeSeverityByType = {
    delete: "danger",
    "tile delete": "danger",
    create: "success",
    bulk_create: "success",
    "tile create": "success",
} as const;

const revertConfirmMessage = computed(() => {
    const timestamp = pendingRevertTimestamp.value;
    if (!timestamp) return "";
    return $gettext(
        "Are you sure you want to revert to the state at %{timestamp}? All changes made after this point will be undone.",
    ).replace("%{timestamp}", formatTimestamp(timestamp));
});

onMounted(loadEditLog);

async function loadEditLog() {
    const resourceInstanceId = props.resourceInstanceId;
    if (!resourceInstanceId) {
        edits.value = [];
        isLoading.value = false;
        return;
    }

    await trackFetch(async () => {
        const responseData = await fetchResourceEditLog(resourceInstanceId);
        edits.value = responseData.edits;
    });
}

function formatTimestamp(timestamp: string) {
    return dateTimeFormatter.format(new Date(timestamp));
}

function formatUser(editEntry: EditLogEntry) {
    const fullName = [editEntry.user_firstname, editEntry.user_lastname]
        .filter(Boolean)
        .join(" ");
    return (
        fullName ||
        editEntry.user_username ||
        editEntry.user_email ||
        $gettext("Unknown")
    );
}

function getEditTypeIcon(editType: string) {
    return (
        editTypeIconByType[editType as keyof typeof editTypeIconByType] ??
        "pi-circle"
    );
}

function getEditTypeSeverity(editType: string) {
    return (
        editTypeSeverityByType[
            editType as keyof typeof editTypeSeverityByType
        ] ?? "info"
    );
}

function isTileEditType(editType: string) {
    return tileEditTypes.has(editType);
}

function formatEditTypeLabel(editEntry: EditLogEntry) {
    if (editEntry.card_name && isTileEditType(editEntry.edittype)) {
        return editEntry.edittype_label.replace("Tile", editEntry.card_name);
    }
    return editEntry.edittype_label;
}

function shouldShowCardNameRow(editEntry: EditLogEntry) {
    return Boolean(editEntry.card_name) && !isTileEditType(editEntry.edittype);
}

function canRevert(editEntry: EditLogEntry) {
    return (
        !nonRevertableEditTypes.has(editEntry.edittype) &&
        isEditor.value &&
        canEditResourceInstances.value
    );
}

function getRevertButtonAriaLabel(editEntry: EditLogEntry) {
    return $gettext(
        "Revert to here: %{editType}, %{timestamp}",
        {
            editType: formatEditTypeLabel(editEntry),
            timestamp: formatTimestamp(editEntry.timestamp),
        },
        true,
    );
}

function confirmRevert(editEntry: EditLogEntry) {
    pendingRevertTimestamp.value = editEntry.timestamp;
}

function cancelRevert() {
    pendingRevertTimestamp.value = null;
}

async function acceptRevert() {
    const resourceInstanceId = props.resourceInstanceId;
    const timestamp = pendingRevertTimestamp.value;

    if (!resourceInstanceId || !timestamp) return;

    pendingRevertTimestamp.value = null;
    isReverting.value = true;

    try {
        const responseData = await revertResourceToTimestamp(
            resourceInstanceId,
            timestamp,
        );
        const isSuccess = responseData.status === "ok";

        toast.add({
            severity: isSuccess ? SUCCESS : "warn",
            life: DEFAULT_TOAST_LIFE,
            summary: isSuccess
                ? $gettext("Resource reverted successfully")
                : $gettext("Resource partially reverted"),
            detail: responseData.errors?.join("; "),
        });

        await loadEditLog();
        refreshReportSection?.("all");
        await nextTick();
        if (editLogEntriesRef.value) {
            focusWithoutScrolling(editLogEntriesRef.value);
        }
    } catch (caughtError) {
        toast.add({
            severity: ERROR,
            life: DEFAULT_ERROR_TOAST_LIFE,
            summary: $gettext("Revert failed"),
            detail:
                caughtError instanceof Error
                    ? caughtError.message
                    : String(caughtError),
        });
    } finally {
        isReverting.value = false;
    }
}
</script>

<template>
    <Dialog
        :visible="isRevertDialogVisible"
        :modal="true"
        :header="$gettext('Confirm Revert')"
        :closable="false"
        @update:visible="cancelRevert"
    >
        <p class="revert-dialog-message">{{ revertConfirmMessage }}</p>
        <template #footer>
            <Button
                :label="$gettext('Cancel')"
                severity="secondary"
                outlined
                autofocus
                @click="cancelRevert"
            />
            <Button
                :label="$gettext('Revert')"
                :severity="DANGER"
                :loading="isReverting"
                @click="acceptRevert"
            />
        </template>
    </Dialog>

    <div class="edit-log">
        <Skeleton
            v-if="isLoading"
            style="width: 100%; height: 16rem"
        />
        <FetchErrorMessage
            v-else-if="fetchError"
            :summary="$gettext('Unable to fetch edit history')"
            :error="fetchError"
            @retry="loadEditLog"
        />

        <div
            v-else-if="!edits.length"
            class="no-edits"
        >
            <i
                class="pi pi-history no-edits-icon"
                aria-hidden="true"
            />
            <p>{{ $gettext("No edit history found.") }}</p>
        </div>

        <ul
            v-else
            ref="editLogEntriesRef"
            class="edit-log-entries"
            :aria-label="$gettext('Edit history')"
        >
            <li
                v-for="(edit, index) in edits"
                :key="edit.editlogid"
                class="edit-entry"
            >
                <div class="edit-entry-timeline">
                    <div
                        :class="[
                            'edit-type-dot',
                            `edit-type-${getEditTypeSeverity(edit.edittype)}`,
                        ]"
                    >
                        <i
                            :class="['pi', getEditTypeIcon(edit.edittype)]"
                            aria-hidden="true"
                        />
                    </div>
                    <div
                        v-if="index < edits.length - 1"
                        class="timeline-line"
                    />
                </div>

                <div class="edit-entry-body">
                    <div class="edit-entry-top">
                        <span class="edit-type-label">
                            {{ formatEditTypeLabel(edit) }}
                        </span>
                        <Button
                            v-if="canRevert(edit)"
                            class="revert-button"
                            severity="secondary"
                            size="small"
                            :label="$gettext('Revert to here')"
                            :aria-label="getRevertButtonAriaLabel(edit)"
                            :loading="isReverting"
                            :disabled="isReverting"
                            @click="confirmRevert(edit)"
                        />
                    </div>

                    <div
                        v-if="shouldShowCardNameRow(edit)"
                        class="edit-card-name"
                    >
                        <i
                            class="pi pi-table"
                            aria-hidden="true"
                        />
                        {{ edit.card_name }}
                    </div>

                    <div class="edit-meta">
                        <span class="edit-user">
                            <i
                                class="pi pi-user"
                                aria-hidden="true"
                            />
                            {{ formatUser(edit) }}
                        </span>
                        <span class="edit-timestamp">
                            <i
                                class="pi pi-clock"
                                aria-hidden="true"
                            />
                            {{ formatTimestamp(edit.timestamp) }}
                        </span>
                    </div>
                </div>
            </li>
        </ul>
    </div>
</template>

<style scoped>
.edit-log {
    display: flex;
    flex-direction: column;
    height: 100%;
    overflow: hidden;
}

.edit-log-header {
    padding: 0.75rem 1rem 0.5rem;
    border-bottom: 0.0625rem solid var(--p-header-toolbar-border);
    background: var(--p-header-background);
}

.edit-log-header h3 {
    margin: 0;
    font-size: var(--p-lingo-font-size-medium);
    font-weight: var(--p-lingo-font-weight-normal);
}

.edit-log-entries {
    overflow-y: auto;
    flex: 1;
    margin: 0;
    padding: 0.75rem 1rem;
    list-style: none;
}

.no-edits {
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    padding: 3rem 1rem;
    color: var(--p-inputtext-placeholder-color);
    gap: 0.5rem;
}

.no-edits-icon {
    font-size: 2rem;
}

.edit-entry {
    display: flex;
    gap: 0.75rem;
    padding: 0.5rem 0.5rem 0 0.5rem;
    border-radius: 0.25rem;
}

.edit-entry:hover {
    background: var(--p-surface-100);
}

.edit-entry-timeline {
    display: flex;
    flex-direction: column;
    align-items: center;
    flex-shrink: 0;
    width: 1.75rem;
}

.edit-type-dot {
    width: 1.75rem;
    height: 1.75rem;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
    font-size: 0.75rem;
}

.edit-type-dot.edit-type-info {
    background: var(--p-primary-100);
    color: var(--p-primary-600);
    border: 0.0625rem solid var(--p-primary-300);
}

.edit-type-dot.edit-type-success {
    background: var(--p-green-100);
    color: var(--p-green-700);
    border: 0.0625rem solid var(--p-green-300);
}

.edit-type-dot.edit-type-danger {
    background: var(--p-red-100);
    color: var(--p-red-700);
    border: 0.0625rem solid var(--p-red-300);
}

.timeline-line {
    width: 0.125rem;
    flex: 1;
    min-height: 1rem;
    background: var(--p-highlight-focus-background);
    margin: 0.25rem 0;
}

.edit-entry-body {
    flex: 1;
    padding-bottom: 1rem;
    min-width: 0;
}

.edit-entry-top {
    display: flex;
    justify-content: space-between;
    align-items: center;
    gap: 0.5rem;
    flex-wrap: wrap;
}

.edit-type-label {
    font-size: var(--p-lingo-font-size-smallnormal);
    font-weight: var(--p-lingo-font-weight-normal);
    color: var(--p-content-color);
}

.revert-button {
    font-size: var(--p-lingo-font-size-xsmall);
    border-radius: 0.125rem;
    flex-shrink: 0;
}

.edit-card-name {
    font-size: var(--p-lingo-font-size-xsmall);
    color: var(--p-lingo-accent-color);
    margin-top: 0.2rem;
    display: flex;
    align-items: center;
    gap: 0.25rem;
}

.edit-meta {
    display: flex;
    flex-wrap: wrap;
    gap: 0.75rem;
    margin-top: 0.3rem;
}

.revert-dialog-message {
    margin: 0;
    font-size: var(--p-lingo-font-size-smallnormal);
}

.edit-user,
.edit-timestamp {
    display: flex;
    align-items: center;
    gap: 0.25rem;
    font-size: var(--p-lingo-font-size-xsmall);
    color: var(--p-inputtext-placeholder-color);
}
</style>

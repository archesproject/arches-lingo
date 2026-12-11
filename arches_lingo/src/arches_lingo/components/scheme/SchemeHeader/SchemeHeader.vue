<script setup lang="ts">
import { computed, inject, onMounted, ref, watch } from "vue";
import { useGettext } from "vue3-gettext";

import { useDialogFocusReturn } from "@/arches_lingo/composables/useDialogFocusReturn.ts";
import { useEditorDirtyState } from "@/arches_lingo/composables/useEditorDirtyState.ts";
import { useEditLog } from "@/arches_lingo/composables/useEditLog.ts";
import { setPageTitleDetail } from "@/arches_lingo/composables/usePageTitle.ts";

import { useConfirm } from "openvue/useconfirm";
import { useRouter } from "vue-router";
import { useToast } from "openvue/usetoast";
import { storeToRefs } from "pinia";

import Skeleton from "openvue/skeleton";
import ConfirmDialog from "openvue/confirmdialog";
import Dialog from "openvue/dialog";
import Button from "openvue/button";

import ExportThesauri from "@/arches_lingo/components/scheme/SchemeHeader/components/ExportThesauri.vue";
import LifecycleButtons from "@/arches_lingo/components/scheme/SchemeHeader/components/LifecycleButtons.vue";
import ReinstateDialog from "@/arches_lingo/components/generic/ReinstateDialog.vue";
import SchemeIdentifierField from "@/arches_lingo/components/scheme/SchemeHeader/components/SchemeIdentifierField.vue";
import SchemeURITemplateField from "@/arches_lingo/components/scheme/SchemeHeader/components/SchemeURITemplateField.vue";
import SchemeAttributionField from "@/arches_lingo/components/scheme/SchemeHeader/components/SchemeAttributionField.vue";
import SchemeReconciliationServiceField from "@/arches_lingo/components/scheme/SchemeHeader/components/SchemeReconciliationServiceField.vue";
import ConceptIdentifierCounterField from "@/arches_lingo/components/scheme/SchemeHeader/components/ConceptIdentifierCounterField.vue";
import GetAsMenu from "@/arches_lingo/components/generic/GetAsMenu.vue";
import LifecycleStateBadge from "@/arches_lingo/components/generic/LifecycleStateBadge.vue";
import MatchLinkImportDialog from "@/arches_lingo/components/generic/MatchLinkImportDialog/MatchLinkImportDialog.vue";
import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";

import {
    DANGER,
    DEFAULT_ERROR_TOAST_LIFE,
    DEFAULT_TOAST_LIFE,
    ERROR,
    LOCKED_LIFECYCLE_STATE_ID,
    NEW_CONCEPT,
    PUBLISHED_LIFECYCLE_STATE_ID,
    SECONDARY,
    SUCCESS,
} from "@/arches_lingo/constants.ts";
import { PREF_LABEL } from "@/arches_controlled_lists/constants.ts";

import {
    deleteScheme,
    fetchSchemeDeletionConceptCount,
    fetchSchemeResource,
    fetchResourceIdentifiers,
    fetchConceptIdentifierCounter,
    fetchSchemeAttribution,
    fetchSchemeURITemplate,
    fetchResourceInstanceLifecycleState,
    fetchSchemeLabelCounts,
    lockScheme,
    unlockScheme,
    unretireSchemeConcepts,
} from "@/arches_lingo/api.ts";
import { useCopyToClipboard } from "@/arches_lingo/composables/useCopyToClipboard.ts";
import { useResourceStore } from "@/arches_lingo/composables/useResourceStore.ts";
import { useUserStore } from "@/arches_lingo/stores/useUserStore.ts";
import { useAppSettingsStore } from "@/arches_lingo/stores/useAppSettingsStore.ts";
import {
    extractDescriptors,
    navigateToSchemeOrConcept,
} from "@/arches_lingo/utils.ts";
import { getItemLabel } from "@/arches_controlled_lists/utils.ts";
import { useLanguageStore } from "@/arches_lingo/stores/useLanguageStore.ts";

import type {
    DataComponentMode,
    LanguageLabelCount,
    ResourceInstanceResult,
    SchemeHeader,
    ResourceInstanceLifecycleState,
} from "@/arches_lingo/types.ts";
import type { Label, Labellable } from "@/arches_controlled_lists/types";
import { routeNames } from "@/arches_lingo/routes.ts";
import { useFetchState } from "@/arches_lingo/composables/useFetchState.ts";

type ConceptIdentifierCounter = {
    scheme_resource_instance_id: string;
    start_number: number;
    next_number: number;
};

type SchemeURITemplate = {
    scheme_resource_instance_id: string;
    url_template: string;
};

type SchemeAttribution = {
    scheme_resource_instance_id: string;
    attribution: string;
};

const props = defineProps<{
    mode: DataComponentMode;
    sectionTitle: string;
    componentName: string;
    graphSlug: string;
    resourceInstanceId: string | undefined;
    nodegroupAlias: string;
}>();

const refreshSchemeHierarchy = inject<() => void>("refreshSchemeHierarchy");
const { openEditLog } = useEditLog(() => props.graphSlug);

const confirm = useConfirm();
const router = useRouter();
const toast = useToast();
const { copyToClipboard } = useCopyToClipboard();
const { $gettext, $ngettext, interpolate } = useGettext();
const { selectedLanguage, systemLanguage } = storeToRefs(useLanguageStore());
const { isEditorDirty } = useEditorDirtyState();

const scheme = ref<ResourceInstanceResult>();
const schemeResource = ref<Labellable>();
const label = ref<Label>();
watch(() => label.value?.value, setPageTitleDetail);
const data = ref<SchemeHeader>();
const labelCounts = ref<LanguageLabelCount[]>([]);
const labelCountsLoading = ref(false);
const labelCountsFetchError = ref<unknown>();
const showAllLanguages = ref(false);

const LANGUAGE_CHIPS_TRUNCATE_COUNT = 8;

const visibleLabelCounts = computed(() => {
    if (showAllLanguages.value) return labelCounts.value;
    return labelCounts.value.slice(0, LANGUAGE_CHIPS_TRUNCATE_COUNT);
});

const hiddenLanguageCount = computed(
    () => labelCounts.value.length - LANGUAGE_CHIPS_TRUNCATE_COUNT,
);

const visibleLabelChips = computed(() =>
    visibleLabelCounts.value.map((entry) => ({
        key: entry.code,
        label: interpolate(
            $gettext("%{language} (%{code}): %{count}"),
            { language: entry.language, code: entry.code, count: entry.count },
            true,
        ),
    })),
);

const showMoreLabel = computed(() =>
    $ngettext(
        "+%{count} more language",
        "+%{count} more languages",
        hiddenLanguageCount.value,
        { count: String(hiddenLanguageCount.value) },
    ),
);

const isLoading = ref(true);
// The scheme resource (shared store) and the header's own metadata fetch
// separately, so each keeps its error and Retry re-runs only what failed. A
// failed lifecycle state keeps the rest of the header on screen.
const resourceFetchError = ref<unknown>();
const { fetchError: metadataFetchError, trackFetch: trackMetadataFetch } =
    useFetchState();
const {
    fetchError: lifecycleStateFetchError,
    trackFetch: trackLifecycleStateFetch,
} = useFetchState();
const headerFetchError = computed(
    () => resourceFetchError.value ?? metadataFetchError.value,
);
const showExportDialog = ref(false);
const showMatchLinkImportDialog = ref(false);
const exportDialogKey = ref(0);
const schemeNameHeadingRef = ref<HTMLElement | null>(null);

const {
    isDialogMounted: isLockDialogMounted,
    isDialogVisible: isLockDialogVisible,
    openDialog: openLockDialog,
    closeDialog: closeLockDialog,
    onDialogAfterHide: onLockDialogAfterHide,
} = useDialogFocusReturn(getSchemeNameHeading);
const {
    isDialogMounted: isRetireDialogMounted,
    isDialogVisible: isRetireDialogVisible,
    openDialog: openRetireDialog,
    closeDialog: closeRetireDialog,
    onDialogAfterHide: onRetireDialogAfterHide,
} = useDialogFocusReturn(getSchemeNameHeading);
const {
    isDialogMounted: isReinstateDialogMounted,
    isDialogVisible: isReinstateDialogVisible,
    openDialog: openReinstateDialog,
    closeDialog: closeReinstateDialog,
    onDialogAfterHide: onReinstateDialogAfterHide,
} = useDialogFocusReturn(getSchemeNameHeading);
const isReinstateLoading = ref(false);
const pendingReinstateStateId = ref<string | undefined>();
const pendingRetireStateId = ref<string | undefined>();
const lifecycleButtonsRef = ref<InstanceType<typeof LifecycleButtons> | null>(
    null,
);
const identifierValue = ref<string>();

const resourceIdentifierId = ref<number | undefined>();

const conceptIdentifierCounter = ref<ConceptIdentifierCounter | undefined>();

const schemeURITemplate = ref<SchemeURITemplate | undefined>();

const schemeAttribution = ref<SchemeAttribution | undefined>();

const currentLifecycleState = ref<ResourceInstanceLifecycleState | undefined>();

const hasPersistedResourceInstance = computed(() => {
    return Boolean(props.resourceInstanceId);
});

const store = useResourceStore();
const { isEditor, isLingoAdmin, canExport } = storeToRefs(useUserStore());
const { publicServerAddress, reconciliationEnabled } = storeToRefs(
    useAppSettingsStore(),
);

const isLocked = computed(
    () => currentLifecycleState.value?.id === LOCKED_LIFECYCLE_STATE_ID,
);
// Only published and locked schemes are offered by the reconciliation service.
const isReconcilable = computed(
    () =>
        reconciliationEnabled.value &&
        (isLocked.value ||
            currentLifecycleState.value?.id === PUBLISHED_LIFECYCLE_STATE_ID),
);
const isLockLoading = ref(false);
const isDeleteLoading = ref(false);

watch(
    [() => store.resource.value, () => store.error.value],
    async ([resource, storeError]) => {
        if (storeError) {
            resourceFetchError.value = storeError;
            isLoading.value = false;
            return;
        }
        if (!resource || !props.resourceInstanceId) return;

        // A section's Retry may have reloaded the shared resource.
        resourceFetchError.value = undefined;

        try {
            scheme.value = resource;

            const schemeResource = await fetchSchemeResource(
                props.resourceInstanceId,
            );

            label.value = getItemLabel(
                schemeResource,
                selectedLanguage.value.code,
                systemLanguage.value.code,
            );

            extractSchemeHeaderData(resource);

            fetchLabelCounts();
        } catch (error) {
            resourceFetchError.value = error;
        } finally {
            isLoading.value = false;
        }
    },
    { immediate: true },
);

const canEditResourceInstances = computed(() => {
    return (
        isEditor.value &&
        !isLocked.value &&
        hasPersistedResourceInstance.value &&
        Boolean(currentLifecycleState.value?.can_edit_resource_instances)
    );
});

const canDeleteResourceInstances = computed(() => {
    return (
        isEditor.value &&
        !isLocked.value &&
        hasPersistedResourceInstance.value &&
        Boolean(currentLifecycleState.value?.can_delete_resource_instances)
    );
});

const canAddTopConcept = computed(() => {
    return canEditResourceInstances.value;
});

const defaultSchemeURITemplate = computed(() => {
    const baseUrl = publicServerAddress.value?.trim();
    if (!baseUrl) {
        return undefined;
    }

    const normalizedBaseUrl = baseUrl.replace(/\/+$/, "");
    return `${normalizedBaseUrl}/schemes/<scheme_identifier>/concepts/<concept_identifier>`;
});

const schemeUri = computed(() => {
    return (
        scheme.value?.aliased_data?.uri?.aliased_data?.uri_content
            ?.display_value || null
    );
});

function getSchemeNameHeading() {
    return schemeNameHeadingRef.value;
}

async function copyUriToClipboard(uri: string): Promise<void> {
    await copyToClipboard(uri, {
        copiedSummary: $gettext("URI copied to clipboard"),
        failedSummary: $gettext("Unable to copy the URI"),
    });
}

onMounted(async () => {
    if (!props.resourceInstanceId) {
        label.value = {
            value: $gettext("New Scheme"),
            language_id: selectedLanguage.value.code,
            valuetype_id: PREF_LABEL,
        };
        isLoading.value = false;
        return;
    }

    // Resource data is fetched via the store watch above
    fetchLifecycleState();
    await fetchSchemeMetadata();
});

function fetchLabelCounts() {
    if (!props.resourceInstanceId) return;
    labelCountsLoading.value = true;
    labelCountsFetchError.value = undefined;
    fetchSchemeLabelCounts(props.resourceInstanceId)
        .then((counts) => {
            labelCounts.value = counts;
        })
        .catch((error) => {
            labelCountsFetchError.value = error;
        })
        .finally(() => {
            labelCountsLoading.value = false;
        });
}

async function fetchSchemeMetadata() {
    const resourceInstanceId = props.resourceInstanceId;
    if (!resourceInstanceId) return;
    await trackMetadataFetch(async () => {
        const [
            fetchedResourceIdentifiers,
            fetchedConceptIdentifierCounter,
            fetchedSchemeURITemplate,
            fetchedSchemeAttribution,
        ] = await Promise.all([
            fetchResourceIdentifiers(resourceInstanceId),
            fetchConceptIdentifierCounter(resourceInstanceId).catch(
                () => undefined,
            ),
            fetchSchemeURITemplate(resourceInstanceId).catch(() => undefined),
            fetchSchemeAttribution(resourceInstanceId).catch(() => undefined),
        ]);

        identifierValue.value = fetchedResourceIdentifiers?.[0]?.identifier;
        resourceIdentifierId.value = fetchedResourceIdentifiers?.[0]?.id;

        conceptIdentifierCounter.value = fetchedConceptIdentifierCounter;
        schemeURITemplate.value = fetchedSchemeURITemplate;
        schemeAttribution.value = fetchedSchemeAttribution;
    });
}

async function fetchLifecycleState() {
    const resourceInstanceId = props.resourceInstanceId;
    if (!resourceInstanceId) return;
    await trackLifecycleStateFetch(async () => {
        currentLifecycleState.value =
            (await fetchResourceInstanceLifecycleState(
                resourceInstanceId,
            )) as ResourceInstanceLifecycleState;
    });
}

function retryFetch() {
    if (metadataFetchError.value) {
        fetchSchemeMetadata();
    }
    // Its own message sits inside the header, hidden while the header errors.
    if (labelCountsFetchError.value) {
        fetchLabelCounts();
    }
    if (resourceFetchError.value) {
        resourceFetchError.value = undefined;
        isLoading.value = true;
        store.refreshResource();
    }
}

function handleLockToggle() {
    if (!props.resourceInstanceId) return;
    openLockDialog();
}

async function onLockConfirmed() {
    if (!props.resourceInstanceId) return;
    isLockLoading.value = true;
    closeLockDialog();
    try {
        if (isLocked.value) {
            await unlockScheme(props.resourceInstanceId);
        } else {
            await lockScheme(props.resourceInstanceId);
        }
        window.location.reload();
    } catch (error) {
        toast.add({
            severity: ERROR,
            life: DEFAULT_ERROR_TOAST_LIFE,
            summary: $gettext("Error changing lock"),
            detail: error instanceof Error ? error.message : undefined,
        });
    } finally {
        isLockLoading.value = false;
    }
}

function openExportDialog() {
    exportDialogKey.value++;
    showExportDialog.value = true;
}

function addTopConcept() {
    const schemeId = props.resourceInstanceId;
    if (!schemeId) {
        return;
    }
    navigateToSchemeOrConcept(router, NEW_CONCEPT, {
        scheme: schemeId,
        parent: schemeId,
    });
}

function extractSchemeHeaderData(scheme: ResourceInstanceResult) {
    const name = scheme?.name;
    const descriptor = extractDescriptors(scheme, selectedLanguage.value);
    const principalUser = scheme?.principal_user_display_name ?? undefined;

    data.value = {
        name: name,
        descriptor: descriptor,
        principalUser: principalUser,
        lifeCycleState: currentLifecycleState.value?.name || "--",
    };
}

watch(
    () => selectedLanguage.value.code,
    (newCode) => {
        if (schemeResource.value) {
            label.value = getItemLabel(
                schemeResource.value,
                newCode,
                systemLanguage.value.code,
            );
        }
        if (scheme.value) {
            extractSchemeHeaderData(scheme.value);
        }
    },
);

function onIdentifierUpdate(updatedIdentifier: {
    identifierValue: string | undefined;
    resourceIdentifierId: number | undefined;
}) {
    identifierValue.value = updatedIdentifier.identifierValue;
    resourceIdentifierId.value = updatedIdentifier.resourceIdentifierId;
}

function onSchemeURITemplateUpdate(updatedTemplate: {
    schemeURITemplate: SchemeURITemplate | undefined;
}) {
    schemeURITemplate.value = updatedTemplate.schemeURITemplate;
}

function onSchemeAttributionUpdate(updatedAttribution: {
    schemeAttribution: SchemeAttribution | undefined;
}) {
    schemeAttribution.value = updatedAttribution.schemeAttribution;
}

function onConceptIdentifierCounterUpdate(updatedCounter: {
    conceptIdentifierCounter: ConceptIdentifierCounter | undefined;
}) {
    conceptIdentifierCounter.value = updatedCounter.conceptIdentifierCounter;
}

function showDeleteError(error: unknown) {
    toast.add({
        severity: ERROR,
        life: DEFAULT_ERROR_TOAST_LIFE,
        summary: $gettext("Error deleting scheme"),
        detail: error instanceof Error ? error.message : undefined,
    });
}

function getDeleteConfirmationMessage(
    schemeName: string,
    conceptCount: number,
) {
    const messageValues = { name: schemeName, count: String(conceptCount) };

    if (conceptCount === 0 && isEditorDirty.value) {
        return interpolate(
            $gettext(
                'Delete the scheme "%{name}" and discard your unsaved changes? This cannot be undone.',
            ),
            messageValues,
            true,
        );
    }
    if (conceptCount === 0) {
        return interpolate(
            $gettext('Delete the scheme "%{name}"? This cannot be undone.'),
            messageValues,
            true,
        );
    }
    if (isEditorDirty.value) {
        return interpolate(
            $ngettext(
                'Delete the scheme "%{name}" and its %{count} concept, and discard your unsaved changes? This cannot be undone.',
                'Delete the scheme "%{name}" and its %{count} concepts, and discard your unsaved changes? This cannot be undone.',
                conceptCount,
            ),
            messageValues,
            true,
        );
    }
    return interpolate(
        $ngettext(
            'Delete the scheme "%{name}" and its %{count} concept? This cannot be undone.',
            'Delete the scheme "%{name}" and its %{count} concepts? This cannot be undone.',
            conceptCount,
        ),
        messageValues,
        true,
    );
}

async function confirmDelete() {
    if (!scheme.value) {
        return;
    }
    const schemeId = scheme.value.resourceinstanceid;
    const schemeName = label.value?.value || $gettext("Untitled");

    let conceptCount: number;
    isDeleteLoading.value = true;
    try {
        conceptCount = await fetchSchemeDeletionConceptCount(schemeId);
    } catch (error) {
        showDeleteError(error);
        return;
    } finally {
        isDeleteLoading.value = false;
    }

    confirm.require({
        header: $gettext("Delete Scheme"),
        message: getDeleteConfirmationMessage(schemeName, conceptCount),
        group: "delete-scheme",
        accept: async () => {
            isDeleteLoading.value = true;
            try {
                await deleteScheme(schemeId);
            } catch (error) {
                isDeleteLoading.value = false;
                showDeleteError(error);
                return;
            }
            // The scheme is gone, so its unsaved edits can't be saved, and the
            // unsaved-changes guard mustn't keep the user on the deleted page.
            isEditorDirty.value = false;
            await router.push({ name: routeNames.schemes });
            refreshSchemeHierarchy!();
            toast.add({
                severity: SUCCESS,
                life: DEFAULT_TOAST_LIFE,
                summary: interpolate(
                    $gettext('Scheme "%{name}" deleted'),
                    { name: schemeName },
                    true,
                ),
            });
        },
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

function onLifecycleStateChange(
    nextLifecycleState: ResourceInstanceLifecycleState,
) {
    currentLifecycleState.value = nextLifecycleState;

    if (data.value) {
        data.value.lifeCycleState = nextLifecycleState.name;
    }

    window.location.reload();
}

function onRetireRequested(nextStateId: string) {
    pendingRetireStateId.value = nextStateId;
    openRetireDialog();
}

function onRetireConfirmed() {
    if (!pendingRetireStateId.value) return;
    lifecycleButtonsRef.value?.transitionLifecycleState(
        pendingRetireStateId.value,
    );
    closeRetireDialog();
    pendingRetireStateId.value = undefined;
}

function onReinstateRequested(nextStateId: string) {
    pendingReinstateStateId.value = nextStateId;
    openReinstateDialog();
}

async function onReinstateConfirmed(cascade: boolean) {
    if (!props.resourceInstanceId || !pendingReinstateStateId.value) {
        return;
    }

    isReinstateLoading.value = true;
    try {
        if (cascade) {
            await unretireSchemeConcepts(props.resourceInstanceId);
        }
        lifecycleButtonsRef.value?.transitionLifecycleState(
            pendingReinstateStateId.value,
        );
    } catch (error) {
        toast.add({
            severity: ERROR,
            life: DEFAULT_ERROR_TOAST_LIFE,
            summary: $gettext("Error reinstating scheme"),
            detail: error instanceof Error ? error.message : undefined,
        });
    } finally {
        isReinstateLoading.value = false;
        closeReinstateDialog();
        pendingReinstateStateId.value = undefined;
    }
}
</script>

<template>
    <ConfirmDialog group="delete-scheme" />
    <Dialog
        v-if="isLockDialogMounted"
        :visible="isLockDialogVisible"
        :modal="true"
        :dismissable-mask="false"
        :header="isLocked ? $gettext('Unlock scheme') : $gettext('Lock scheme')"
        @update:visible="closeLockDialog()"
        @after-hide="onLockDialogAfterHide"
    >
        <p v-if="isLocked">
            {{
                $gettext(
                    "Unlocking will return this scheme to Editing state and allow edits by all editors.",
                )
            }}
        </p>
        <p v-else>
            {{
                $gettext(
                    "Locking will prevent all edits to this scheme and its concepts.",
                )
            }}
        </p>
        <template #footer>
            <Button
                :label="$gettext('Cancel')"
                :severity="SECONDARY"
                :outlined="true"
                @click="closeLockDialog()"
            />
            <Button
                :label="isLocked ? $gettext('Unlock') : $gettext('Lock')"
                severity="warn"
                @click="onLockConfirmed"
            />
        </template>
    </Dialog>
    <Dialog
        v-if="isRetireDialogMounted"
        :visible="isRetireDialogVisible"
        :modal="true"
        :dismissable-mask="false"
        :header="$gettext('Confirmation')"
        @update:visible="closeRetireDialog()"
        @after-hide="onRetireDialogAfterHide"
    >
        <p>
            {{
                $gettext(
                    "Are you sure you want to retire this vocabulary? All concepts within it will also be retired.",
                )
            }}
        </p>
        <template #footer>
            <Button
                :label="$gettext('Cancel')"
                :severity="SECONDARY"
                :outlined="true"
                @click="closeRetireDialog()"
            />
            <Button
                :label="$gettext('Retire')"
                :severity="DANGER"
                @click="onRetireConfirmed"
            />
        </template>
    </Dialog>
    <ReinstateDialog
        v-if="isReinstateDialogMounted && resourceInstanceId"
        :visible="isReinstateDialogVisible"
        :resource-id="resourceInstanceId"
        :resource-name="label?.value"
        resource-type="scheme"
        :is-loading="isReinstateLoading"
        @confirm="onReinstateConfirmed"
        @cancel="closeReinstateDialog()"
        @after-hide="onReinstateDialogAfterHide"
    />
    <MatchLinkImportDialog
        v-if="showMatchLinkImportDialog"
        :scheme-id="props.resourceInstanceId"
        @close="showMatchLinkImportDialog = false"
    />
    <ExportThesauri
        v-if="scheme && showExportDialog"
        :key="exportDialogKey"
        :resource-id="scheme.resourceinstanceid"
        :resource-name="label?.value"
    />
    <Skeleton
        v-if="isLoading"
        height="9rem"
        class="loading-skeleton"
    />
    <FetchErrorMessage
        v-else-if="headerFetchError"
        :subject="$gettext('scheme')"
        :error="headerFetchError"
        is-page-level
        @retry="retryFetch"
    />

    <div
        v-else
        class="scheme-header"
    >
        <div class="scheme-header-panel">
            <div class="scheme-header-toolbar">
                <div class="scheme-title">
                    <h1 ref="schemeNameHeadingRef">
                        <span class="scheme-title-text">{{
                            label?.value
                        }}</span>
                        <span
                            v-if="label?.language_id"
                            class="scheme-label-lang"
                        >
                            ({{ label?.language_id }})
                        </span>
                    </h1>
                </div>

                <div
                    v-if="props?.resourceInstanceId !== undefined"
                    class="header-buttons"
                >
                    <Button
                        :aria-label="$gettext('Edit History')"
                        class="add-button"
                        @click="openEditLog"
                    >
                        <span><i class="pi pi-history"></i></span>
                        <span>{{ $gettext("History") }}</span>
                    </Button>
                    <Button
                        v-if="canExport"
                        :aria-label="$gettext('Export')"
                        class="add-button"
                        @click="openExportDialog"
                    >
                        <span><i class="pi pi-cloud-download"></i></span>
                        <span>{{ $gettext("Export") }}</span>
                    </Button>
                    <Button
                        v-if="isEditor && (!isLocked || isLingoAdmin)"
                        class="add-button"
                        :aria-label="$gettext('Import Match Links')"
                        @click="showMatchLinkImportDialog = true"
                    >
                        <span><i class="pi pi-link"></i></span>
                        <span>{{ $gettext("Import Match Links") }}</span>
                    </Button>

                    <Button
                        v-if="canAddTopConcept"
                        icon="pi pi-plus-circle"
                        :label="$gettext('Add Top Concept')"
                        class="add-button"
                        @click="addTopConcept"
                    />

                    <Button
                        v-if="canDeleteResourceInstances"
                        icon="pi pi-trash"
                        severity="danger"
                        class="delete-button"
                        :label="$gettext('Delete')"
                        :aria-label="$gettext('Delete Scheme')"
                        :loading="isDeleteLoading"
                        @click="confirmDelete"
                    />

                    <Button
                        v-if="isLingoAdmin"
                        :icon="isLocked ? 'pi pi-lock-open' : 'pi pi-lock'"
                        :label="
                            isLocked ? $gettext('Unlock') : $gettext('Lock')
                        "
                        :loading="isLockLoading"
                        severity="warn"
                        @click="handleLockToggle"
                    />

                    <LifecycleButtons
                        v-if="
                            isEditor && !isLocked && !lifecycleStateFetchError
                        "
                        ref="lifecycleButtonsRef"
                        :resource-instance-id="props.resourceInstanceId"
                        @change="onLifecycleStateChange"
                        @retire-requested="onRetireRequested"
                        @reinstate-requested="onReinstateRequested"
                    />
                </div>
            </div>

            <div class="header-content">
                <div class="header-row">
                    <SchemeIdentifierField
                        :resource-instance-id="props.resourceInstanceId"
                        :identifier-value="identifierValue"
                        :resource-identifier-id="resourceIdentifierId"
                        :can-edit-resource-instances="canEditResourceInstances"
                        @update="onIdentifierUpdate"
                    />
                    <div class="header-item">
                        <span class="header-item-label">{{
                            $gettext("URI: ")
                        }}</span>
                        <div
                            v-if="schemeUri"
                            class="uri-display"
                        >
                            <Button
                                :label="schemeUri"
                                :aria-label="
                                    $gettext(
                                        '%{uri} (opens in a new tab)',
                                        { uri: schemeUri },
                                        true,
                                    )
                                "
                                class="scheme-uri"
                                variant="link"
                                as="a"
                                :href="schemeUri"
                                target="_blank"
                                rel="noopener"
                                icon="pi pi-external-link"
                                icon-pos="right"
                            ></Button>
                            <Button
                                icon="pi pi-copy"
                                class="uri-copy-button"
                                variant="link"
                                :aria-label="$gettext('Copy URI')"
                                @click="copyUriToClipboard(schemeUri)"
                            ></Button>
                            <GetAsMenu
                                resource-type="scheme"
                                :resource-instance-id="
                                    props.resourceInstanceId!
                                "
                                :file-base-name="
                                    identifierValue || props.resourceInstanceId!
                                "
                                :lifecycle-state-id="currentLifecycleState?.id"
                            />
                        </div>
                        <span
                            v-else
                            class="header-item-value"
                            >{{ $gettext("No URI assigned") }}</span
                        >
                    </div>
                </div>

                <div class="header-row">
                    <SchemeURITemplateField
                        :resource-instance-id="props.resourceInstanceId"
                        :can-edit-resource-instances="canEditResourceInstances"
                        :scheme-u-r-i-template="schemeURITemplate"
                        :default-scheme-u-r-i-template="
                            defaultSchemeURITemplate
                        "
                        @update="onSchemeURITemplateUpdate"
                    />
                </div>

                <div
                    v-if="isReconcilable"
                    class="header-row"
                >
                    <SchemeReconciliationServiceField
                        :scheme-identifier="identifierValue"
                        :scheme-name="label?.value"
                    />
                </div>

                <div class="header-row">
                    <SchemeAttributionField
                        :resource-instance-id="props.resourceInstanceId"
                        :can-edit-resource-instances="canEditResourceInstances"
                        :scheme-attribution="schemeAttribution"
                        @update="onSchemeAttributionUpdate"
                    />
                </div>

                <div class="header-row">
                    <ConceptIdentifierCounterField
                        :resource-instance-id="props.resourceInstanceId"
                        :can-edit-resource-instances="canEditResourceInstances"
                        :concept-identifier-counter="conceptIdentifierCounter"
                        @update="onConceptIdentifierCounterUpdate"
                    />
                </div>

                <div class="header-row metadata-container">
                    <div class="language-chip-wrapper">
                        <div class="language-section-header">
                            <span class="header-item-label">{{
                                $gettext("Languages:")
                            }}</span>
                            <Button
                                v-if="hiddenLanguageCount > 0"
                                text
                                size="small"
                                class="language-expand-toggle"
                                :aria-expanded="showAllLanguages"
                                @click="showAllLanguages = !showAllLanguages"
                            >
                                <i
                                    :class="
                                        showAllLanguages
                                            ? 'pi pi-chevron-up'
                                            : 'pi pi-chevron-down'
                                    "
                                ></i>
                                <span>{{
                                    showAllLanguages
                                        ? $gettext("Show less")
                                        : showMoreLabel
                                }}</span>
                            </Button>
                        </div>
                        <div
                            class="language-chip-container"
                            :class="{
                                'language-chip-container--expanded':
                                    showAllLanguages,
                            }"
                        >
                            <Skeleton
                                v-if="labelCountsLoading"
                                width="12rem"
                                height="2rem"
                            />
                            <FetchErrorMessage
                                v-else-if="labelCountsFetchError"
                                :subject="$gettext('label languages')"
                                :error="labelCountsFetchError"
                                @retry="fetchLabelCounts"
                            />
                            <span
                                v-for="chip in visibleLabelChips"
                                v-else
                                :key="chip.key"
                                class="scheme-language"
                            >
                                {{ chip.label }}
                            </span>
                        </div>
                    </div>

                    <div class="lifecycle-container">
                        <div class="header-item">
                            <span class="header-item-label">
                                {{ $gettext("Life cycle state:") }}
                            </span>
                            <span class="header-item-value">
                                <LifecycleStateBadge
                                    :lifecycle-state-id="
                                        currentLifecycleState?.id
                                    "
                                    :lifecycle-state-name="
                                        currentLifecycleState?.name
                                    "
                                />
                                <FetchErrorMessage
                                    v-if="lifecycleStateFetchError"
                                    :subject="$gettext('lifecycle state')"
                                    :error="lifecycleStateFetchError"
                                    @retry="fetchLifecycleState"
                                />
                                <span v-else-if="!currentLifecycleState"
                                    >--</span
                                >
                            </span>
                        </div>
                        <div class="header-item">
                            <span class="header-item-label">
                                {{ $gettext("Owner:") }}
                            </span>
                            <span class="header-item-value">
                                {{
                                    data?.principalUser || $gettext("Anonymous")
                                }}
                            </span>
                        </div>
                    </div>
                </div>
            </div>
        </div>
    </div>
</template>

<style scoped>
.scheme-header {
    --scheme-header-row-gap: 0.2rem;
    --scheme-header-field-min-height: 2rem;

    background: var(--p-header-background);
    border-bottom: 0.0625rem solid var(--p-header-toolbar-border);
    box-sizing: border-box;
}

.loading-skeleton {
    width: 100%;
}

.scheme-header-panel {
    box-sizing: border-box;
}

.scheme-header-toolbar {
    min-height: 3rem;
    height: auto;
    background: var(--p-header-toolbar-background);
    border-bottom: 0.0625rem solid var(--p-header-toolbar-border);
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    row-gap: 0.5rem;
    padding-inline-start: 1rem;
    padding-inline-end: 0.5rem;
    padding-top: 0.375rem;
    padding-bottom: 0.375rem;
    box-sizing: border-box;
}

.scheme-title {
    min-width: 0;
}

.scheme-title-text {
    min-width: 0;
    white-space: normal;
    overflow: visible;
    text-overflow: clip;
    overflow-wrap: anywhere;
    word-break: break-word;
}

h1 {
    margin-top: 0;
    margin-bottom: 0;
    font-size: var(--p-lingo-font-size-large);
    font-weight: var(--p-lingo-font-weight-normal);
    min-width: 0;
}

h1 > span {
    min-width: 0;
}

.scheme-label-lang {
    font-size: var(--p-lingo-font-size-smallnormal);
    color: var(--p-text-muted-color);
    vertical-align: baseline;
}

.header-content {
    display: flex;
    flex-direction: column;
    box-sizing: border-box;
    padding: 0.5rem 1rem 1rem;
}

.header-buttons {
    display: flex;
    gap: 0.25rem;
    flex-wrap: wrap;
    justify-content: flex-end;
    min-width: 0;
}

.delete-button {
    font-size: var(--p-lingo-font-size-small);
}

.uri-display {
    display: inline-flex;
    align-items: center;
    min-width: 0;
}

.scheme-uri {
    min-width: 0;
    max-width: 100%;
    overflow: hidden;
    font-size: var(--p-lingo-font-size-small);
    font-weight: var(--p-lingo-font-weight-normal);
    color: var(--p-lingo-accent-color);
}

.uri-copy-button {
    flex-shrink: 0;
    font-size: var(--p-lingo-font-size-small);
    color: var(--p-lingo-accent-color);
}

:deep(.scheme-uri .p-button-label) {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}

.p-button-link {
    padding: 0;
    margin: 0;
}

.header-row {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    flex-wrap: wrap;
    column-gap: 1rem;
    row-gap: var(--scheme-header-row-gap);
    min-height: var(--scheme-header-field-min-height);
    min-width: 0;
}

.metadata-container {
    gap: var(--scheme-header-row-gap) 0.75rem;
    margin-top: 0;
    justify-content: space-between;
    align-items: flex-start;
    flex-wrap: nowrap;
}

.language-chip-container {
    display: flex;
    gap: 0.25rem;
    align-items: center;
    flex-wrap: wrap;
    min-width: 0;
}

.language-chip-wrapper {
    display: flex;
    flex-direction: column;
    gap: var(--scheme-header-row-gap);
    min-width: 0;
    flex: 1 1 0;
}

.language-section-header {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    min-height: var(--scheme-header-field-min-height);
}

.language-chip-container--expanded {
    align-items: flex-start;
    align-content: flex-start;
}

.language-expand-toggle {
    display: inline-flex;
    align-items: center;
    gap: 0.25rem;
    padding: 0.125rem 0.375rem;
    font-size: var(--p-lingo-font-size-smallnormal);
    color: var(--p-lingo-accent-color);
    background: none;
    border: 0;
    cursor: pointer;
    font-family: inherit;
    line-height: 1.4;
}

.language-expand-toggle:hover {
    color: var(--p-lingo-accent-strong-color);
    background: var(--p-lingo-accent-hover-background);
}

.language-expand-toggle .pi {
    font-size: 0.6rem;
}

.add-language:hover {
    cursor: pointer;
}

.lifecycle-container {
    display: flex;
    flex-direction: column;
    align-items: flex-end;
    flex-shrink: 0;
    gap: var(--scheme-header-row-gap);
}

.add-language {
    font-size: var(--p-lingo-font-size-smallnormal);
    color: var(--p-lingo-accent-color);
    text-decoration: underline;
    padding: 0 0.5rem;
}

.header-item,
:deep(.header-item) {
    display: inline-flex;
    align-items: center;
    min-height: var(--scheme-header-field-min-height);
    min-width: 0;
    max-width: 100%;
}

.header-item-label,
:deep(.header-item-label) {
    flex-shrink: 0;
    font-weight: var(--p-lingo-font-weight-normal);
    font-size: var(--p-lingo-font-size-smallnormal);
    color: var(--p-header-item-label);
    margin-inline-end: 0.25rem;
    white-space: nowrap;
}

.header-item-value,
:deep(.header-item-value) {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    font-size: var(--p-lingo-font-size-smallnormal);
    color: var(--p-lingo-accent-color);
    min-width: 0;
}

:deep(.identifier-item) {
    min-width: 0;
}

:deep(.identifier-value) {
    min-width: 0;
}

.scheme-language {
    padding: 0.5rem 1rem;
    background: var(--p-lingo-language-chip-background);
    border: 0.0625rem solid var(--p-lingo-language-chip-background);
    border-radius: 0.125rem;
    font-size: var(--p-lingo-font-size-smallnormal);
    color: var(--p-content-color);
}

.export-panel {
    padding: 1rem;
}

.exports-panel-container {
    font-family: var(--p-lingo-font-family);
    font-weight: 300;
    padding: 0 1rem;
}

.options-container {
    padding: 0 0 0.75rem 0;
}

.options-container h4 {
    margin: 0;
    padding-bottom: 0.4rem;
}

.formats-container {
    padding: 0 0 0.75rem 0;
}

.formats-container h4 {
    margin: 0;
}

.selection {
    display: flex;
    gap: 0.5rem;
    padding: 0.2rem;
    font-size: var(--p-lingo-font-size-smallnormal);
    align-items: center;
    color: var(--p-list-option-icon-color);
}

.export-footer {
    display: flex;
    flex-direction: row-reverse;
    gap: 0.25rem;
    border-top: 0.0625rem solid var(--p-header-toolbar-border);
    padding: 0.5rem 0 0 0;
}

.container-title {
    font-size: var(--p-lingo-font-size-normal);
    border-bottom: 0.0625rem solid var(--p-header-toolbar-border);
    margin-bottom: 0.5rem;
}

.container-title h3 {
    padding-top: 0.5rem;
    margin: 0rem 0rem 0.25rem 0rem;
    font-weight: var(--p-lingo-font-weight-normal);
}

.concept-label-lang {
    font-size: var(--p-lingo-font-size-smallnormal);
    color: var(--p-text-muted-color);
}
</style>

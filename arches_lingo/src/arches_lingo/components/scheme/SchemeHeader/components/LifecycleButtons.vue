<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import { useGettext } from "vue3-gettext";
import { useToast } from "openvue/usetoast";

import Button from "openvue/button";
import Skeleton from "openvue/skeleton";

import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";

import {
    fetchResourceInstanceLifecycleState,
    updateResourceInstanceLifecycleState,
} from "@/arches_lingo/api.ts";

import {
    DANGER,
    DEFAULT_ERROR_TOAST_LIFE,
    EDITING_LIFECYCLE_STATE_ID,
    ERROR,
    LOCKED_LIFECYCLE_STATE_ID,
    RETIRED_LIFECYCLE_STATE_ID,
} from "@/arches_lingo/constants.ts";
import { useFetchState } from "@/arches_lingo/composables/useFetchState.ts";

type ResourceInstanceLifecycleState = {
    id: string;
    name: string;
    action_label: string;
    next_resource_instance_lifecycle_states?: ResourceInstanceLifecycleState[];
};

const props = defineProps<{
    resourceInstanceId: string | undefined;
    buttonClass?: string;
    retireReinstateOnly?: boolean;
}>();

const emit = defineEmits<{
    (
        eventName: "change",
        currentResourceInstanceLifecycleState: ResourceInstanceLifecycleState,
    ): void;
    (eventName: "retire-requested", nextStateId: string): void;
    (eventName: "reinstate-requested", nextStateId: string): void;
}>();

defineExpose({ transitionLifecycleState, refreshLifecycleState });

const toast = useToast();
const { $gettext } = useGettext();

const lifecycleButtonsContainerRef = ref<HTMLElement | null>(null);
const { isLoading, fetchError, trackFetch } = useFetchState();
const activeRequestStateId = ref<string | undefined>();
const currentResourceInstanceLifecycleState = ref<
    ResourceInstanceLifecycleState | undefined
>();

const isCurrentlyRetired = computed(() => {
    return (
        currentResourceInstanceLifecycleState.value?.id ===
        RETIRED_LIFECYCLE_STATE_ID
    );
});

const nextResourceInstanceLifecycleStates = computed(() => {
    const states = (
        currentResourceInstanceLifecycleState.value
            ?.next_resource_instance_lifecycle_states || []
    ).filter((state) => state.id !== LOCKED_LIFECYCLE_STATE_ID);

    if (!props.retireReinstateOnly) return states;
    if (isCurrentlyRetired.value) return states;
    if (
        currentResourceInstanceLifecycleState.value?.id ===
        EDITING_LIFECYCLE_STATE_ID
    ) {
        return states.filter(
            (state) => state.id === RETIRED_LIFECYCLE_STATE_ID,
        );
    }
    return [];
});

async function keepFocusOnLifecycleButtons(update: () => Promise<void>) {
    const hadFocus = Boolean(
        lifecycleButtonsContainerRef.value?.contains(document.activeElement),
    );
    await update();
    if (!hadFocus) {
        return;
    }
    await nextTick();
    if (document.activeElement && document.activeElement !== document.body) {
        return;
    }
    lifecycleButtonsContainerRef.value
        ?.querySelector<HTMLElement>("button")
        ?.focus();
}

function refreshLifecycleState() {
    return keepFocusOnLifecycleButtons(loadLifecycleState);
}

async function loadLifecycleState() {
    const resourceInstanceId = props.resourceInstanceId;
    if (!resourceInstanceId) {
        currentResourceInstanceLifecycleState.value = undefined;
        return;
    }

    await trackFetch(async () => {
        const fetchedState =
            await fetchResourceInstanceLifecycleState(resourceInstanceId);
        currentResourceInstanceLifecycleState.value = fetchedState;
    });
}

function transitionLifecycleState(nextStateId: string) {
    return keepFocusOnLifecycleButtons(() =>
        requestLifecycleStateTransition(nextStateId),
    );
}

async function requestLifecycleStateTransition(nextStateId: string) {
    if (!props.resourceInstanceId) {
        return;
    }

    activeRequestStateId.value = nextStateId;
    try {
        const transitionResult = await updateResourceInstanceLifecycleState(
            props.resourceInstanceId,
            nextStateId,
        );

        const updatedState =
            transitionResult.current_resource_instance_lifecycle_state as ResourceInstanceLifecycleState;

        currentResourceInstanceLifecycleState.value = updatedState;
        emit("change", updatedState);
    } catch (error) {
        toast.add({
            severity: ERROR,
            life: DEFAULT_ERROR_TOAST_LIFE,
            summary: $gettext("Unable to change lifecycle state"),
            detail: error instanceof Error ? error.message : undefined,
        });
    } finally {
        activeRequestStateId.value = undefined;
    }
}

function handleButtonClick(nextState: ResourceInstanceLifecycleState) {
    if (nextState.id === RETIRED_LIFECYCLE_STATE_ID) {
        emit("retire-requested", nextState.id);
        return;
    }

    if (isCurrentlyRetired.value) {
        emit("reinstate-requested", nextState.id);
        return;
    }

    transitionLifecycleState(nextState.id);
}

function buttonSeverity(nextStateId: string): string | undefined {
    if (nextStateId === RETIRED_LIFECYCLE_STATE_ID) {
        return DANGER;
    }
    return undefined;
}

function buttonIcon(nextStateId: string): string {
    if (nextStateId === RETIRED_LIFECYCLE_STATE_ID) {
        return "pi pi-ban";
    }
    if (
        isCurrentlyRetired.value &&
        nextStateId === EDITING_LIFECYCLE_STATE_ID
    ) {
        return "pi pi-refresh";
    }
    return "pi pi-book";
}

onMounted(async () => {
    await refreshLifecycleState();
});

watch(
    () => props.resourceInstanceId,
    async () => {
        await refreshLifecycleState();
    },
);
</script>

<template>
    <div
        v-if="resourceInstanceId"
        ref="lifecycleButtonsContainerRef"
        class="lifecycle-buttons"
    >
        <Skeleton
            v-if="isLoading"
            style="width: 10rem; height: 2.25rem"
        />
        <FetchErrorMessage
            v-else-if="fetchError"
            :summary="$gettext('Unable to fetch lifecycle state')"
            :error="fetchError"
            @retry="refreshLifecycleState"
        />

        <template v-else>
            <Button
                v-for="nextState in nextResourceInstanceLifecycleStates"
                :key="nextState.id"
                :label="nextState.action_label"
                :aria-label="nextState.action_label"
                :class="buttonClass"
                :severity="buttonSeverity(nextState.id)"
                :loading="activeRequestStateId === nextState.id"
                :disabled="activeRequestStateId !== undefined"
                :icon="buttonIcon(nextState.id)"
                @click="handleButtonClick(nextState)"
            />
        </template>
    </div>
</template>

<style scoped>
.lifecycle-buttons {
    display: inline-flex;
    gap: 0.25rem;
    flex-wrap: wrap;
    justify-content: flex-end;
    min-width: 0;
}
</style>

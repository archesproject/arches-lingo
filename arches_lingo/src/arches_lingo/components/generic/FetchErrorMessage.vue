<script setup lang="ts">
import { computed, inject } from "vue";
import { useGettext } from "vue3-gettext";

import Button from "openvue/button";
import Message from "openvue/message";

import { RESOURCE_STORE_KEY } from "@/arches_lingo/composables/useResourceStore.ts";

const {
    error = undefined,
    subject = undefined,
    isPageLevel = false,
} = defineProps<{
    error?: unknown;
    subject?: string;
    isPageLevel?: boolean;
}>();

const emit = defineEmits<{
    (event: "retry"): void;
}>();

const { $gettext, interpolate } = useGettext();
const resourceStore = inject(RESOURCE_STORE_KEY, undefined);

// While the shared resource has failed or reloads, the page shows one message
// for it, so each section's own is hidden.
const isCoveredByPageError = computed(
    () =>
        !isPageLevel &&
        Boolean(resourceStore?.error.value || resourceStore?.isLoading.value),
);

const summary = computed(() => {
    if (!subject) {
        return $gettext("This could not be fetched.");
    }
    return interpolate(
        $gettext("Unable to fetch %{subject}."),
        { subject },
        true,
    );
});

const detail = computed(() =>
    error instanceof Error && error.message ? error.message : undefined,
);
</script>

<template>
    <Message
        v-if="!isCoveredByPageError"
        severity="error"
        size="small"
        class="fetch-error-message"
    >
        <div class="fetch-error-content">
            <span>
                {{ summary }}
                <template v-if="detail">({{ detail }})</template>
            </span>
            <Button
                :label="$gettext('Retry')"
                icon="pi pi-refresh"
                size="small"
                severity="secondary"
                outlined
                @click="emit('retry')"
            />
        </div>
    </Message>
</template>

<style scoped>
.fetch-error-content {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.5rem;
}
</style>

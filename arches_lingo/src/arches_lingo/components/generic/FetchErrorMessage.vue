<script setup lang="ts">
import { computed } from "vue";
import { useGettext } from "vue3-gettext";

import Button from "openvue/button";
import Message from "openvue/message";

const { error = undefined, summary = undefined } = defineProps<{
    error?: unknown;
    summary?: string;
}>();

const emit = defineEmits<{
    (event: "retry"): void;
}>();

const { $gettext } = useGettext();

const detail = computed(() =>
    error instanceof Error && error.message ? error.message : undefined,
);
</script>

<template>
    <Message
        severity="error"
        size="small"
        class="fetch-error-message"
    >
        <div class="fetch-error-content">
            <span>
                {{ summary ?? $gettext("This could not be fetched.") }}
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

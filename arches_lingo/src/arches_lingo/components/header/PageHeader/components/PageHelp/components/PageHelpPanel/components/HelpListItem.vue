<script setup lang="ts">
const { icon, term = "" } = defineProps<{
    icon: string;
    term?: string;
}>();
</script>

<template>
    <li class="help-list-item">
        <i
            class="pi icon"
            :class="icon"
            aria-hidden="true"
        />
        <div class="content">
            <span
                v-if="term"
                class="term"
                >{{ term }}</span
            >
            <span class="description">
                <slot />
            </span>
        </div>
    </li>
</template>

<style scoped>
.help-list-item {
    display: flex;
    align-items: flex-start;
    gap: 0.5rem;
    font-size: var(--p-lingo-font-size-small);
    line-height: 1.5;
    color: var(--p-text-color);
}

.help-list-item .icon {
    min-width: 0.75rem;
    margin-block-start: 0.25rem;
    font-size: 0.75rem;
    color: var(--p-lingo-accent-soft-color);
}

.help-list-item .content {
    display: flex;
    flex-direction: column;
}

.help-list-item .content .term {
    font-weight: var(--p-lingo-font-weight-normal);
    color: var(--p-text-color);
}
</style>

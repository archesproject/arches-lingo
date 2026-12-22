<script setup lang="ts">
const { title, icon } = defineProps<{
    title: string;
    icon: string;
}>();
</script>

<template>
    <section class="help-section">
        <h3 class="title">
            <i
                class="pi"
                :class="icon"
                aria-hidden="true"
            />
            <span>{{ title }}</span>
        </h3>
        <p
            v-if="$slots.summary"
            class="summary"
        >
            <slot name="summary" />
        </p>
        <slot />
    </section>
</template>

<style scoped>
.help-section {
    display: flex;
    flex-direction: column;
    gap: 0.75rem;
    padding-block-end: 1rem;
    border-block-end: 0.0625rem solid var(--p-header-toolbar-border);
}

.help-section:last-child {
    border-block-end: none;
}

.help-section .title {
    display: flex;
    align-items: center;
    gap: 0.5rem;
    margin: 0;
    padding: 1rem;
    font-size: var(--p-lingo-font-size-xsmall);
    font-weight: var(--p-lingo-font-weight-normal);
    color: var(--p-help-panel-section-title-color);
    text-transform: uppercase;
    letter-spacing: 0.06em;
    background: var(--p-highlight-background);
}

.help-section .title .pi {
    font-size: 0.8125rem;
    color: var(--p-lingo-accent-color);
}

.help-section .summary {
    margin: 0;
    padding: 0 1rem;
    font-size: var(--p-lingo-font-size-small);
    color: var(--p-lingo-muted-strong-color);
    line-height: 1.5;
}
</style>

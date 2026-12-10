<template>
    <li class="help-badge-row">
        <span class="badge">
            <slot name="badge" />
        </span>
        <span class="description">
            <slot />
        </span>
    </li>
</template>

<style scoped>
.help-badge-row {
    display: flex;
    align-items: flex-start;
    gap: 0.75rem;
}

.help-badge-row .badge {
    display: flex;
    flex-shrink: 0;
    min-width: 7.5rem;
}

.help-badge-row .description {
    font-size: var(--p-lingo-font-size-small);
    line-height: 1.5;
    color: var(--p-lingo-muted-strong-color);
}
</style>

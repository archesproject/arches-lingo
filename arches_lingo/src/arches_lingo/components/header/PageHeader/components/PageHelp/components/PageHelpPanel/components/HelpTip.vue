<template>
    <div class="help-tip">
        <i
            class="pi pi-info-circle icon"
            aria-hidden="true"
        />
        <span>
            <slot />
        </span>
    </div>
</template>

<style scoped>
.help-tip {
    display: flex;
    align-items: flex-start;
    gap: 0.5rem;
    margin: 0 0.875rem;
    padding: 0.625rem 0.75rem;
    font-size: var(--p-lingo-font-size-small);
    line-height: 1.5;
    color: var(--p-lingo-muted-stronger-color);
    background: var(--p-highlight-background);
    border-inline-start: 0.1875rem solid var(--p-lingo-accent-soft-color);
    border-start-end-radius: 0.125rem;
    border-end-end-radius: 0.125rem;
}

.help-tip .icon {
    min-width: 0.75rem;
    margin-block-start: 0.2rem;
    font-size: 0.75rem;
    color: var(--p-lingo-accent-color);
}
</style>

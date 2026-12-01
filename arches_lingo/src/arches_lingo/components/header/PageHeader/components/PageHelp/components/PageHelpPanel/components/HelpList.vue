<template>
    <ul class="help-list">
        <slot />
    </ul>
</template>

<style scoped>
.help-list {
    display: flex;
    flex-direction: column;
    gap: 0.625rem;
    margin: 0;
    padding: 0 1rem;
    list-style: none;
}
</style>

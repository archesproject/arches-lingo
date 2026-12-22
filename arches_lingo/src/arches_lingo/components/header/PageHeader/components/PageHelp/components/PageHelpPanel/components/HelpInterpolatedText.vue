<script setup lang="ts">
import { computed } from "vue";

const PLACEHOLDER_PATTERN = /%\{\s*(\w+)\s*\}/g;

type TextSegment =
    | { kind: "text"; text: string }
    | { kind: "placeholder"; placeholderName: string };

const { message, codeValues = {} } = defineProps<{
    message: string;
    codeValues?: Record<string, string>;
}>();

const segments = computed<TextSegment[]>(() => {
    const parsedSegments: TextSegment[] = [];
    let previousMatchEnd = 0;

    for (const match of message.matchAll(PLACEHOLDER_PATTERN)) {
        if (match.index > previousMatchEnd) {
            parsedSegments.push({
                kind: "text",
                text: message.slice(previousMatchEnd, match.index),
            });
        }
        parsedSegments.push({
            kind: "placeholder",
            placeholderName: match[1],
        });
        previousMatchEnd = match.index + match[0].length;
    }

    if (previousMatchEnd < message.length) {
        parsedSegments.push({
            kind: "text",
            text: message.slice(previousMatchEnd),
        });
    }

    return parsedSegments;
});
</script>

<template>
    <span class="help-interpolated-text">
        <template
            v-for="(segment, segmentIndex) in segments"
            :key="segmentIndex"
        >
            <span v-if="segment.kind === 'text'">{{ segment.text }}</span>
            <slot
                v-else
                :name="segment.placeholderName"
            >
                <code class="code">{{
                    codeValues[segment.placeholderName]
                }}</code>
            </slot>
        </template>
    </span>
</template>

<style scoped>
.help-interpolated-text .code {
    padding: 0 0.25rem;
    font-family: monospace;
    font-size: var(--p-lingo-font-size-xsmall);
    color: var(--p-text-color);
    background: var(--p-highlight-background);
    border: 0.0625rem solid var(--p-header-toolbar-border);
    border-radius: 0.125rem;
}
</style>

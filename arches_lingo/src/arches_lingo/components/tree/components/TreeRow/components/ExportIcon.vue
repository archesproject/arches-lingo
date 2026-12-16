<script setup lang="ts">
import { computed, ref } from "vue";

import Button from "openvue/button";

import ExportThesauri from "@/arches_lingo/components/scheme/SchemeHeader/components/ExportThesauri.vue";
import { NEW } from "@/arches_lingo/constants.ts";

import type { TreeNode } from "openvue/treenode";
import type { ThesaurusExportScope } from "@/arches_lingo/types.ts";

const { node, exportLabel } = defineProps<{
    node: TreeNode;
    exportLabel: string;
    actionTabIndex: number;
}>();

const exportScope = computed<ThesaurusExportScope>(() =>
    "top_concepts" in node.data
        ? { scheme_id: node.data.id }
        : { concept_id: node.data.id },
);

const showExportDialog = ref(false);
const exportDialogKey = ref(0);

function openExportDialog() {
    exportDialogKey.value++;
    showExportDialog.value = true;
}
</script>

<template>
    <Button
        v-tooltip="{
            value: exportLabel,
            pt: {
                text: {
                    style: {
                        style: { fontFamily: 'sans-serif' },
                        fontSize: '0.875rem',
                        paddingBottom: '0.75rem',
                        marginLeft: '0.5rem',
                        paddingInlineStart: '0.65rem',
                    },
                },
            },
        }"
        :disabled="node.data.id === NEW"
        icon="pi pi-download"
        size="small"
        style="
            color: var(--p-tree-node-selected-color);
            width: 1rem;
            height: 1rem;
        "
        :tabindex="actionTabIndex"
        variant="text"
        :aria-label="exportLabel"
        :rounded="true"
        @click.stop="openExportDialog"
        @keydown.enter.stop
        @keydown.space.stop
    />
    <ExportThesauri
        v-if="showExportDialog"
        :key="exportDialogKey"
        :scope="exportScope"
    />
</template>

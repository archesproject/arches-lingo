<script setup lang="ts">
import { ref } from "vue";
import { useGettext } from "vue3-gettext";

import Button from "openvue/button";

import ExportThesauri from "@/arches_lingo/components/scheme/SchemeHeader/components/ExportThesauri.vue";

import type { ThesaurusExportScope } from "@/arches_lingo/types.ts";

const { scope } = defineProps<{
    scope: ThesaurusExportScope;
}>();

const { $gettext } = useGettext();

const showExportDialog = ref(false);
// The dialog keeps its choices while mounted, so each opening remounts it.
const exportDialogKey = ref(0);

function openExportDialog() {
    exportDialogKey.value++;
    showExportDialog.value = true;
}
</script>

<template>
    <Button
        icon="pi pi-file-export"
        size="small"
        text
        :label="$gettext('Export')"
        @click="openExportDialog"
    />
    <ExportThesauri
        v-if="showExportDialog"
        :key="exportDialogKey"
        :scope="scope"
    />
</template>

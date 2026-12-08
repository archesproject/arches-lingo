<script setup lang="ts">
import { useGettext } from "vue3-gettext";
import { useToast } from "openvue/usetoast";
import Button from "openvue/button";
import { getSearchExportFile } from "@/arches_lingo/api.ts";
import { DEFAULT_ERROR_TOAST_LIFE, ERROR } from "@/arches_lingo/constants.ts";

const toast = useToast();
const { $gettext } = useGettext();

const { link } = defineProps<{
    link: string; // pk for a SearchExportHistory instance
}>();

async function downloadZipFile(exportId: string) {
    // Opened before the request: popup blockers allow a window only while
    // the click is still being handled.
    const downloadWindow = window.open("", "_blank");

    const exportFile = await getSearchExportFile(exportId).catch(() => ({}));
    if (!exportFile.url) {
        downloadWindow?.close();
        toast.add({
            severity: ERROR,
            life: DEFAULT_ERROR_TOAST_LIFE,
            summary: $gettext("Download Failed"),
            detail:
                exportFile.message ||
                $gettext("The requested file could not be downloaded."),
        });
        return;
    }

    if (downloadWindow) {
        downloadWindow.location.href = exportFile.url;
    } else {
        window.location.assign(exportFile.url);
    }
}
</script>

<template>
    <Button
        icon="pi pi-download"
        :label="$gettext('Download Zip File')"
        size="small"
        @click="downloadZipFile(link)"
    />
</template>

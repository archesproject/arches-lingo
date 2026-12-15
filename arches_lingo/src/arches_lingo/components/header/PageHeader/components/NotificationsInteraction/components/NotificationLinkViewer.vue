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
    const exportFile = await getSearchExportFile(exportId).catch(() => ({}));
    if (!exportFile.url) {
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

    // Following the link downloads the file without leaving the page.
    const downloadLink = document.createElement("a");
    downloadLink.href = exportFile.url;
    downloadLink.download = "";
    document.body.appendChild(downloadLink);
    downloadLink.click();
    downloadLink.remove();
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

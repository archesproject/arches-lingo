<script setup lang="ts">
import { inject, reactive, ref, useTemplateRef, watch, watchEffect } from "vue";

import Skeleton from "openvue/skeleton";

import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";
import GenericCardEditor from "@/arches_vue_components/generics/GenericCard/components/GenericCardEditor.vue";
import { fetchTileData } from "@/arches_vue_components/generics/GenericCard/api.ts";
import { useNodegroupWidgetConfigStore } from "@/arches_vue_components/stores/useNodegroupWidgetConfigStore.ts";

import { EDIT } from "@/arches_vue_components/widgets/constants.ts";
import { focusFirstFocusableElement } from "@/arches_lingo/utils.ts";
import { useFetchState } from "@/arches_lingo/composables/useFetchState.ts";

import type { Ref } from "vue";
import type {
    AliasedTileData,
    CardXNodeXWidgetData,
} from "@/arches_vue_components/types.ts";

const { graphSlug, nodegroupAlias, resourceInstanceId, tileId } = defineProps<{
    graphSlug: string;
    nodegroupAlias: string;
    resourceInstanceId?: string | null;
    tileId?: string | null;
}>();

const emit = defineEmits(["save"]);

const componentEditorFormRef = inject<Ref<unknown>>("componentEditorFormRef");

const {
    isLoading,
    fetchError: configurationError,
    trackFetch,
} = useFetchState({ initiallyLoading: true });
const cardXNodeXWidgetData = ref<CardXNodeXWidgetData[]>([]);
const aliasedTileData = ref<AliasedTileData>();
const widgetDirtyStates = ref<Record<string, boolean>>({});

const cardEditorRef = useTemplateRef("cardEditorRef");

const formFacade = reactive({
    states: {} as Record<string, { dirty: boolean }>,
    submit() {
        return cardEditorRef.value?.save();
    },
    focusFirstField() {
        const cardEditorElement = cardEditorRef.value?.$el;
        if (!(cardEditorElement instanceof HTMLElement)) {
            return false;
        }
        focusFirstFocusableElement(cardEditorElement);
        return cardEditorElement.contains(document.activeElement);
    },
});

watch(
    widgetDirtyStates,
    (newStates) => {
        formFacade.states = Object.fromEntries(
            Object.entries(newStates).map(([key, dirty]) => [key, { dirty }]),
        );
    },
    { deep: true },
);

watch(
    () => isLoading.value,
    (loading) => {
        if (!loading && componentEditorFormRef) {
            componentEditorFormRef.value = formFacade;
        }
    },
);

async function fetchNameTileData() {
    await trackFetch(async () => {
        const cardXNodeXWidgetDataPromise =
            useNodegroupWidgetConfigStore().fetchNodegroupWidgetConfigs(
                graphSlug,
                nodegroupAlias,
            );

        aliasedTileData.value = await fetchTileData(
            graphSlug,
            nodegroupAlias,
            tileId,
        );
        if (!tileId && resourceInstanceId) {
            aliasedTileData.value.resourceinstance = resourceInstanceId;
        }

        cardXNodeXWidgetData.value = await cardXNodeXWidgetDataPromise;
    });
}

watchEffect(fetchNameTileData);

defineExpose({
    save() {
        cardEditorRef.value?.save();
    },
});
</script>

<template>
    <Skeleton
        v-if="isLoading"
        style="height: 10rem"
    />
    <FetchErrorMessage
        v-else-if="configurationError"
        :error="configurationError"
        @retry="fetchNameTileData"
    />
    <GenericCardEditor
        v-else
        ref="cardEditorRef"
        v-model:tile-data="aliasedTileData"
        :card-x-node-x-widget-data="cardXNodeXWidgetData"
        :graph-slug="graphSlug"
        :mode="EDIT"
        :nodegroup-alias="nodegroupAlias"
        :resource-instance-id="resourceInstanceId"
        :should-show-form-buttons="false"
        @save="emit('save', $event)"
        @update:widget-dirty-states="widgetDirtyStates = $event"
    />
</template>

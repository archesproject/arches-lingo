<script setup lang="ts">
import { ref } from "vue";

import Skeleton from "openvue/skeleton";

import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";

import GenericWidgetLabel from "@/arches_vue_components/generics/GenericWidget/components/GenericWidgetLabel.vue";
import GenericFormField from "@/arches_vue_components/generics/GenericWidget/components/GenericFormField.vue";
import ConceptResourceSelectWidgetEditor from "@/arches_lingo/components/widgets/ConceptResourceSelectWidget/components/ConceptResourceSelectWidgetEditor.vue";
import ConceptResourceSelectWidgetViewer from "@/arches_lingo/components/widgets/ConceptResourceSelectWidget/components/ConceptResourceSelectWidgetViewer.vue";

import { useWidgetConfigStore } from "@/arches_vue_components/stores/useWidgetConfigStore.ts";
import { fetchConceptResources } from "@/arches_lingo/api.ts";
import { useWidgetReadyTracker } from "@/arches_lingo/composables/useWidgetReadyTracker.ts";
import { EDIT, VIEW } from "@/arches_vue_components/widgets/constants.ts";

import type { CardXNodeXWidgetData } from "@/arches_vue_components/types.ts";
import type { WidgetMode } from "@/arches_vue_components/widgets/types.ts";
import type { ResourceInstanceListAliasedNodeData } from "@/arches_vue_components/datatypes/resource-instance-list/types.ts";

const {
    graphSlug,
    mode,
    nodeAlias,
    resourceInstanceId,
    aliasedNodeData,
    shouldShowLabel = true,
    isDirty = false,
    scheme = "",
    schemeSelectable = false,
} = defineProps<{
    graphSlug: string;
    isDirty?: boolean;
    mode: WidgetMode;
    nodeAlias: string;
    resourceInstanceId?: string;
    aliasedNodeData?: ResourceInstanceListAliasedNodeData | null;
    shouldShowLabel?: boolean;
    scheme?: string;
    schemeSelectable?: boolean | false;
}>();

const emit = defineEmits([
    "update:isDirty",
    "update:isFocused",
    "update:value",
    "update:isLoading",
]);

const isLoading = ref(true);
const cardXNodeXWidgetData = ref<CardXNodeXWidgetData>();
const configurationError = ref();

const widgetReadyTracker = useWidgetReadyTracker();
if (widgetReadyTracker) {
    widgetReadyTracker.register();
}

const conceptIds = aliasedNodeData?.details.map((detail) => detail.resource_id);
const searchResult = ref();
const isWidgetInitialized = ref(false);
const resolvedInitialValue = ref<ResourceInstanceListAliasedNodeData | null>(
    null,
);

async function fetchWidgetConfiguration() {
    if (cardXNodeXWidgetData.value) {
        return;
    }

    isLoading.value = true;
    configurationError.value = undefined;
    try {
        if (conceptIds) {
            searchResult.value = await getConceptHierarchy(conceptIds);
        }
        cardXNodeXWidgetData.value =
            await useWidgetConfigStore().fetchWidgetConfig(
                graphSlug,
                nodeAlias,
            );
    } catch (error) {
        configurationError.value = error;
    } finally {
        isLoading.value = false;
        widgetReadyTracker?.reportReady();
    }
}

fetchWidgetConfiguration();

async function getConceptHierarchy(conceptIds: string[]) {
    if (conceptIds.length === 0) {
        return;
    }
    const parsedResponse = await fetchConceptResources(
        "",
        conceptIds.length,
        1,
        undefined,
        undefined,
        conceptIds,
    );
    return parsedResponse.data;
}

function onWidgetInitialized(
    aliasedNodeData: ResourceInstanceListAliasedNodeData,
) {
    isWidgetInitialized.value = true;
    resolvedInitialValue.value = aliasedNodeData;
}
</script>

<template>
    <Skeleton
        v-if="isLoading"
        style="height: 2rem"
    />
    <FetchErrorMessage
        v-else-if="configurationError"
        :error="configurationError"
        @retry="fetchWidgetConfiguration"
    />
    <template v-else-if="cardXNodeXWidgetData">
        <GenericWidgetLabel
            v-if="shouldShowLabel"
            :mode="mode"
            :card-x-node-x-widget-data="cardXNodeXWidgetData"
        />
        <GenericFormField
            v-if="mode === EDIT"
            v-slot="{ onUpdateAliasedNodeData }"
            :is-dirty="isDirty"
            :initial-value="resolvedInitialValue"
            :node-alias="nodeAlias"
            @update:is-dirty="emit('update:isDirty', $event)"
            @update:aliased-node-data="emit('update:value', $event)"
        >
            <div
                v-show="isWidgetInitialized"
                style="display: contents"
            >
                <ConceptResourceSelectWidgetEditor
                    :value="searchResult"
                    :node-alias="nodeAlias"
                    :resource-instance-id="resourceInstanceId"
                    :graph-slug="graphSlug"
                    :scheme="scheme"
                    :scheme-selectable="schemeSelectable"
                    @initialized="
                        onWidgetInitialized(
                            aliasedNodeData ?? {
                                node_value: null,
                                display_value: '',
                                details: [],
                            },
                        )
                    "
                    @update:value="
                        onUpdateAliasedNodeData({
                            node_value: $event,
                            display_value: '',
                            details: [],
                        })
                    "
                />
            </div>
        </GenericFormField>
        <ConceptResourceSelectWidgetViewer
            v-else-if="mode === VIEW"
            :value="searchResult"
        />
    </template>
</template>

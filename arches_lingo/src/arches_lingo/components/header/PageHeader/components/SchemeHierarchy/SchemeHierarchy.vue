<script setup lang="ts">
import { onMounted, provide, ref } from "vue";
import { storeToRefs } from "pinia";

import { useGettext } from "vue3-gettext";

import Button from "openvue/button";
import Tab from "openvue/tab";
import TabList from "openvue/tablist";
import Tabs from "openvue/tabs";

import ConceptTree from "@/arches_lingo/components/tree/ConceptTree.vue";
import ConceptSetBrowser from "@/arches_lingo/components/concept-set-browser/ConceptSetBrowser.vue";
import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";

import { fetchResourceInstanceLifecycleStates } from "@/arches_lingo/api.ts";

import { useUserStore } from "@/arches_lingo/stores/useUserStore.ts";
import { useFetchState } from "@/arches_lingo/composables/useFetchState.ts";

const props = withDefaults(
    defineProps<{
        isOpen?: boolean;
    }>(),
    {
        isOpen: true,
    },
);

const { $gettext } = useGettext();

const { isAnonymous } = storeToRefs(useUserStore());

const conceptTreeKey = ref(0);
const resourceInstanceLifecycleStates = ref();
const {
    fetchError: lifecycleStatesFetchError,
    trackFetch: trackLifecycleStatesFetch,
} = useFetchState();

const HIERARCHIES_TAB = "hierarchies";
const SETS_TAB = "sets";

const activeTabValue = ref(HIERARCHIES_TAB);

const emit = defineEmits<{
    (e: "shouldShowHierarchy", value: boolean): void;
}>();

provide("resourceInstanceLifecycleStates", resourceInstanceLifecycleStates);

async function fetchMenuLifecycleStates() {
    await trackLifecycleStatesFetch(async () => {
        resourceInstanceLifecycleStates.value =
            await fetchResourceInstanceLifecycleStates();
    });
}

onMounted(fetchMenuLifecycleStates);
</script>

<template>
    <div class="scheme-hierarchy">
        <div class="hierarchy-header-container">
            <Tabs
                v-model:value="activeTabValue"
                class="hierarchy-tabs"
            >
                <TabList>
                    <Tab :value="HIERARCHIES_TAB">
                        {{ $gettext("Explore Hierarchies") }}
                    </Tab>
                    <Tab
                        v-if="!isAnonymous"
                        :value="SETS_TAB"
                    >
                        {{ $gettext("Concept Sets") }}
                    </Tab>
                </TabList>
            </Tabs>
            <Button
                icon="pi pi-times"
                rounded
                text
                severity="contrast"
                :aria-label="$gettext('Close')"
                @click="emit('shouldShowHierarchy', false)"
            />
        </div>
        <div class="hierarchy-content">
            <FetchErrorMessage
                v-if="lifecycleStatesFetchError"
                v-show="activeTabValue === HIERARCHIES_TAB"
                class="lifecycle-states-fetch-error"
                :summary="
                    $gettext(
                        'Unable to fetch lifecycle states for tree actions',
                    )
                "
                :error="lifecycleStatesFetchError"
                @retry="fetchMenuLifecycleStates"
            />
            <ConceptTree
                v-show="activeTabValue === HIERARCHIES_TAB"
                :key="conceptTreeKey"
                :is-open="props.isOpen"
            />
            <ConceptSetBrowser
                v-if="!isAnonymous"
                v-show="activeTabValue === SETS_TAB"
            />
        </div>
    </div>
</template>

<style scoped>
.scheme-hierarchy {
    height: 100%;
    display: flex;
    flex-direction: column;
}

.hierarchy-header-container {
    display: flex;
    align-items: stretch;
    background: var(--p-header-toolbar-background);
    flex-shrink: 0;
}

.hierarchy-header-container :deep(.hierarchy-tabs) {
    flex: 1;
    min-width: 0;
}

.hierarchy-header-container :deep(.p-tablist) {
    background: var(--p-header-toolbar-background);
}

.hierarchy-header-container :deep(.p-tablist-tab-list) {
    border-color: var(--p-header-toolbar-border);
}

.hierarchy-header-container :deep(.p-tab) {
    color: var(--p-header-item-label);
}

.hierarchy-header-container :deep(.p-tab-active) {
    color: var(--p-primary-color);
}

.hierarchy-header-container
    :deep(.p-tab:not(.p-tab-active):not(.p-disabled):hover) {
    color: var(--p-text-color);
}

.lifecycle-states-fetch-error {
    margin: 0.5rem 1rem 0;
    flex-shrink: 0;
}

.hierarchy-content {
    flex: 1 1 auto;
    min-height: 0;
    overflow: hidden;
    display: flex;
    flex-direction: column;
}
</style>

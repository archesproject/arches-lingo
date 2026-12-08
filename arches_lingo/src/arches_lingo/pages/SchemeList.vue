<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useGettext } from "vue3-gettext";
import { storeToRefs } from "pinia";

import Skeleton from "openvue/skeleton";

import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";
import SchemeCard from "@/arches_lingo/components/scheme/SchemeCard.vue";
import { fetchLingoResources } from "@/arches_lingo/api.ts";
import { NEW } from "@/arches_lingo/constants.ts";
import { sortItemsByLabel } from "@/arches_lingo/utils.ts";
import { useConceptStore } from "@/arches_lingo/stores/useConceptStore.ts";
import { useLanguageStore } from "@/arches_lingo/stores/useLanguageStore.ts";
import { useUserStore } from "@/arches_lingo/stores/useUserStore.ts";
import { useFetchState } from "@/arches_lingo/composables/useFetchState.ts";

import type { Scheme, SchemeStatement } from "@/arches_lingo/types";

const { $gettext } = useGettext();
const { isEditor } = storeToRefs(useUserStore());
const { selectedLanguage, systemLanguage } = storeToRefs(useLanguageStore());
const conceptStore = useConceptStore();

const { isLoading, fetchError, trackFetch } = useFetchState({
    initiallyLoading: true,
});
const { fetchError: statementsFetchError, trackFetch: trackStatementsFetch } =
    useFetchState();
const schemes = ref<Scheme[]>([]);
const statementsMap = ref<Map<string, SchemeStatement[]>>(new Map());

onMounted(() => fetchSchemeEntries(() => conceptStore.initialize()));

const schemeEntries = computed(() =>
    sortItemsByLabel(
        schemes.value,
        selectedLanguage.value.code,
        systemLanguage.value.code,
        true,
        NEW,
    ).map((scheme) => ({
        scheme,
        statements: statementsMap.value.get(scheme.id),
    })),
);

function buildSchemeList() {
    schemes.value = [...conceptStore.schemes];
    if (isEditor.value && !schemes.value.some((scheme) => scheme.id === NEW)) {
        schemes.value.unshift({ id: NEW, labels: [], top_concepts: [] });
    }
}

async function fetchStatements() {
    await trackStatementsFetch(async () => {
        const resources = await fetchLingoResources("scheme");
        const schemeStatementMap = new Map<string, SchemeStatement[]>();

        for (const resource of resources) {
            const statements = resource.aliased_data?.statement;
            if (statements) {
                schemeStatementMap.set(resource.resourceinstanceid, statements);
            }
        }
        statementsMap.value = schemeStatementMap;
    });
}

async function fetchSchemeEntries(fetchConceptStore: () => Promise<void>) {
    statementsMap.value = new Map();
    const isFetched = await trackFetch(async () => {
        await fetchConceptStore();
        buildSchemeList();
    });
    if (isFetched) {
        fetchStatements();
    }
}

function fetchSchemes() {
    return fetchSchemeEntries(() => conceptStore.refresh());
}
</script>

<template>
    <h1 class="p-hidden-accessible">{{ $gettext("Schemes") }}</h1>
    <Skeleton
        v-if="isLoading"
        class="loading-skeleton"
    />

    <div class="scheme-cards-container">
        <FetchErrorMessage
            v-if="fetchError && !isLoading"
            class="fetch-error"
            :summary="$gettext('Schemes could not be fetched.')"
            :error="fetchError"
            @retry="fetchSchemes"
        />
        <FetchErrorMessage
            v-else-if="statementsFetchError && !isLoading"
            class="fetch-error"
            :summary="$gettext('Scheme descriptions could not be fetched.')"
            :error="statementsFetchError"
            @retry="fetchStatements"
        />
        <ul class="scheme-cards">
            <li
                v-for="{ scheme, statements } in schemeEntries"
                :key="scheme.id"
            >
                <SchemeCard
                    :scheme="scheme"
                    :statements="statements"
                    @imported="fetchSchemes"
                />
            </li>
        </ul>
    </div>
</template>

<style scoped>
.loading-skeleton {
    width: 100%;
    height: 100%;
}

.fetch-error {
    margin-top: 1rem;
}

.scheme-cards-container {
    padding: 0rem 1rem;
    height: 100%;
    overflow: auto;
}
.scheme-cards {
    display: flex;
    flex-wrap: wrap;
    list-style-type: none;
    padding: 0;
}

.scheme-cards .p-card:first-child {
    background: var(--p-scheme-circle-background);
}
</style>

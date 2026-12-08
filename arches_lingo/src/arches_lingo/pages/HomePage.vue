<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import { useGettext } from "vue3-gettext";
import { storeToRefs } from "pinia";

import MultiSelect from "openvue/multiselect";
import Message from "openvue/message";
import Skeleton from "openvue/skeleton";

import { fetchLanguages } from "@/arches_vue_components/widgets/api.ts";
import {
    fetchDashboardStats,
    fetchLingoResources,
    fetchMissingTranslations,
} from "@/arches_lingo/api.ts";
import { useAnnouncer } from "@/arches_lingo/composables/useAnnouncer.ts";
import { useLanguageStore } from "@/arches_lingo/stores/useLanguageStore.ts";
import { useFetchState } from "@/arches_lingo/composables/useFetchState.ts";
import { extractDescriptors } from "@/arches_lingo/utils.ts";

import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";
import BreakdownsGrid from "@/arches_lingo/components/dashboard/BreakdownsGrid.vue";
import DashboardStatCards from "@/arches_lingo/components/dashboard/DashboardStatCards.vue";
import MissingTranslationsPanel from "@/arches_lingo/components/dashboard/MissingTranslationsPanel.vue";
import RecentActivityTable from "@/arches_lingo/components/dashboard/RecentActivityTable.vue";
import ReconciliationEndpointPanel from "@/arches_lingo/components/dashboard/ReconciliationEndpointPanel.vue";

import type { Language } from "@/arches_vue_components/types.ts";
import type {
    DashboardStats,
    MissingTranslationsResponse,
} from "@/arches_lingo/types/dashboard.ts";
import type { ActivityPeriod } from "@/arches_lingo/components/dashboard/RecentActivityTable.vue";
import type { ResourceInstanceResult } from "@/arches_lingo/types.ts";

const { $gettext, interpolate } = useGettext();
const { announce } = useAnnouncer();

const schemes = ref<ResourceInstanceResult[]>([]);
const { selectedLanguage } = storeToRefs(useLanguageStore());

function getSchemeOptionLabel(scheme: ResourceInstanceResult) {
    return (
        extractDescriptors(scheme, selectedLanguage.value).name ||
        scheme.name ||
        $gettext("Unnamed scheme")
    );
}
const { fetchError: schemesError, trackFetch: trackSchemesFetch } =
    useFetchState();
const selectedSchemeIds = ref<string[]>([]);

const stats = ref<DashboardStats | null>(null);
const {
    isLoading: isStatsLoading,
    fetchError: statsError,
    trackFetch: trackStatsFetch,
} = useFetchState({ initiallyLoading: true });

const ACTIVITY_PERIODS = computed<ActivityPeriod[]>(() => [
    { label: $gettext("Last 24 hours"), days: 1 },
    { label: $gettext("Last 7 days"), days: 7 },
    { label: $gettext("Last 30 days"), days: 30 },
    { label: $gettext("Last 90 days"), days: 90 },
    { label: $gettext("All time"), days: 0 },
]);
const selectedActivityPeriod = ref<ActivityPeriod>(ACTIVITY_PERIODS.value[1]);
watch(ACTIVITY_PERIODS, (periods) => {
    const match = periods.find(
        (p) => p.days === selectedActivityPeriod.value.days,
    );
    if (match) selectedActivityPeriod.value = match;
});

const languages = ref<Language[]>([]);
const { fetchError: languagesError, trackFetch: trackLanguagesFetch } =
    useFetchState();
const translationLanguage = ref<Language | null>(null);
const {
    isLoading: isMissingLoading,
    fetchError: missingTranslationsError,
    trackFetch: trackMissingTranslationsFetch,
} = useFetchState();
const missingTranslations = ref<MissingTranslationsResponse | null>(null);
const missingPage = ref(0);

async function loadSchemes() {
    await trackSchemesFetch(async () => {
        const data = await fetchLingoResources("scheme");
        schemes.value = data;
    });
}

async function loadLanguages() {
    await trackLanguagesFetch(async () => {
        const response = await fetchLanguages();
        languages.value = (response.languages ?? response) as Language[];
    });
}

async function loadStats() {
    const isFetched = await trackStatsFetch(async () => {
        stats.value = await fetchDashboardStats(
            selectedSchemeIds.value.length
                ? selectedSchemeIds.value
                : undefined,
            selectedActivityPeriod.value.days,
        );
    });
    if (!isFetched) {
        // Clear stale numbers so a failed filter change doesn't show old totals.
        stats.value = null;
    }
}

async function loadMissingTranslations() {
    const languageCode = translationLanguage.value?.code;
    if (!languageCode) return;
    const isFetched = await trackMissingTranslationsFetch(async () => {
        missingTranslations.value = await fetchMissingTranslations(
            languageCode,
            selectedSchemeIds.value.length
                ? selectedSchemeIds.value
                : undefined,
            missingPage.value + 1,
        );
    });
    if (!isFetched) {
        missingTranslations.value = null;
    }
}

const greeting = computed(() => {
    const name = stats.value?.user_display_name;
    if (name) {
        return interpolate($gettext("Welcome, %{name}"), { name }, true);
    }
    return $gettext("Welcome");
});

function onPageChange(event: { first: number; rows: number }) {
    missingPage.value = event.first / event.rows;
    loadMissingTranslations();
}

watch([selectedSchemeIds, selectedActivityPeriod], () => {
    missingPage.value = 0;
    loadStats();
    if (translationLanguage.value) {
        loadMissingTranslations();
    }
});

watch(translationLanguage, () => {
    missingPage.value = 0;
    loadMissingTranslations();
});

onMounted(async () => {
    await Promise.all([loadSchemes(), loadLanguages(), loadStats()]);
});

watch(
    isStatsLoading,
    (isLoading) => {
        // A failure is announced by the error message's alert role instead.
        if (!isLoading && statsError.value) return;
        announce(
            isLoading
                ? $gettext(
                      "Gathering the latest statistics, this may take a moment...",
                  )
                : $gettext("Statistics loaded"),
        );
    },
    { immediate: true },
);
</script>

<template>
    <div class="dashboard">
        <div class="dashboard-header">
            <h1 class="welcome-heading">
                <Skeleton
                    v-if="isStatsLoading"
                    height="2rem"
                    width="16rem"
                />
                <template v-else>{{ greeting }}</template>
            </h1>
            <div class="dashboard-filters">
                <FetchErrorMessage
                    v-if="schemesError"
                    :summary="
                        $gettext('The scheme filter could not be fetched.')
                    "
                    :error="schemesError"
                    @retry="loadSchemes"
                />
                <template v-else>
                    <label
                        for="scheme-filter"
                        class="filter-label"
                    >
                        {{ $gettext("Schemes") }}:
                    </label>
                    <MultiSelect
                        v-model="selectedSchemeIds"
                        input-id="scheme-filter"
                        :options="schemes"
                        :option-label="getSchemeOptionLabel"
                        option-value="resourceinstanceid"
                        :placeholder="$gettext('All schemes')"
                        :max-selected-labels="2"
                        :selected-items-label="
                            $gettext('%{count} schemes selected', {
                                count: String(selectedSchemeIds.length),
                            })
                        "
                        display="chip"
                        filter
                        class="scheme-select"
                    >
                        <template #option="slotProps">
                            {{ getSchemeOptionLabel(slotProps.option) }}
                        </template>
                    </MultiSelect>
                </template>
            </div>
        </div>

        <Message
            v-if="isStatsLoading"
            severity="secondary"
            :closable="false"
            class="stats-loading-notice"
        >
            <i
                class="pi pi-spin pi-sync stats-loading-spinner"
                aria-hidden="true"
            />
            <span>{{
                $gettext(
                    "Gathering the latest statistics, this may take a moment...",
                )
            }}</span>
        </Message>

        <FetchErrorMessage
            v-if="statsError && !isStatsLoading"
            :summary="$gettext('Dashboard statistics could not be fetched.')"
            :error="statsError"
            @retry="loadStats"
        />
        <template v-else>
            <DashboardStatCards
                :stats="stats"
                :is-loading="isStatsLoading"
            />

            <BreakdownsGrid
                :stats="stats"
                :is-loading="isStatsLoading"
            />

            <RecentActivityTable
                v-model:selected-activity-period="selectedActivityPeriod"
                :stats="stats"
                :is-loading="isStatsLoading"
                :activity-periods="ACTIVITY_PERIODS"
            />
        </template>

        <MissingTranslationsPanel
            v-model:translation-language="translationLanguage"
            :languages="languages"
            :languages-fetch-error="languagesError"
            :is-loading="isMissingLoading"
            :fetch-error="missingTranslationsError"
            :missing-translations="missingTranslations"
            :missing-page="missingPage"
            @retry="loadMissingTranslations"
            @retry-languages="loadLanguages"
            @page-change="onPageChange"
        />

        <ReconciliationEndpointPanel />
    </div>
</template>

<style scoped>
.dashboard {
    padding: 1.5rem;
    height: 100%;
    overflow-y: auto;
    display: flex;
    flex-direction: column;
    gap: 1.25rem;
}

.dashboard-header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 0.75rem;
}

.welcome-heading {
    font-size: var(--p-lingo-font-size-xlarge);
    font-weight: var(--p-lingo-font-weight-normal);
    margin: 0;
    color: var(--p-text-color);
}

.dashboard-filters {
    display: flex;
    align-items: center;
    gap: 0.5rem;
}

.filter-label {
    font-size: var(--p-lingo-font-size-small);
    font-weight: var(--p-lingo-font-weight-normal);
    color: var(--p-lingo-muted-color);
    white-space: nowrap;
}

.scheme-select {
    min-width: 14rem;
    border-radius: 0.125rem;
}

.stats-loading-notice {
    border-radius: 0.125rem;
}

.stats-loading-spinner {
    margin-inline-end: 0.375rem;
}

@media (max-width: 960px) {
    .dashboard-header {
        flex-direction: column;
        align-items: flex-start;
    }
}
</style>

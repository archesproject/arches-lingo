import { computed } from "vue";

import { useRoute, useRouter } from "vue-router";

import { routeNames } from "@/arches_lingo/routes.ts";
import { PRESERVED_QUERY_PARAMS } from "@/arches_lingo/constants.ts";
import { CANDIDATE_STATUS_PENDING } from "@/arches_lingo/components/ConceptMatching/constants.ts";
import { candidateStatusFromRoute } from "@/arches_lingo/components/ConceptMatching/utils.ts";

import type { ComputedRef } from "vue";
import type { LocationQueryRaw, RouteLocationRaw } from "vue-router";
import type { ConceptMatchCandidateStatus } from "@/arches_lingo/types.ts";

interface MatchReviewView {
    runId?: number | null;
    pageNumber?: number;
    status?: ConceptMatchCandidateStatus;
    search?: string;
}

// The run is part of the path, which the app keys its RouterView on, so it is
// fixed for the life of the page; only the page and queue change underneath it.
export function useMatchReviewRoute(): {
    activeRunId: number | null;
    candidateStatus: ComputedRef<ConceptMatchCandidateStatus>;
    pageNumber: ComputedRef<number>;
    searchText: ComputedRef<string>;
    conceptIdToSearchFrom: () => string | null;
    showView: (
        view: MatchReviewView,
        options?: { replace?: boolean },
    ) => Promise<unknown>;
} {
    const route = useRoute();
    const router = useRouter();

    const activeRunId = runIdInRoute();
    const candidateStatus = computed(() =>
        candidateStatusFromRoute(route.query.status),
    );
    const pageNumber = computed(pageNumberInRoute);
    const searchText = computed(() =>
        typeof route.query.search === "string" ? route.query.search : "",
    );

    function runIdInRoute(): number | null {
        const rawRunId = Array.isArray(route.params.runId)
            ? route.params.runId[0]
            : route.params.runId;
        const runId = Number(rawRunId);
        return rawRunId && Number.isInteger(runId) && runId > 0 ? runId : null;
    }

    function pageNumberInRoute(): number {
        const routePageNumber = Number(route.query.page);
        return Number.isInteger(routePageNumber) && routePageNumber > 0
            ? routePageNumber
            : 1;
    }

    function conceptIdToSearchFrom(): string | null {
        const conceptId = route.query.concept;
        return typeof conceptId === "string" && conceptId ? conceptId : null;
    }

    function routeForView({
        runId = activeRunId,
        pageNumber: viewPageNumber = pageNumber.value,
        status = candidateStatus.value,
        search = searchText.value,
    }: MatchReviewView): RouteLocationRaw {
        // Paging stays on this path, so the app-wide guard that carries the
        // Explore panel's query between pages doesn't run.
        const query: LocationQueryRaw = Object.fromEntries(
            PRESERVED_QUERY_PARAMS.filter(
                (param) => route.query[param] !== undefined,
            ).map((param) => [param, route.query[param]]),
        );
        if (viewPageNumber > 1) {
            query.page = String(viewPageNumber);
        }
        if (status !== CANDIDATE_STATUS_PENDING) {
            query.status = status;
        }
        if (search) {
            query.search = search;
        }
        return {
            name: routeNames.conceptMatches,
            params: runId === null ? {} : { runId: String(runId) },
            query,
        };
    }

    function showView(
        view: MatchReviewView,
        { replace = false }: { replace?: boolean } = {},
    ): Promise<unknown> {
        const location = routeForView(view);
        return replace ? router.replace(location) : router.push(location);
    }

    return {
        activeRunId,
        candidateStatus,
        pageNumber,
        searchText,
        conceptIdToSearchFrom,
        showView,
    };
}

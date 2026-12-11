import { describe, expect, it, vi } from "vitest";

import {
    useFetchRetry,
    useFetchState,
} from "@/arches_lingo/composables/useFetchState.ts";

describe("useFetchState", () => {
    it("keeps the error of a failed fetch until the next one starts", async () => {
        const { isLoading, fetchError, trackFetch } = useFetchState();
        const failure = new Error("Network down");

        const failedFetchSucceeded = await trackFetch(async () => {
            throw failure;
        });

        expect(failedFetchSucceeded).toBe(false);
        expect(fetchError.value).toBe(failure);
        expect(isLoading.value).toBe(false);

        const retrySucceeded = await trackFetch(async () => {});

        expect(retrySucceeded).toBe(true);
        expect(fetchError.value).toBeUndefined();
    });
});

describe("useFetchRetry", () => {
    it("clears the error and shows loading before refetching", () => {
        const state = useFetchState();
        state.fetchError.value = new Error("Network down");
        const refetch = vi.fn();

        useFetchRetry(state, refetch)();

        expect(state.fetchError.value).toBeUndefined();
        expect(state.isLoading.value).toBe(true);
        expect(refetch).toHaveBeenCalledOnce();
    });
});

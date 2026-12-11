import { ref } from "vue";

import type { Ref } from "vue";

export function useFetchState({ initiallyLoading = false } = {}) {
    const isLoading = ref(initiallyLoading);
    const fetchError = ref<unknown>();

    async function trackFetch(request: () => Promise<void>): Promise<boolean> {
        isLoading.value = true;
        fetchError.value = undefined;
        try {
            await request();
            return true;
        } catch (error) {
            fetchError.value = error;
            return false;
        } finally {
            isLoading.value = false;
        }
    }

    return { isLoading, fetchError, trackFetch };
}

// Clears the error and reruns the fetch. Pass the state that the fetch shows.
export function useFetchRetry(
    state: { fetchError: Ref<unknown>; isLoading: Ref<boolean> },
    refetch: () => void,
) {
    return function retryFetch() {
        state.fetchError.value = undefined;
        state.isLoading.value = true;
        refetch();
    };
}

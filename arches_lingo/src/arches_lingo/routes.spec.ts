import { beforeEach, describe, expect, it, vi } from "vitest";

import { createMemoryHistory, createRouter } from "vue-router";

vi.mock("@/arches_lingo/api.ts", () => ({
    resolveSchemeIdentifier: vi.fn(),
    resolveConceptIdentifier: vi.fn(),
}));

import {
    resolveConceptIdentifier,
    resolveSchemeIdentifier,
} from "@/arches_lingo/api.ts";
import { routeNames, routes } from "@/arches_lingo/routes.ts";

function createTestRouter() {
    return createRouter({
        history: createMemoryHistory(),
        routes,
    });
}

describe("unknown identifiers", () => {
    beforeEach(() => {
        vi.mocked(resolveSchemeIdentifier).mockResolvedValue(null);
        vi.mocked(resolveConceptIdentifier).mockResolvedValue(null);
    });

    it("shows the not-found page at the URL the user followed", async () => {
        const url = "/schemes/aat/concepts/missing?tab=notes#labels";
        const router = createTestRouter();

        await router.push(url);

        expect(router.currentRoute.value.name).toBe(routeNames.notFound);
        expect(router.currentRoute.value.fullPath).toBe(url);
    });

    it("resolves an unknown path to the not-found page, not the lookup failure page", () => {
        const router = createTestRouter();

        expect(router.resolve("/nonsense/path").name).toBe(routeNames.notFound);
    });
});

describe("identifier lookups that fail", () => {
    it.each([
        ["concept", "/schemes/aat/concepts/300000000?tab=notes"],
        ["scheme", "/schemes/aat"],
    ])(
        "shows the lookup failure page for a %s at the URL the user followed",
        async (_resourceType, url) => {
            vi.mocked(resolveSchemeIdentifier).mockRejectedValue(
                new SyntaxError("Unexpected token '<'"),
            );
            vi.mocked(resolveConceptIdentifier).mockRejectedValue(
                new TypeError("Failed to fetch"),
            );
            const router = createTestRouter();

            await router.push(url);

            expect(router.currentRoute.value.name).toBe(
                routeNames.identifierLookupFailed,
            );
            expect(router.currentRoute.value.fullPath).toBe(url);
        },
    );

    it("opens the concept once a retried lookup succeeds", async () => {
        vi.mocked(resolveConceptIdentifier).mockRejectedValueOnce(
            new Error("Internal Server Error"),
        );
        vi.mocked(resolveConceptIdentifier).mockResolvedValueOnce({
            resourceinstanceid: "concept-id",
        });
        const router = createTestRouter();
        const url = "/schemes/aat/concepts/300000000";

        await router.push(url);
        await router.replace({ path: url, force: true });

        expect(router.currentRoute.value.name).toBe(
            routeNames.conceptByIdentifier,
        );
        expect(router.currentRoute.value.meta.resolvedResourceId).toBe(
            "concept-id",
        );
    });
});

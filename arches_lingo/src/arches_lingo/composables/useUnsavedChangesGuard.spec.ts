import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { defineComponent, h } from "vue";
import { mount } from "@vue/test-utils";
import { createMemoryHistory, createRouter } from "vue-router";

import type { ConfirmationOptions } from "openvue/confirmationoptions";
import type { VueWrapper } from "@vue/test-utils";

const requiredConfirmations: ConfirmationOptions[] = [];
let answerConfirmation: (options: ConfirmationOptions) => void = () => {};

vi.mock("openvue/useconfirm", () => ({
    useConfirm: () => ({
        require: (options: ConfirmationOptions) => {
            requiredConfirmations.push(options);
            queueMicrotask(() => answerConfirmation(options));
        },
    }),
}));

vi.mock("vue3-gettext", () => ({
    useGettext: () => ({ $gettext: (message: string) => message }),
}));

import { useEditorDirtyState } from "@/arches_lingo/composables/useEditorDirtyState.ts";
import { useUnsavedChangesGuard } from "@/arches_lingo/composables/useUnsavedChangesGuard.ts";

const PageComponent = { render: () => h("div") };

function createRouterCarryingHierarchyQuery() {
    const router = createRouter({
        history: createMemoryHistory(),
        routes: [
            { path: "/concept/:id", component: PageComponent },
            { path: "/scheme/:id", component: PageComponent },
        ],
    });
    return router;
}

function mountGuard(router: ReturnType<typeof createRouter>) {
    const GuardHost = defineComponent({
        setup() {
            useUnsavedChangesGuard(router);
            router.beforeEach((to, from) => {
                if (from.query.hierarchy && !to.query.hierarchy) {
                    return {
                        ...to,
                        query: { ...to.query, hierarchy: from.query.hierarchy },
                    };
                }
            });
            return () => h("div");
        },
    });
    return mount(GuardHost);
}

describe("useUnsavedChangesGuard", () => {
    const { isEditorDirty, isUnsavedChangesConfirmOpen } =
        useEditorDirtyState();
    let mountedHost: VueWrapper | undefined;

    beforeEach(() => {
        requiredConfirmations.length = 0;
    });

    afterEach(() => {
        mountedHost?.unmount();
        isEditorDirty.value = false;
        isUnsavedChangesConfirmOpen.value = false;
    });

    async function startOnDirtyConceptWithExplorePanelOpen() {
        const router = createRouterCarryingHierarchyQuery();
        await router.push("/concept/first?hierarchy=1");
        mountedHost = mountGuard(router);
        isEditorDirty.value = true;
        return router;
    }

    it("asks once when a later guard redirects the approved navigation", async () => {
        answerConfirmation = (options) => options.accept!();
        const router = await startOnDirtyConceptWithExplorePanelOpen();

        await router.push("/concept/second");

        expect(requiredConfirmations).toHaveLength(1);
        expect(router.currentRoute.value.fullPath).toBe(
            "/concept/second?hierarchy=1",
        );
    });

    it("stays put when the user keeps editing", async () => {
        answerConfirmation = (options) => options.reject!();
        const router = await startOnDirtyConceptWithExplorePanelOpen();

        await router.push("/concept/second");

        expect(requiredConfirmations).toHaveLength(1);
        expect(router.currentRoute.value.fullPath).toBe(
            "/concept/first?hierarchy=1",
        );
    });

    it("asks again for the next navigation after an approved one", async () => {
        answerConfirmation = (options) => options.accept!();
        const router = await startOnDirtyConceptWithExplorePanelOpen();

        await router.push("/concept/second");
        await router.push("/scheme/third");

        expect(requiredConfirmations).toHaveLength(2);
        expect(router.currentRoute.value.fullPath).toBe(
            "/scheme/third?hierarchy=1",
        );
    });
});

import { mount } from "@vue/test-utils";
import OpenVue from "openvue/config";
import { describe, expect, it } from "vitest";

import PageHelpPanel from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/PageHelpPanel.vue";

function mountPageHelpPanel() {
    return mount(PageHelpPanel, {
        props: { shouldShowPageHelpPanel: true },
        global: {
            plugins: [OpenVue],
            mocks: {
                $gettext: (message: string) => message,
            },
            stubs: {
                Drawer: { template: "<div><slot /></div>" },
            },
        },
    });
}

describe("PageHelpPanel", () => {
    it("renders every help section under the introduction heading", () => {
        const wrapper = mountPageHelpPanel();

        expect(wrapper.find("h2").text()).toBe("Arches Lingo");
        expect(wrapper.findAll("section h3")).toHaveLength(18);
    });

    it("replaces every placeholder in the help text", () => {
        const wrapper = mountPageHelpPanel();

        expect(wrapper.text()).not.toContain("%{");
        expect(wrapper.text()).toContain(
            "/schemes/<scheme identifier>/concepts/<concept identifier>",
        );
    });

    it("shows a badge for every lifecycle state, including Locked", () => {
        const wrapper = mountPageHelpPanel();
        const badgeLabels = wrapper
            .findAll(".lifecycle-state-badge")
            .map((badge) => badge.text());

        expect(badgeLabels).toEqual([
            "Draft",
            "Published",
            "Editing",
            "Retired",
            "Locked",
        ]);
    });
});

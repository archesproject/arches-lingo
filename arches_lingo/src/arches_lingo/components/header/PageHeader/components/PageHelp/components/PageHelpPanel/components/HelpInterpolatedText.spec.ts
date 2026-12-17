import { mount } from "@vue/test-utils";
import { describe, expect, it } from "vitest";

import HelpInterpolatedText from "@/arches_lingo/components/header/PageHeader/components/PageHelp/components/PageHelpPanel/components/HelpInterpolatedText.vue";

describe("HelpInterpolatedText", () => {
    it("renders code values in place of their placeholders without escaping them", () => {
        const wrapper = mount(HelpInterpolatedText, {
            props: {
                message: "Use %{schemePlaceholder} in the template.",
                codeValues: { schemePlaceholder: "<scheme_identifier>" },
            },
        });

        expect(wrapper.find("code").text()).toBe("<scheme_identifier>");
        expect(wrapper.text()).toBe("Use <scheme_identifier> in the template.");
    });

    it("renders a named slot in place of its placeholder", () => {
        const wrapper = mount(HelpInterpolatedText, {
            props: { message: "Report issues on %{githubLink}." },
            slots: { githubLink: '<a href="https://example.org">GitHub</a>' },
        });

        expect(wrapper.find("a").text()).toBe("GitHub");
        expect(wrapper.text()).toBe("Report issues on GitHub.");
    });

    it("renders a message without placeholders as plain text", () => {
        const wrapper = mount(HelpInterpolatedText, {
            props: { message: "Merges cannot be undone." },
        });

        expect(wrapper.find("code").exists()).toBe(false);
        expect(wrapper.text()).toBe("Merges cannot be undone.");
    });
});

import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useLanguageStore } from "@/arches_lingo/stores/useLanguageStore.ts";

const gettext = vi.hoisted(() => ({
    current: "ar",
    translations: {} as Record<string, Record<string, string>>,
}));

vi.mock("vue3-gettext", () => ({
    useGettext: () => gettext,
}));

vi.mock("@/arches_lingo/api.ts", () => ({
    fetchLanguages: vi.fn(async () => [
        {
            code: "en",
            default_direction: "ltr",
            id: 1,
            isdefault: true,
            name: "English",
            scope: "system",
        },
        {
            code: "ar",
            default_direction: "rtl",
            id: 2,
            isdefault: false,
            name: "Arabic",
            scope: "system",
        },
    ]),
    fetchI18nData: vi.fn(async (languageCode?: string) => ({
        enabled_languages: { en: "English", ar: "Arabic" },
        translations: { [languageCode ?? "ar"]: {} },
    })),
}));

describe("useLanguageStore", () => {
    beforeEach(() => {
        setActivePinia(createPinia());
        gettext.current = "ar";
    });

    it("uses the database default as the system language when the interface starts in another language", async () => {
        const languageStore = useLanguageStore();

        await languageStore.initialize();

        expect(languageStore.selectedLanguage.code).toBe("ar");
        expect(languageStore.systemLanguage.code).toBe("en");
    });

    it("counts each language switch after the interface language changes", async () => {
        const languageStore = useLanguageStore();
        await languageStore.initialize();
        const english = languageStore.availableLanguages.find(
            (language) => language.code === "en",
        )!;

        await languageStore.setSelectedLanguage(english);

        expect(gettext.current).toBe("en");
        expect(languageStore.languageSwitchCount).toBe(1);
    });
});

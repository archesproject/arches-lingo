import Cookies from "js-cookie";
import { createPinia, setActivePinia } from "pinia";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
    fetchAppSettings,
    fetchI18nData,
    fetchLanguages,
} from "@/arches_lingo/api.ts";
import { useLanguageStore } from "@/arches_lingo/stores/useLanguageStore.ts";

import type { Language } from "@/arches_vue_components/types";

const gettext = vi.hoisted(() => ({
    current: "ar",
    translations: {} as Record<string, Record<string, string>>,
}));

vi.mock("vue3-gettext", () => ({
    useGettext: () => gettext,
}));

vi.mock("@/arches_lingo/api.ts", () => ({
    fetchAppSettings: vi.fn(),
    fetchLanguages: vi.fn(),
    fetchI18nData: vi.fn(async (languageCode?: string) => ({
        enabled_languages: { en: "English", ar: "Arabic" },
        translations: { [languageCode ?? "ar"]: {} },
        language: languageCode ?? "ar",
    })),
}));

const englishRow: Language = {
    code: "en",
    default_direction: "ltr",
    id: 1,
    isdefault: true,
    name: "English",
    scope: "system",
};
const arabicRow: Language = {
    code: "ar",
    default_direction: "rtl",
    id: 2,
    isdefault: false,
    name: "Arabic",
    scope: "system",
};

function deferI18nResponse(languageCode: string) {
    let resolveResponse!: () => void;
    const response = new Promise<Awaited<ReturnType<typeof fetchI18nData>>>(
        (resolve) => {
            resolveResponse = () =>
                resolve({
                    enabled_languages: { en: "English", ar: "Arabic" },
                    translations: { [languageCode]: {} },
                    language: languageCode,
                });
        },
    );
    vi.mocked(fetchI18nData).mockReturnValueOnce(response);
    return resolveResponse;
}

async function initializeLanguageStore() {
    const languageStore = useLanguageStore();
    await languageStore.initialize();
    const findLanguage = (code: string) =>
        languageStore.availableLanguages.find(
            (language) => language.code === code,
        )!;
    return {
        languageStore,
        english: findLanguage("en"),
        arabic: findLanguage("ar"),
    };
}

describe("useLanguageStore", () => {
    beforeEach(() => {
        setActivePinia(createPinia());
        gettext.current = "ar";
        Cookies.remove("django_language", { path: "/" });
        vi.mocked(fetchLanguages).mockResolvedValue([englishRow, arabicRow]);
        vi.mocked(fetchAppSettings).mockResolvedValue({
            language_code: "en",
        } as Awaited<ReturnType<typeof fetchAppSettings>>);
    });

    it("uses the settings language as the system language when the interface starts in another language", async () => {
        const { languageStore } = await initializeLanguageStore();

        expect(languageStore.selectedLanguage.code).toBe("ar");
        expect(languageStore.systemLanguage.code).toBe("en");
        expect(languageStore.systemLanguage.id).toBe(englishRow.id);
    });

    it("prefers the settings language over a different database default", async () => {
        vi.mocked(fetchLanguages).mockResolvedValue([
            { ...englishRow, isdefault: false },
            { ...arabicRow, isdefault: true },
        ]);

        const { languageStore } = await initializeLanguageStore();

        expect(languageStore.systemLanguage.code).toBe("en");
        expect(languageStore.systemLanguage.id).toBe(englishRow.id);
    });

    it("uses the settings language as the system language when it has no database row", async () => {
        vi.mocked(fetchLanguages).mockResolvedValue([
            { ...arabicRow, isdefault: true },
        ]);

        const { languageStore } = await initializeLanguageStore();

        expect(languageStore.systemLanguage.code).toBe("en");
    });

    it("falls back to the database default when the settings fail to load", async () => {
        vi.mocked(fetchAppSettings).mockRejectedValue(new Error("offline"));
        vi.mocked(fetchLanguages).mockResolvedValue([
            { ...englishRow, isdefault: false },
            { ...arabicRow, isdefault: true },
        ]);
        gettext.current = "en";

        const { languageStore } = await initializeLanguageStore();

        expect(languageStore.systemLanguage.code).toBe("ar");
    });

    it("counts each language switch after the interface language changes", async () => {
        const { languageStore, english } = await initializeLanguageStore();

        await languageStore.setSelectedLanguage(english);

        expect(gettext.current).toBe("en");
        expect(languageStore.languageSwitchCount).toBe(1);
    });

    it("still switches, and reports the error, when the translations fail to load", async () => {
        const { languageStore, english } = await initializeLanguageStore();
        vi.mocked(fetchI18nData).mockRejectedValueOnce(new Error("offline"));

        await expect(
            languageStore.setSelectedLanguage(english),
        ).rejects.toThrow("offline");

        expect(gettext.current).toBe("en");
        expect(languageStore.languageSwitchCount).toBe(1);
        expect(languageStore.isSwitchingLanguage).toBe(false);
    });

    it("reports a switch in progress until the translations load", async () => {
        const { languageStore, english } = await initializeLanguageStore();
        const resolveEnglish = deferI18nResponse("en");

        const englishSwitch = languageStore.setSelectedLanguage(english);
        expect(languageStore.isSwitchingLanguage).toBe(true);

        resolveEnglish();
        await englishSwitch;
        expect(languageStore.isSwitchingLanguage).toBe(false);
    });

    it.each([
        ["the earlier response arrives last", ["ar", "en"]],
        ["the later response arrives last", ["en", "ar"]],
    ])(
        "applies only the latest language when %s",
        async (_description, resolutionOrder) => {
            const { languageStore, english, arabic } =
                await initializeLanguageStore();
            const resolveResponseByLanguage: Record<string, () => void> = {
                en: deferI18nResponse("en"),
                ar: deferI18nResponse("ar"),
            };

            const englishSwitch = languageStore.setSelectedLanguage(english);
            const arabicSwitch = languageStore.setSelectedLanguage(arabic);
            for (const languageCode of resolutionOrder) {
                resolveResponseByLanguage[languageCode]();
                await Promise.resolve();
            }
            await Promise.all([englishSwitch, arabicSwitch]);

            expect(languageStore.selectedLanguage.code).toBe("ar");
            expect(gettext.current).toBe("ar");
            expect(languageStore.languageSwitchCount).toBe(1);
            expect(languageStore.isSwitchingLanguage).toBe(false);
        },
    );
});

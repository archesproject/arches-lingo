import Cookies from "js-cookie";
import { ref } from "vue";
import { defineStore } from "pinia";
import { useGettext } from "vue3-gettext";

import { fetchI18nData, fetchLanguages } from "@/arches_lingo/api.ts";
import { FALLBACK_LANGUAGE } from "@/arches_lingo/constants.ts";
import { useAppSettingsStore } from "@/arches_lingo/stores/useAppSettingsStore.ts";
import { getAutonym } from "@/arches_lingo/utils.ts";

import type { Language } from "@/arches_vue_components/types";

export const useLanguageStore = defineStore("language", () => {
    const gettext = useGettext();
    const appSettingsStore = useAppSettingsStore();

    // The language the server rendered the page in, before any switch.
    const requestLanguageCode = gettext.current ?? FALLBACK_LANGUAGE.code;

    const selectedLanguage = ref<Language>({
        ...FALLBACK_LANGUAGE,
        code: requestLanguageCode,
        name: requestLanguageCode,
    });
    const systemLanguage = ref<Language>({
        ...FALLBACK_LANGUAGE,
        code: requestLanguageCode,
        name: requestLanguageCode,
        isdefault: true,
    });
    const availableLanguages = ref<Language[]>([]);
    const languageSwitchCount = ref(0);
    const isSwitchingLanguage = ref(false);

    // A quick switch away and back can leave an earlier request still
    // loading; only the latest request may apply its language.
    let latestLanguageRequestNumber = 0;

    async function setSelectedLanguage(language: Language) {
        if (language.code === selectedLanguage.value.code) return;
        selectedLanguage.value = language;

        Cookies.set("django_language", language.code, {
            path: "/",
            sameSite: "Strict",
        });

        const languageRequestNumber = ++latestLanguageRequestNumber;
        isSwitchingLanguage.value = true;

        let translationsError: unknown = null;
        try {
            const i18nData = await fetchI18nData(language.code);
            Object.assign(gettext.translations, i18nData.translations);
        } catch (error) {
            translationsError = error;
        }

        if (languageRequestNumber !== latestLanguageRequestNumber) return;

        gettext.current = language.code;
        languageSwitchCount.value++;
        isSwitchingLanguage.value = false;

        if (translationsError) throw translationsError;
    }

    async function initialize() {
        try {
            const [dbLanguages, i18nData] = await Promise.all([
                fetchLanguages(),
                fetchI18nData(),
                appSettingsStore.initialize().catch(() => undefined),
            ]);

            Object.assign(gettext.translations, i18nData.translations);

            const dbByCode = new Map(
                dbLanguages.map((lang) => [lang.code, lang]),
            );
            availableLanguages.value = Object.entries(
                i18nData.enabled_languages,
            ).map(([code, settingsName]) => {
                const dbLang = dbByCode.get(code);
                return dbLang
                    ? { ...dbLang, name: getAutonym(code, dbLang.name) }
                    : {
                          ...FALLBACK_LANGUAGE,
                          code,
                          name: getAutonym(code, settingsName),
                      };
            });

            // The system language is settings.LANGUAGE_CODE, as on the server.
            // Only if the settings could not load does the database default,
            // then the request language, stand in for it.
            const settingsLanguageCode =
                appSettingsStore.systemLanguageCode ||
                dbLanguages.find((lang) => lang.isdefault)?.code ||
                requestLanguageCode;
            const dbSystem = dbLanguages.find(
                (lang) => lang.code === settingsLanguageCode,
            );
            systemLanguage.value = dbSystem
                ? {
                      ...dbSystem,
                      name: getAutonym(dbSystem.code, dbSystem.name),
                  }
                : {
                      ...FALLBACK_LANGUAGE,
                      code: settingsLanguageCode,
                      name: getAutonym(
                          settingsLanguageCode,
                          i18nData.enabled_languages[settingsLanguageCode] ??
                              settingsLanguageCode,
                      ),
                  };

            // Initial language priority:
            // 1. django_language cookie (user's previous explicit choice)
            // 2. Request language, if enabled
            // 3. First available language
            const cookieCode = Cookies.get("django_language");
            const cookieMatch = cookieCode
                ? availableLanguages.value.find(
                      (lang) => lang.code === cookieCode,
                  )
                : undefined;
            const requestLanguageMatch = availableLanguages.value.find(
                (lang) => lang.code === requestLanguageCode,
            );
            const initial =
                cookieMatch ??
                requestLanguageMatch ??
                availableLanguages.value[0];

            if (initial) {
                selectedLanguage.value = initial;
                if (gettext.current !== initial.code) {
                    gettext.current = initial.code;
                }
            }
        } catch {
            // Keep placeholder Language objects if fetch fails.
        }
    }

    return {
        selectedLanguage,
        systemLanguage,
        availableLanguages,
        languageSwitchCount,
        isSwitchingLanguage,
        setSelectedLanguage,
        initialize,
    };
});

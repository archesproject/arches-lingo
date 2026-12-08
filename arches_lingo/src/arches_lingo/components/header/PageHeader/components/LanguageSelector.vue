<script setup lang="ts">
import { computed, ref, useId, useTemplateRef } from "vue";
import { useGettext } from "vue3-gettext";
import { storeToRefs } from "pinia";
import { useToast } from "openvue/usetoast";

import Button from "openvue/button";
import Popover from "openvue/popover";
import RadioButton from "openvue/radiobutton";

import {
    useConfirmDiscard,
    useEditorDirtyState,
} from "@/arches_lingo/composables/useEditorDirtyState.ts";
import { useLanguageStore } from "@/arches_lingo/stores/useLanguageStore.ts";
import {
    ARROW_KEYS,
    DEFAULT_ERROR_TOAST_LIFE,
    ERROR,
} from "@/arches_lingo/constants.ts";

import type { PopoverMethods } from "openvue/popover";
import type { Language } from "@/arches_vue_components/types";

const { $gettext } = useGettext();
const toast = useToast();

const languageStore = useLanguageStore();
const { selectedLanguage, availableLanguages } = storeToRefs(languageStore);
const { isEditorDirty } = useEditorDirtyState();
const { confirmDiscard } = useConfirmDiscard();

const popover = useTemplateRef<PopoverMethods>("popover");
const isLanguageSelectorVisible = ref(false);
const languageSelectionLegendId = useId();

const highlightedCode = ref(selectedLanguage.value.code);
let isArrowKeyHeld = false;

const showSelector = computed(() => availableLanguages.value.length > 1);

function changeLanguage(code: string) {
    const language = availableLanguages.value.find(
        (availableLanguage) => availableLanguage.code === code,
    );
    if (!language || language.code === selectedLanguage.value.code) return;

    // Switching languages reloads the page, which would discard an open edit.
    if (isEditorDirty.value) {
        confirmDiscard({
            onDiscard: () => {
                isEditorDirty.value = false;
                switchLanguage(language);
            },
            onKeepEditing: () => {
                highlightedCode.value = selectedLanguage.value.code;
            },
        });
        return;
    }
    switchLanguage(language);
}

async function switchLanguage(language: Language) {
    try {
        await languageStore.setSelectedLanguage(language);
    } catch (error) {
        toast.add({
            severity: ERROR,
            life: DEFAULT_ERROR_TOAST_LIFE,
            summary: $gettext("Unable to load translations"),
            detail: error instanceof Error ? error.message : undefined,
        });
    }
}

function onLanguageRadioChange(code: string) {
    highlightedCode.value = code;
    if (!isArrowKeyHeld) {
        changeLanguage(code);
    }
}

function onLanguageRadioKeydown(event: KeyboardEvent) {
    if (ARROW_KEYS.has(event.key)) {
        isArrowKeyHeld = true;
    } else if (event.key === "Enter") {
        event.preventDefault();
        changeLanguage(highlightedCode.value);
    }
}

function onLanguageRadioKeyup(event: KeyboardEvent) {
    if (ARROW_KEYS.has(event.key)) {
        isArrowKeyHeld = false;
    }
}

function onLanguageSelectorShow() {
    highlightedCode.value = selectedLanguage.value.code;
    isArrowKeyHeld = false;
    isLanguageSelectorVisible.value = true;
}

function openLanguageSelector(event: MouseEvent) {
    popover.value!.toggle(event);
}
</script>

<template>
    <div
        v-if="showSelector"
        class="language-selector"
    >
        <Button
            aria-haspopup="dialog"
            :aria-expanded="isLanguageSelectorVisible"
            @click="openLanguageSelector"
        >
            <div class="language-abbreviation-circle">
                {{ selectedLanguage.code }}
            </div>
            <span :lang="selectedLanguage.code">{{
                selectedLanguage.name
            }}</span>
        </Button>

        <Popover
            ref="popover"
            :pt="{ root: { 'aria-labelledby': languageSelectionLegendId } }"
            @show="onLanguageSelectorShow"
            @hide="isLanguageSelectorVisible = false"
        >
            <fieldset
                class="popover-header"
                @keydown="onLanguageRadioKeydown"
                @keyup="onLanguageRadioKeyup"
            >
                <legend
                    :id="languageSelectionLegendId"
                    class="header-title"
                >
                    {{ $gettext("Language Selection") }}
                </legend>
                <div class="formats-container">
                    <span
                        v-for="language in availableLanguages"
                        :key="language.code"
                        class="selection"
                    >
                        <RadioButton
                            :key="language.code"
                            :model-value="highlightedCode"
                            :input-id="`language-${language.code}`"
                            name="ui-language"
                            :value="language.code"
                            :pt="{
                                input: {
                                    autofocus:
                                        language.code === selectedLanguage.code,
                                },
                            }"
                            @update:model-value="onLanguageRadioChange"
                        />
                        <label :for="`language-${language.code}`">
                            <span :lang="language.code">{{
                                language.name
                            }}</span>
                            ({{ language.code }})
                        </label>
                    </span>
                </div>
            </fieldset>
        </Popover>
    </div>
</template>

<style scoped>
.language-selector {
    display: flex;
    align-items: center;
    gap: 0.5rem;
}

.p-button {
    background: transparent !important;
    border: none !important;
    color: inherit !important;
    border-radius: 0;
    font-size: 0.875rem;
}

.p-button:hover {
    background: var(--p-lingo-navigation-bar-hover-background) !important;
}

.language-abbreviation-circle {
    width: 2rem;
    height: 2rem;
    border-radius: 50%;
    display: flex;
    align-items: center;
    justify-content: center;
    background-color: var(--p-amber-800);
    border: 0.09rem solid var(--p-primary-950);
}

.p-popover-content {
    padding: 0rem;
}

.popover-header {
    font-family: var(--p-lingo-font-family);
    padding: 0.5rem 0.5rem;
    margin: 0;
    border: none;
    min-inline-size: 0;
}

.header-title {
    width: 100%;
    margin: 0rem 0rem 0.5rem 0rem;
    padding: 0 0 0.5rem 0;
    border-bottom: 0.0625rem solid var(--p-header-toolbar-border);
    font-weight: 400;
}

.selection {
    display: flex;
    gap: 0.5rem;
    padding: 0.2rem 0.2rem 0.4rem 0.2rem;
    font-size: var(--p-lingo-font-size-small);
    align-items: center;
    color: var(--p-list-option-icon-color);
}
</style>

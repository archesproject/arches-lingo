import { describe, expect, it } from "vitest";

import {
    LABEL_LANGUAGE_NODE_ALIAS,
    LABEL_RELATION_NODE_ALIAS,
    SKOS_ALT_LABEL_URI,
    SKOS_PREF_LABEL_URI,
} from "@/arches_lingo/constants.ts";
import {
    applyLabelDefaults,
    chooseLabelTypeUri,
} from "@/arches_lingo/composables/useNewTileDefaults.ts";

import type { Language } from "@/arches_vue_components/types.ts";
import type {
    LabelDefaultsInput,
    RelationOption,
} from "@/arches_lingo/composables/useNewTileDefaults.ts";

const languages = [{ code: "en", name: "English" }] as Language[];

function buildRelationOption(uri: string): RelationOption {
    return {
        list_item_id: `${uri}-item`,
        uri,
        list_item_values: [
            {
                id: `${uri}-value`,
                list_item_id: `${uri}-item`,
                language_id: "en",
                value: uri,
                valuetype_id: "prefLabel",
            },
        ],
    };
}

function buildInput(
    existingLabels: LabelDefaultsInput["existingLabels"],
): LabelDefaultsInput {
    return {
        uiLanguageCode: "en",
        systemLanguageCode: "en",
        languages,
        relationOptions: [
            buildRelationOption(SKOS_PREF_LABEL_URI),
            buildRelationOption(SKOS_ALT_LABEL_URI),
        ],
        existingLabels,
    };
}

describe("chooseLabelTypeUri", () => {
    it("chooses prefLabel when the language has no prefLabel yet", () => {
        const existingLabels = [
            { languageCode: "de", typeUri: SKOS_PREF_LABEL_URI },
            { languageCode: "en", typeUri: SKOS_ALT_LABEL_URI },
        ];
        expect(chooseLabelTypeUri(existingLabels, "en")).toBe(
            SKOS_PREF_LABEL_URI,
        );
    });

    it("chooses altLabel when the language already has a prefLabel", () => {
        const existingLabels = [
            { languageCode: "en", typeUri: SKOS_PREF_LABEL_URI },
        ];
        expect(chooseLabelTypeUri(existingLabels, "en")).toBe(
            SKOS_ALT_LABEL_URI,
        );
    });

    it("chooses nothing when the existing labels are unknown", () => {
        expect(chooseLabelTypeUri(undefined, "en")).toBeUndefined();
    });
});

describe("applyLabelDefaults", () => {
    const blankTile = { aliased_data: {} };

    it("preselects the language and label type", () => {
        const tile = applyLabelDefaults(blankTile, buildInput([]));
        const aliasedData = tile.aliased_data as Record<string, unknown>;
        expect(aliasedData[LABEL_LANGUAGE_NODE_ALIAS]).toBeDefined();
        expect(aliasedData[LABEL_RELATION_NODE_ALIAS]).toBeDefined();
    });

    it("preselects only the language when the existing labels are unknown", () => {
        const tile = applyLabelDefaults(blankTile, buildInput(undefined));
        const aliasedData = tile.aliased_data as Record<string, unknown>;
        expect(aliasedData[LABEL_LANGUAGE_NODE_ALIAS]).toBeDefined();
        expect(aliasedData[LABEL_RELATION_NODE_ALIAS]).toBeUndefined();
    });
});

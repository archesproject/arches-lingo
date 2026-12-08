import { ref, watch } from "vue";

import { useLanguageStore as useUiLanguageStore } from "@/arches_lingo/stores/useLanguageStore.ts";
import { useLanguageStore as useLanguageOptionsStore } from "@/arches_vue_components/stores/useLanguageStore.ts";
import { useReferenceSelectOptionsStore } from "@/arches_controlled_lists/stores/useReferenceSelectOptionsStore.ts";

import { buildLanguageAliasedNodeData } from "@/arches_vue_components/datatypes/language/utils.ts";
import { buildReferenceSelectAliasedNodeData } from "@/arches_controlled_lists/datatypes/reference-select/utils.ts";
import { resolveLanguageOption } from "@/arches_lingo/utils.ts";

import {
    LABEL_LANGUAGE_NODE_ALIAS,
    LABEL_RELATION_NODE_ALIAS,
    NOTE_LANGUAGE_NODE_ALIAS,
    SKOS_ALT_LABEL_URI,
    SKOS_PREF_LABEL_URI,
} from "@/arches_lingo/constants.ts";

import type { Ref } from "vue";
import type {
    AliasedData,
    AliasedNodeData,
    AliasedTileData,
    Language,
} from "@/arches_vue_components/types.ts";
import type {
    ReferenceSelectLabel,
    ReferenceSelectNodeValue,
} from "@/arches_controlled_lists/datatypes/reference-select/types.ts";

/** The part of a tile the defaults touch. Section loaders pass their own tile types. */
type AliasedTile = { aliased_data: object };

export interface ExistingLabel {
    languageCode: string | null;
    typeUri: string | null;
}

/**
 * One option as the controlled list endpoint returns it: a flat item, not a
 * tree node. The widget wraps these itself before rendering them.
 */
export interface RelationOption {
    list_item_id: string;
    uri: string;
    list_item_values: ReferenceSelectLabel[];
    children?: RelationOption[];
}

export interface LabelDefaultsInput {
    uiLanguageCode: string;
    systemLanguageCode: string;
    languages: Language[];
    relationOptions: RelationOption[];
    existingLabels: ExistingLabel[];
}

function nodeValueOf(aliasedData: AliasedData, alias: string): unknown {
    const nodeData = aliasedData[alias] as AliasedNodeData | undefined;
    return nodeData?.node_value;
}

function withNodeData<Tile extends AliasedTile>(
    tile: Tile,
    nodeData: Record<string, AliasedNodeData>,
): Tile {
    return {
        ...tile,
        aliased_data: { ...tile.aliased_data, ...nodeData },
    };
}

/**
 * Reads the language code and label type URI of each existing label tile.
 * The server's one-prefLabel-per-language rule compares the same two values.
 */
export function toExistingLabels(
    labelTiles: Array<Pick<AliasedTileData, "aliased_data">>,
): ExistingLabel[] {
    return labelTiles.map((tile) => {
        const languageCode = nodeValueOf(
            tile.aliased_data,
            LABEL_LANGUAGE_NODE_ALIAS,
        );
        const relationValue = nodeValueOf(
            tile.aliased_data,
            LABEL_RELATION_NODE_ALIAS,
        );
        const firstRelation = Array.isArray(relationValue)
            ? (relationValue[0] as { uri?: string } | undefined)
            : undefined;
        return {
            languageCode:
                typeof languageCode === "string" ? languageCode : null,
            typeUri: firstRelation?.uri ?? null,
        };
    });
}

/**
 * prefLabel when the resource has none in this language, otherwise altLabel.
 */
export function chooseLabelTypeUri(
    existingLabels: ExistingLabel[],
    languageCode: string,
): string {
    const hasPrefLabelInLanguage = existingLabels.some(
        (label) =>
            label.languageCode === languageCode &&
            label.typeUri === SKOS_PREF_LABEL_URI,
    );
    return hasPrefLabelInLanguage ? SKOS_ALT_LABEL_URI : SKOS_PREF_LABEL_URI;
}

function findOptionByUri(
    options: RelationOption[],
    uri: string,
): RelationOption | undefined {
    for (const option of options) {
        if (option.uri === uri) {
            return option;
        }
        const match = findOptionByUri(option.children ?? [], uri);
        if (match) {
            return match;
        }
    }
    return undefined;
}

/**
 * Builds the value the reference select editor emits when the option is
 * picked, so the widget preselects it and the tile saves the same shape.
 */
function buildLabelTypeNodeValue(
    option: RelationOption,
): ReferenceSelectNodeValue | undefined {
    const listId = option.list_item_values.find(
        (item) => item.list_item_id === option.list_item_id,
    )?.id;
    if (!listId) {
        return undefined;
    }
    return {
        list_id: listId,
        labels: option.list_item_values,
        uri: option.uri,
    };
}

/**
 * Pure: returns the blank label tile with the UI language and a label type
 * preselected. Leaves the language empty when the UI language has no row
 * (never guesses another language), and leaves the type empty without a
 * language, since the prefLabel check needs one.
 */
export function applyLabelDefaults<Tile extends AliasedTile>(
    blankTile: Tile,
    input: LabelDefaultsInput,
): Tile {
    const language = resolveLanguageOption(
        input.uiLanguageCode,
        input.languages,
    );
    if (!language) {
        return blankTile;
    }

    const nodeData: Record<string, AliasedNodeData> = {
        [LABEL_LANGUAGE_NODE_ALIAS]: buildLanguageAliasedNodeData(
            language.code,
            input.languages,
        ),
    };

    const typeUri = chooseLabelTypeUri(input.existingLabels, language.code);
    const typeOption = findOptionByUri(input.relationOptions, typeUri);
    const typeValue = typeOption && buildLabelTypeNodeValue(typeOption);
    if (typeValue) {
        nodeData[LABEL_RELATION_NODE_ALIAS] =
            buildReferenceSelectAliasedNodeData(
                [typeValue],
                input.uiLanguageCode,
                input.systemLanguageCode,
            );
    }

    return withNodeData(blankTile, nodeData);
}

/**
 * Pure: returns the blank note tile with the UI language preselected.
 */
export function applyNoteDefaults<Tile extends AliasedTile>(
    blankTile: Tile,
    uiLanguageCode: string,
    languages: Language[],
): Tile {
    const language = resolveLanguageOption(uiLanguageCode, languages);
    if (!language) {
        return blankTile;
    }
    return withNodeData(blankTile, {
        [NOTE_LANGUAGE_NODE_ALIAS]: buildLanguageAliasedNodeData(
            language.code,
            languages,
        ),
    });
}

/**
 * Applies the new-tile defaults to a blank tile from the API. If the language
 * or label options can't be loaded, returns the blank tile unchanged so the
 * editor still opens with empty fields.
 */
export function useNewTileDefaults() {
    const uiLanguageStore = useUiLanguageStore();
    const languageOptionsStore = useLanguageOptionsStore();
    const referenceSelectOptionsStore = useReferenceSelectOptionsStore();

    async function loadLanguages(): Promise<Language[]> {
        await languageOptionsStore.fetchAllLanguages();
        return languageOptionsStore.languages;
    }

    async function withLabelDefaults<Tile extends AliasedTile>(
        blankTile: Tile,
        graphSlug: string,
        existingLabels: ExistingLabel[],
    ): Promise<Tile> {
        try {
            const [languages, relationOptions] = await Promise.all([
                loadLanguages(),
                referenceSelectOptionsStore.fetchWidgetOptions(
                    graphSlug,
                    LABEL_RELATION_NODE_ALIAS,
                ),
            ]);
            return applyLabelDefaults(blankTile, {
                uiLanguageCode: uiLanguageStore.selectedLanguage.code,
                systemLanguageCode: uiLanguageStore.systemLanguage.code,
                languages,
                relationOptions: relationOptions as unknown as RelationOption[],
                existingLabels,
            });
        } catch {
            return blankTile;
        }
    }

    async function withNoteDefaults<Tile extends AliasedTile>(
        blankTile: Tile,
    ): Promise<Tile> {
        try {
            const languages = await loadLanguages();
            return applyNoteDefaults(
                blankTile,
                uiLanguageStore.selectedLanguage.code,
                languages,
            );
        } catch {
            return blankTile;
        }
    }

    return { withLabelDefaults, withNoteDefaults };
}

export interface BlankTileDefaultsOptions<Tile extends AliasedTile> {
    isNewTile: boolean;
    applyDefaults: (blankTile: Tile) => Promise<Tile>;
    onDefaultsApplied: () => void;
}

/**
 * Applies defaults to the blank tile a section loads, at the point the tile
 * list is set. It takes the list ref, so it works on any loader that still
 * sets that ref. While defaults are pending, `isApplyingDefaults` is true, and
 * the section should keep its skeleton up and hold back "editor loaded".
 */
export function useBlankTileDefaults<Tile extends AliasedTile>(
    tiles: Ref<Tile[]>,
    options: BlankTileDefaultsOptions<Tile>,
) {
    const isApplyingDefaults = ref(false);
    const defaultedTiles = new WeakSet<Tile>();

    async function applyToBlankTile(blankTile: Tile) {
        isApplyingDefaults.value = true;
        try {
            const defaultedTile = await options.applyDefaults(blankTile);
            defaultedTiles.add(defaultedTile);
            tiles.value = [defaultedTile];
        } finally {
            isApplyingDefaults.value = false;
        }
        options.onDefaultsApplied();
    }

    watch(
        tiles,
        (tileList) => {
            const [blankTile] = tileList;
            if (
                !options.isNewTile ||
                tileList.length !== 1 ||
                defaultedTiles.has(blankTile) ||
                isApplyingDefaults.value
            ) {
                return;
            }
            void applyToBlankTile(blankTile);
        },
        { flush: "sync" },
    );

    return { isApplyingDefaults };
}

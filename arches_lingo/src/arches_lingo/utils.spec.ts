import {
    CONCEPT_ICON,
    DRAFT_LIFECYCLE_STATE_ID,
    EDITING_LIFECYCLE_STATE_ID,
    GUIDE_TERM_ICON,
    LOCKED_LIFECYCLE_STATE_ID,
    PUBLISHED_LIFECYCLE_STATE_ID,
    RETIRED_LIFECYCLE_STATE_ID,
    SCHEME_ICON,
} from "@/arches_lingo/constants.ts";
import {
    buildLanguageAliasedNodeData,
    canUserDereferenceResource,
    dataIsScheme,
    dataIsConcept,
    focusNeighborAfterRemoval,
    focusWithoutScrolling,
    getCurrentResourceId,
    getSafeNextPath,
    getSplitterGutterPassThrough,
    resolveLanguageOption,
    scaleWithRootFontSize,
    splitLabelForFilterHighlight,
    treeFromSchemes,
} from "@/arches_lingo/utils.ts";
import { routeNames } from "@/arches_lingo/routes.ts";
import schemesFixture from "./fixtures/test_scheme.json";

import type { Language } from "@/arches_vue_components/types.ts";
import type { IconLabels, Scheme } from "@/arches_lingo/types";

const ENGLISH: Language = {
    code: "en",
    default_direction: "ltr",
    id: 1,
    isdefault: true,
    name: "English",
    scope: "system",
};

const iconLabels: IconLabels = {
    concept: "Concept",
    guideTerm: "Guide Term",
    scheme: "Scheme",
    topConcept: "Top Concept",
};

describe("Duck-typing helpers", () => {
    it("Should distinguish schemes from concepts", () => {
        const scheme = schemesFixture["schemes"][0];
        expect(dataIsScheme(scheme)).toBeTruthy();
        expect(dataIsConcept(scheme)).toBeFalsy();
    });
});

describe("Build scheme hierarchy", () => {
    it("Should shape schemes into TreeNodes", () => {
        const nodes = treeFromSchemes(
            schemesFixture["schemes"] as Scheme[],
            ENGLISH,
            ENGLISH,
            iconLabels,
            null,
        );
        const schemeNode = nodes[0];
        expect(schemeNode.label).toEqual("Test Scheme");
        expect(schemeNode.iconLabel).toEqual("Scheme");
        expect(schemeNode.data.top_concepts.length).toEqual(2);

        const topConcept = schemeNode.data.top_concepts[0];
        expect(topConcept.labels[0].value).toEqual("Concept 1");
        expect(topConcept.narrower.length).toEqual(4);
    });
    it("Should hide other top concepts when focusing child of another", () => {
        const nodesBeforeFocus = treeFromSchemes(
            schemesFixture["schemes"] as Scheme[],
            ENGLISH,
            ENGLISH,
            iconLabels,
            null,
        );
        const focusedNode = nodesBeforeFocus[0].children![0].children!.find(
            (n) => n.data.labels[0].value === "Concept 2",
        )!;
        const nodesAfterFocus = treeFromSchemes(
            schemesFixture["schemes"] as Scheme[],
            ENGLISH,
            ENGLISH,
            iconLabels,
            focusedNode as unknown as string,
        );
        const scheme = nodesAfterFocus[0];
        expect(scheme.children!.length).toEqual(2); // Only Concept 1 and Concept 2
    });

    it("Should use guide term icon for guide term concepts", () => {
        const nodes = treeFromSchemes(
            schemesFixture["schemes"] as Scheme[],
            ENGLISH,
            ENGLISH,
            iconLabels,
            null,
        );
        const schemeNode = nodes[0];

        // Scheme node should have scheme icon
        expect(schemeNode.icon).toEqual(SCHEME_ICON);

        // Top concept (Concept 1) is not a guide term
        const topConceptNode = schemeNode.children![0];
        expect(topConceptNode.icon).toEqual(CONCEPT_ICON);

        // Concept 3 is a guide term in the fixture
        const concept3Node = topConceptNode.children!.find(
            (n) => n.data.labels[0].value === "Concept 3",
        )!;
        expect(concept3Node.icon).toEqual(GUIDE_TERM_ICON);

        // Concept 2 is not a guide term
        const concept2Node = topConceptNode.children!.find(
            (n) => n.data.labels[0].value === "Concept 2",
        )!;
        expect(concept2Node.icon).toEqual(CONCEPT_ICON);
    });
});

describe("Cyclic hierarchies", () => {
    // SKOS lets concepts declare each other a parent, and the concept store
    // hands out one shared object per concept, so once both sides have their
    // children loaded `narrower` holds a real cycle. Without a guard the tree
    // build recurses until the tab dies.
    function buildMutuallyNestedConcepts() {
        const first = {
            id: "aaaaaaaa-0000-0000-0000-000000000001",
            labels: [
                {
                    value: "first",
                    language_id: "en",
                    valuetype_id: "prefLabel",
                },
            ],
            narrower: [],
            has_narrower: true,
        } as unknown as Scheme["top_concepts"][number];

        const second = {
            id: "aaaaaaaa-0000-0000-0000-000000000002",
            labels: [
                {
                    value: "second",
                    language_id: "en",
                    valuetype_id: "prefLabel",
                },
            ],
            narrower: [],
            has_narrower: true,
        } as unknown as Scheme["top_concepts"][number];

        first.narrower = [second];
        second.narrower = [first];
        return { first, second };
    }

    it("Should terminate and not repeat a concept inside its own subtree", () => {
        const { first } = buildMutuallyNestedConcepts();
        const scheme = {
            id: "bbbbbbbb-0000-0000-0000-000000000001",
            labels: [
                {
                    value: "scheme",
                    language_id: "en",
                    valuetype_id: "prefLabel",
                },
            ],
            top_concepts: [first],
        } as unknown as Scheme;

        const nodes = treeFromSchemes(
            [scheme],
            ENGLISH,
            ENGLISH,
            iconLabels,
            null,
            true,
            () => true,
        );

        const firstNode = nodes[0].children![0];
        expect(firstNode.label).toBe("first");

        const secondNode = firstNode.children![0];
        expect(secondNode.label).toBe("second");

        // The cycle closes here: `second.narrower` points back at `first`, and
        // that edge must be dropped rather than followed.
        expect(secondNode.children).toHaveLength(0);
    });
});

describe("RDF dereferencing permissions", () => {
    it("Should let signed-in users dereference any lifecycle state", () => {
        expect(
            canUserDereferenceResource(false, EDITING_LIFECYCLE_STATE_ID),
        ).toBe(true);
        expect(canUserDereferenceResource(false, undefined)).toBe(true);
    });

    it("Should let anonymous users dereference only public lifecycle states", () => {
        expect(
            canUserDereferenceResource(true, PUBLISHED_LIFECYCLE_STATE_ID),
        ).toBe(true);
        expect(
            canUserDereferenceResource(true, LOCKED_LIFECYCLE_STATE_ID),
        ).toBe(true);
        expect(
            canUserDereferenceResource(true, RETIRED_LIFECYCLE_STATE_ID),
        ).toBe(true);
        expect(canUserDereferenceResource(true, DRAFT_LIFECYCLE_STATE_ID)).toBe(
            false,
        );
        expect(
            canUserDereferenceResource(true, EDITING_LIFECYCLE_STATE_ID),
        ).toBe(false);
    });

    it("Should not let anonymous users dereference before the state loads", () => {
        expect(canUserDereferenceResource(true, undefined)).toBe(false);
    });
});

describe("Splitter gutter pass-through", () => {
    it("Should put the separator role, name and range on the focusable handle", () => {
        const passThrough = getSplitterGutterPassThrough({
            label: "Resize the Explore panel",
            primaryPanelId: "hierarchy-panel",
        });

        expect(passThrough.gutter.role).toBe("none");
        expect(passThrough.gutterHandle).toMatchObject({
            role: "separator",
            "aria-label": "Resize the Explore panel",
            "aria-controls": "hierarchy-panel",
            "aria-valuemin": 0,
            "aria-valuemax": 100,
        });
    });

    it("Should give the separator the orientation perpendicular to the layout", () => {
        const sideBySide = getSplitterGutterPassThrough({
            label: "Resize",
            primaryPanelId: "panel",
            layout: "horizontal",
        });
        const stacked = getSplitterGutterPassThrough({
            label: "Resize",
            primaryPanelId: "panel",
            layout: "vertical",
        });

        expect(sideBySide.gutterHandle["aria-orientation"]).toBe("vertical");
        expect(stacked.gutterHandle["aria-orientation"]).toBe("horizontal");
    });

    it("Should hide the gutter while the resized panel is hidden", () => {
        const visible = getSplitterGutterPassThrough({
            label: "Resize",
            primaryPanelId: "panel",
        });
        const hidden = getSplitterGutterPassThrough({
            label: "Resize",
            primaryPanelId: "panel",
            isVisible: false,
        });

        expect(visible.gutter.style.display).toBe("flex");
        expect(hidden.gutter.style.display).toBe("none");
    });
});

describe("Focus after removing a list item", () => {
    async function getFocusTarget(
        remainingItems: string[],
        removedIndex: number,
    ) {
        let focusedTarget: string | null = null;
        await focusNeighborAfterRemoval({
            remainingItems,
            removedIndex,
            focusItem: (item) => {
                focusedTarget = item;
            },
            focusWhenEmpty: () => {
                focusedTarget = "empty";
            },
        });
        return focusedTarget;
    }

    it("focuses the item that took the removed one's place", async () => {
        // "b" was removed from ["a", "b", "c"].
        expect(await getFocusTarget(["a", "c"], 1)).toBe("c");
    });

    it("focuses the previous item when the last one was removed", async () => {
        // "c" was removed from ["a", "b", "c"].
        expect(await getFocusTarget(["a", "b"], 2)).toBe("b");
    });

    it("falls back when the list is now empty", async () => {
        expect(await getFocusTarget([], 0)).toBe("empty");
    });
});

describe("Focus and sizing helpers", () => {
    afterEach(() => {
        document.documentElement.style.fontSize = "";
        document.body.replaceChildren();
    });

    it("scales a pixel size with the root font size", () => {
        document.documentElement.style.fontSize = "20px";
        expect(scaleWithRootFontSize(36)).toBe(45);
    });

    it("makes a heading focusable but leaves a button's tab stop alone", () => {
        const heading = document.createElement("h2");
        const button = document.createElement("button");
        document.body.append(heading, button);

        focusWithoutScrolling(heading);
        expect(document.activeElement).toBe(heading);
        expect(heading.getAttribute("tabindex")).toBe("-1");

        focusWithoutScrolling(button);
        expect(document.activeElement).toBe(button);
        expect(button.hasAttribute("tabindex")).toBe(false);
    });
});

describe("splitLabelForFilterHighlight", () => {
    it.each(["(", "+", "?", "["])("treats %s as literal text", (filter) => {
        const parts = splitLabelForFilterHighlight("abc (a.c) + ?", filter);
        expect(parts.map((part) => part.text).join("")).toBe("abc (a.c) + ?");
    });

    it("matches regex characters literally", () => {
        expect(splitLabelForFilterHighlight("abc (a.c)", "a.c")).toEqual([
            { text: "abc (", highlight: false },
            { text: "a.c", highlight: true },
            { text: ")", highlight: false },
        ]);
    });
});

describe("getSafeNextPath", () => {
    it.each(["/", "/concept/123?scheme=1"])(
        "accepts the same-origin path %s",
        (path) => {
            expect(getSafeNextPath(path)).toBe(path);
        },
    );

    it.each([
        "https://example.com/",
        "//example.com/",
        "/\\example.com/",
        "/\t/example.com/",
        "/.//example.com/",
        "/%2e//example.com/",
        "javascript:alert(1)",
        "concept/123",
        undefined,
    ])("rejects %s", (value) => {
        expect(getSafeNextPath(value)).toBeUndefined();
    });
});

function makeRoute(
    name: string,
    params: Record<string, string> = {},
    meta: Record<string, unknown> = {},
) {
    return { name, params, meta };
}

describe("getCurrentResourceId", () => {
    it("prefers the resolved id on identifier routes", () => {
        expect(
            getCurrentResourceId(
                makeRoute(
                    routeNames.conceptByIdentifier,
                    { scheme: "abc", concept: "12" },
                    { resolvedResourceId: "c2" },
                ),
            ),
        ).toBe("c2");
    });

    it.each([routeNames.source, routeNames.contributor])(
        "ignores the id on %s routes",
        (name) => {
            expect(
                getCurrentResourceId(makeRoute(name, { id: "r1" })),
            ).toBeUndefined();
        },
    );
});

describe("resolveLanguageOption", () => {
    const options = [{ code: "en" }, { code: "en-GB" }, { code: "fr" }];

    it("returns the option with the exact code", () => {
        expect(resolveLanguageOption("en-GB", options)).toEqual({
            code: "en-GB",
        });
    });

    it("prefers an exact match over a case-insensitive match", () => {
        const mixedCaseOptions = [{ code: "en-gb" }, { code: "en-GB" }];
        expect(resolveLanguageOption("en-GB", mixedCaseOptions)).toEqual({
            code: "en-GB",
        });
    });

    it("matches case-insensitively when the cases differ", () => {
        expect(resolveLanguageOption("en-gb", options)).toEqual({
            code: "en-GB",
        });
    });

    it("falls back to the base subtag when the region has no row", () => {
        expect(resolveLanguageOption("fr-CA", options)).toEqual({ code: "fr" });
    });

    it("returns undefined rather than guessing a different language", () => {
        expect(resolveLanguageOption("de", options)).toBeUndefined();
        expect(resolveLanguageOption("en-US", [{ code: "en-GB" }])).toBe(
            undefined,
        );
    });

    it("returns undefined for a missing code or an empty option list", () => {
        expect(resolveLanguageOption(null, options)).toBeUndefined();
        expect(resolveLanguageOption("", options)).toBeUndefined();
        expect(resolveLanguageOption("en", [])).toBeUndefined();
    });
});

describe("buildLanguageAliasedNodeData", () => {
    it("shows the language name for its code", () => {
        const languages = [
            { code: "en", name: "English" },
            { code: "fr", name: "French" },
        ] as Language[];

        expect(buildLanguageAliasedNodeData("fr", languages)).toEqual({
            node_value: "fr",
            display_value: "French",
            details: [],
        });
    });
});

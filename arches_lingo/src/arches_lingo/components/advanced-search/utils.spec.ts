import { describe, expect, it } from "vitest";

import { queryHasCriteria } from "@/arches_lingo/components/advanced-search/utils.ts";

import type {
    AdvancedSearchQuery,
    SearchCondition,
} from "@/arches_lingo/types.ts";

function query(
    ...conditions: AdvancedSearchQuery["conditions"]
): AdvancedSearchQuery {
    return { operator: "and", conditions };
}

function condition(overrides: Partial<SearchCondition>): SearchCondition {
    return { id: "condition", facet: "label", value: "", ...overrides };
}

describe("queryHasCriteria", () => {
    it("is false for a query with no conditions", () => {
        expect(queryHasCriteria(query())).toBe(false);
    });

    it("is false for a value facet left blank", () => {
        expect(queryHasCriteria(query(condition({ value: "  " })))).toBe(false);
    });

    it("is true for a value facet with a value", () => {
        expect(queryHasCriteria(query(condition({ value: "Xylophone" })))).toBe(
            true,
        );
    });

    it("is true for an exists match without a value", () => {
        expect(
            queryHasCriteria(query(condition({ match_mode: "exists" }))),
        ).toBe(true);
    });

    it("is true for a top concept facet without a scheme", () => {
        expect(
            queryHasCriteria(
                query(condition({ facet: "top_concept", value: "" })),
            ),
        ).toBe(true);
    });

    it("is true for a related image facet that only checks for an image", () => {
        expect(
            queryHasCriteria(
                query(
                    condition({
                        facet: "related_image",
                        image_attribute: "has_image",
                    }),
                ),
            ),
        ).toBe(true);
    });

    it("is false for a related image facet that needs a file name", () => {
        expect(
            queryHasCriteria(
                query(
                    condition({
                        facet: "related_image",
                        image_attribute: "file_name",
                    }),
                ),
            ),
        ).toBe(false);
    });

    it("looks inside nested groups", () => {
        const nestedGroup = {
            id: "group",
            operator: "or" as const,
            conditions: [condition({ value: "Xylophone" })],
        };

        expect(queryHasCriteria(query(nestedGroup))).toBe(true);
        expect(
            queryHasCriteria(
                query({ ...nestedGroup, conditions: [condition({})] }),
            ),
        ).toBe(false);
    });
});

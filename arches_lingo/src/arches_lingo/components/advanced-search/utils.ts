import type {
    AdvancedSearchQuery,
    SearchCondition,
    SearchGroup,
} from "@/arches_lingo/types.ts";

function conditionHasCriteria(condition: SearchCondition): boolean {
    if (
        condition.match_mode === "exists" ||
        condition.facet === "top_concept"
    ) {
        return true;
    }
    if (
        condition.facet === "related_image" &&
        (condition.image_attribute ?? "has_image") === "has_image"
    ) {
        return true;
    }
    return String(condition.value).trim() !== "";
}

function nodeHasCriteria(node: SearchCondition | SearchGroup): boolean {
    if ("facet" in node) {
        return conditionHasCriteria(node);
    }
    return node.conditions.some(nodeHasCriteria);
}

export function queryHasCriteria(query: AdvancedSearchQuery): boolean {
    return query.conditions.some(nodeHasCriteria);
}

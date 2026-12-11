import { ref } from "vue";
import { defineStore } from "pinia";

import {
    addToConceptSet,
    createConceptSet,
    deleteConceptSet,
    fetchConceptSets,
    removeFromConceptSet,
} from "@/arches_lingo/api.ts";

import type { ConceptSetItem } from "@/arches_lingo/types.ts";

export const useConceptSetStore = defineStore("conceptSets", () => {
    const conceptSets = ref<ConceptSetItem[]>([]);

    async function loadConceptSets() {
        const result = await fetchConceptSets();
        conceptSets.value = result.data;
    }

    function setMemberCount(setId: number, memberCount: number) {
        conceptSets.value = conceptSets.value.map((setItem) =>
            setItem.id === setId
                ? { ...setItem, member_count: memberCount }
                : setItem,
        );
    }

    async function createSet(name: string, description: string) {
        const created = await createConceptSet(name, description);
        conceptSets.value = [created, ...conceptSets.value];
        return created;
    }

    async function deleteSet(setId: number) {
        await deleteConceptSet(setId);
        conceptSets.value = conceptSets.value.filter(
            (setItem) => setItem.id !== setId,
        );
    }

    async function addConcepts(setId: number, conceptIds: string[]) {
        const result = await addToConceptSet(setId, conceptIds);
        setMemberCount(setId, result.member_count);
        return result;
    }

    async function removeConcepts(setId: number, conceptIds: string[]) {
        const result = await removeFromConceptSet(setId, conceptIds);
        setMemberCount(setId, result.member_count);
        return result;
    }

    return {
        conceptSets,
        loadConceptSets,
        createSet,
        deleteSet,
        addConcepts,
        removeConcepts,
    };
});

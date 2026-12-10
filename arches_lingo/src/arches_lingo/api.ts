import arches from "arches";
import Cookies from "js-cookie";
import { generateArchesURL } from "@/arches/utils/generate-arches-url.ts";

import type { Language } from "@/arches_vue_components/types";
import type {
    AdvancedSearchQuery,
    AdvancedSearchResponse,
    AdvancedSearchOptions,
    AppSettings,
    ConceptInstance,
    ConceptMatchCandidatePage,
    ConceptMatchCandidateStatus,
    ConceptMatchLinkResult,
    ConceptMatchLinkType,
    ConceptMatchRun,
    ConceptMatchRunRequest,
    ConceptMatchStatusChange,
    ConceptSetDetail,
    DeleteConceptStrategy,
    ConceptSetItem,
    DigitalObjectInstance,
    EditLogEntry,
    LifecycleState,
    PaginatedResourceListResponse,
    SavedSearchItem,
    Scheme,
    SchemeInstance,
    ThesaurusExportResponse,
    ThesaurusExportScope,
    TileData,
    User,
    ConceptMergeHistoryEntry,
    ConceptMergePreview,
    ConceptMergeResult,
    MergeRequestPayload,
    ReconciliationWorksheetScope,
} from "@/arches_lingo/types";
import type {
    MatchLinkImportPreview,
    MatchLinkImportRecord,
} from "@/arches_lingo/components/generic/MatchLinkImportDialog/types.ts";
import type {
    MissingTranslationsResponse,
    DashboardStats,
} from "@/arches_lingo/types/dashboard.ts";

function getToken() {
    const token = Cookies.get("csrftoken");
    if (!token) {
        throw new Error("Missing csrftoken");
    }
    return token;
}

export class ResourceNotFoundError extends Error {}

export const login = async (username: string, password: string) => {
    const response = await fetch(arches.urls.api_login, {
        method: "POST",
        headers: { "X-CSRFTOKEN": getToken() },
        body: JSON.stringify({ username, password }),
    });
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const logout = async () => {
    const response = await fetch(arches.urls.api_logout, {
        method: "POST",
        headers: { "X-CSRFTOKEN": getToken() },
    });
    if (response.ok) return true;
    const parsedError = await response.json();
    throw new Error(parsedError.message || response.statusText);
};

export const fetchAppSettings = async (): Promise<AppSettings> => {
    const response = await fetch(
        generateArchesURL("arches_lingo:api-lingo-settings"),
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchUser = async (): Promise<User> => {
    const response = await fetch(
        generateArchesURL("arches_lingo:api-lingo-user"),
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchUserProfile = async (): Promise<User> => {
    const response = await fetch(
        generateArchesURL("arches_lingo:api-lingo-user-profile"),
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const updateUserProfile = async (
    profile: Pick<User, "first_name" | "last_name" | "email"> & {
        phone?: string;
    },
): Promise<User> => {
    const response = await fetch(
        generateArchesURL("arches_lingo:api-lingo-user-profile"),
        {
            method: "PUT",
            headers: {
                "X-CSRFTOKEN": getToken(),
                "Content-Type": "application/json",
            },
            body: JSON.stringify(profile),
        },
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const changePassword = async (
    oldPassword: string,
    newPassword: string,
    newPassword2: string,
): Promise<{ success: string }> => {
    const response = await fetch(
        generateArchesURL("arches_lingo:api-lingo-change-password"),
        {
            method: "POST",
            headers: {
                "X-CSRFTOKEN": getToken(),
                "Content-Type": "application/json",
            },
            body: JSON.stringify({
                old_password: oldPassword,
                new_password: newPassword,
                new_password2: newPassword2,
            }),
        },
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchLingoResources = async (graphSlug: string) => {
    const response = await fetch(arches.urls.api_lingo_resources(graphSlug));
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchLingoResource = async (
    graphSlug: string,
    resourceInstanceId: string,
) => {
    const response = await fetch(
        arches.urls.api_lingo_resource(graphSlug, resourceInstanceId),
    );
    if (response.status === 404) {
        throw new ResourceNotFoundError(response.statusText);
    }
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchLingoResourcesBatch = async (
    graphSlug: string,
    resourceInstanceIds: string[],
) => {
    const params = {
        resource_ids: resourceInstanceIds.join(","),
    };

    const response = await fetch(
        `${arches.urls.api_lingo_resources(graphSlug)}?${new URLSearchParams(params)}`,
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchSources = async (
    search: string = "",
    limit: number = 25,
    offset: number = 0,
    resourceIds?: string[],
): Promise<PaginatedResourceListResponse> => {
    const params = new URLSearchParams({
        limit: String(limit),
        offset: String(offset),
    });
    if (search) {
        params.set("search", search);
    }
    if (resourceIds?.length) {
        resourceIds.forEach((id) => params.append("ids", id));
    }
    const response = await fetch(
        `${generateArchesURL("arches_lingo:api-lingo-sources")}?${params}`,
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchContributors = async (
    search: string = "",
    limit: number = 25,
    offset: number = 0,
    resourceIds?: string[],
): Promise<PaginatedResourceListResponse> => {
    const params = new URLSearchParams({
        limit: String(limit),
        offset: String(offset),
    });
    if (search) {
        params.set("search", search);
    }
    if (resourceIds?.length) {
        resourceIds.forEach((id) => params.append("ids", id));
    }
    const response = await fetch(
        `${generateArchesURL("arches_lingo:api-lingo-contributors")}?${params}`,
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchLingoResourcePartial = async (
    graphSlug: string,
    resourceId: string,
    nodegroupAlias: string,
) => {
    const response = await fetch(
        arches.urls.api_lingo_resource_partial(
            graphSlug,
            resourceId,
            nodegroupAlias,
        ),
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const updateLingoResourceFromForm = async (
    graphSlug: string,
    resourceId: string,
    formData: FormData,
) => {
    const headers = {
        "X-CSRFTOKEN": getToken(),
    };
    const response = await fetch(
        arches.urls.api_lingo_resource(graphSlug, resourceId),
        {
            method: "PATCH",
            headers: headers,
            body: formData,
        },
    );
    const parsed = await response.json();
    if (!response.ok)
        throw new Error(
            parsed.message || parsed.content || response.statusText,
        );
    return parsed;
};

export const updateLingoResource = async (
    graphSlug: string,
    resourceId: string,
    instance: SchemeInstance | ConceptInstance | DigitalObjectInstance,
) => {
    const headers = {
        "X-CSRFTOKEN": getToken(),
        "Content-Type": "application/json",
    };

    const response = await fetch(
        arches.urls.api_lingo_resource(graphSlug, resourceId),
        {
            method: "PATCH",
            headers: headers,
            body: JSON.stringify(instance),
        },
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const deleteConceptWithStrategy = async (
    graphSlug: string,
    conceptId: string,
    strategy: DeleteConceptStrategy,
): Promise<void> => {
    console.log("[stub] deleteConceptWithStrategy", {
        graphSlug,
        conceptId,
        strategy,
    });
};

export const deleteLingoResource = async (
    graphSlug: string,
    resourceId: string,
) => {
    const response = await fetch(
        arches.urls.api_lingo_resource(graphSlug, resourceId),
        {
            method: "DELETE",
            headers: { "X-CSRFTOKEN": getToken() },
        },
    );
    if (!response.ok) {
        const parsed = await response.json();
        throw new Error(parsed.message || response.statusText);
    } else {
        return true;
    }
};

export const deleteConcept = async (
    conceptId: string,
    strategy?: string,
): Promise<void> => {
    const url = generateArchesURL("arches_lingo:api-concept-delete", {
        pk: conceptId,
    });
    const fullUrl = strategy ? `${url}?strategy=${strategy}` : url;
    const response = await fetch(fullUrl, {
        method: "DELETE",
        headers: { "X-CSRFTOKEN": getToken() },
    });
    if (!response.ok) {
        const parsed = await response.json();
        throw new Error(parsed.message || response.statusText);
    }
};

export const retireConcept = async (
    conceptId: string,
    strategy?: string,
): Promise<void> => {
    const url = generateArchesURL("arches_lingo:api-concept-retire", {
        pk: conceptId,
    });
    const fullUrl = strategy ? `${url}?strategy=${strategy}` : url;
    const response = await fetch(fullUrl, {
        method: "POST",
        headers: { "X-CSRFTOKEN": getToken() },
    });
    if (!response.ok) {
        const parsed = await response.json();
        throw new Error(parsed.message || response.statusText);
    }
};

export const mergeConcepts = async (
    survivorConceptId: string,
    payload: MergeRequestPayload,
): Promise<ConceptMergeResult> => {
    const response = await fetch(
        generateArchesURL("arches_lingo:api-concept-merge", {
            pk: survivorConceptId,
        }),
        {
            method: "POST",
            headers: {
                "X-CSRFTOKEN": getToken(),
                "Content-Type": "application/json",
            },
            body: JSON.stringify(payload),
        },
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchConceptMergePreview = async (
    survivorConceptId: string,
    absorbedConceptId: string,
): Promise<ConceptMergePreview> => {
    const response = await fetch(
        generateArchesURL("arches_lingo:api-concept-merge-preview", {
            pk: survivorConceptId,
            absorbed_pk: absorbedConceptId,
        }),
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchConceptMergeHistory = async (
    conceptId: string,
): Promise<ConceptMergeHistoryEntry[]> => {
    const response = await fetch(
        generateArchesURL("arches_lingo:api-concept-merge-history", {
            pk: conceptId,
        }),
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed.merges;
};

export const unretireConcept = async (
    conceptId: string,
    cascade: boolean,
): Promise<void> => {
    const url = generateArchesURL("arches_lingo:api-concept-unretire", {
        pk: conceptId,
    });
    const fullUrl = cascade ? `${url}?cascade=true` : url;
    const response = await fetch(fullUrl, {
        method: "POST",
        headers: { "X-CSRFTOKEN": getToken() },
    });
    if (!response.ok) {
        const parsed = await response.json();
        throw new Error(parsed.message || response.statusText);
    }
};

export const unretireSchemeConcepts = async (
    schemeId: string,
): Promise<void> => {
    const url = generateArchesURL("arches_lingo:api-scheme-unretire-concepts", {
        pk: schemeId,
    });
    const response = await fetch(url, {
        method: "POST",
        headers: { "X-CSRFTOKEN": getToken() },
    });
    if (!response.ok) {
        const parsed = await response.json();
        throw new Error(parsed.message || response.statusText);
    }
};

export const lockScheme = async (schemeId: string): Promise<void> => {
    const url = generateArchesURL("arches_lingo:api-scheme-lock", {
        pk: schemeId,
    });
    const response = await fetch(url, {
        method: "POST",
        headers: { "X-CSRFTOKEN": getToken() },
    });
    if (!response.ok) {
        const parsed = await response.json();
        throw new Error(parsed.message || response.statusText);
    }
};

export const unlockScheme = async (schemeId: string): Promise<void> => {
    const url = generateArchesURL("arches_lingo:api-scheme-unlock", {
        pk: schemeId,
    });
    const response = await fetch(url, {
        method: "POST",
        headers: { "X-CSRFTOKEN": getToken() },
    });
    if (!response.ok) {
        const parsed = await response.json();
        throw new Error(parsed.message || response.statusText);
    }
};

export const fetchResourceReferenceCount = async (
    resourceId: string,
): Promise<number> => {
    const url = generateArchesURL(
        "arches_lingo:api-lingo-resource-reference-count",
        { resourceid: resourceId },
    );
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed.count;
};

export const upsertLingoTile = async (
    graphSlug: string,
    nodegroupAlias: string,
    tileData: TileData,
) => {
    const url = tileData.tileid
        ? arches.urls.api_lingo_tile
        : arches.urls.api_lingo_tiles;
    const response = await fetch(
        url(graphSlug, nodegroupAlias, tileData.tileid),
        {
            method: tileData.tileid ? "PATCH" : "POST",
            headers: {
                "X-CSRFTOKEN": getToken(),
                "Content-Type": "application/json",
            },
            body: JSON.stringify(tileData),
        },
    );

    const parsed = await response.json();
    if (!response.ok) {
        let node_validations;
        if (parsed.aliased_data) {
            const msgs = parsed.aliased_data[nodegroupAlias];
            if (msgs.length) {
                node_validations = msgs.join("; ");
            }
        }
        throw new Error(
            node_validations ||
                parsed.non_field_errors ||
                parsed.message ||
                response.statusText,
        );
    }
    return parsed;
};

export const deleteLingoTile = async (
    graphSlug: string,
    nodegroupAlias: string,
    tileId: string,
) => {
    const response = await fetch(
        arches.urls.api_lingo_tile(graphSlug, nodegroupAlias, tileId),
        {
            method: "DELETE",
            headers: { "X-CSRFTOKEN": getToken() },
        },
    );

    if (!response.ok) {
        const parsed = await response.json();
        throw new Error(parsed.message || response.statusText);
    } else {
        return true;
    }
};

export const createLingoResourceFromForm = async (
    newResource: FormData,
    graphSlug: string,
) => {
    const headers = {
        "X-CSRFTOKEN": getToken(),
    };

    const response = await fetch(arches.urls.api_lingo_resources(graphSlug), {
        method: "POST",
        headers: headers,
        body: newResource,
    });

    const parsed = await response.json();
    if (!response.ok)
        throw new Error(
            parsed.message || parsed.content || response.statusText,
        );
    return parsed;
};

export const createLingoResource = async (
    newResource: SchemeInstance | ConceptInstance | DigitalObjectInstance,
    graphSlug: string,
) => {
    type headerType = {
        "X-CSRFTOKEN": string;
        "Content-Type"?: string;
    };
    const headers: headerType = {
        "X-CSRFTOKEN": getToken(),
    };

    headers["Content-Type"] = "application/json";

    const response = await fetch(arches.urls.api_lingo_resources(graphSlug), {
        method: "POST",
        headers: headers,
        body: JSON.stringify(newResource),
    });

    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchSearchResults = async (
    searchTerm: string,
    items: number,
    page: number,
    orderMode: string = "unsorted",
) => {
    const params = new URLSearchParams({
        term: searchTerm,
        items: items.toString(),
        page: page.toString(),
        order: orderMode,
    });

    const url = `${arches.urls.api_search}?${params.toString()}`;
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchConceptResources = async (
    searchTerm: string,
    items: number,
    page: number,
    schemeResource: string = "",
    exclude: string[] = [],
    conceptIds: string[] = [],
) => {
    const params = new URLSearchParams({
        term: searchTerm,
        scheme: schemeResource,
        exclude: exclude?.join(","),
        items: items.toString(),
        page: page.toString(),
        concepts: conceptIds.join(","),
    });

    const url = `${generateArchesURL("arches_lingo:api-lingo-concept-resources")}?${params.toString()}`;
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchConceptResource = async (conceptId: string) => {
    const parsed = await fetchConceptResources("", 1, 1, undefined, undefined, [
        conceptId,
    ]);
    return parsed.data[0];
};

export const fetchSchemeResource = async (schemeId: string) => {
    const url = generateArchesURL("arches_lingo:api-lingo-scheme", {
        pk: schemeId,
    });
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchSchemeTopConcepts = async (
    schemeId: string,
): Promise<Scheme> => {
    const baseUrl = generateArchesURL("arches_lingo:api-lingo-scheme", {
        pk: schemeId,
    });
    const url = `${baseUrl}?include_top_concepts=true`;
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchSchemeLabelCounts = async (schemeId: string) => {
    const url = generateArchesURL(
        "arches_lingo:api-lingo-scheme-label-counts",
        {
            pk: schemeId,
        },
    );
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchSchemeDeletionConceptCount = async (
    schemeId: string,
): Promise<number> => {
    const url = generateArchesURL("arches_lingo:api-lingo-scheme-delete", {
        pk: schemeId,
    });
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed.concept_count;
};

export const deleteScheme = async (schemeId: string): Promise<void> => {
    const url = generateArchesURL("arches_lingo:api-lingo-scheme-delete", {
        pk: schemeId,
    });
    const response = await fetch(url, {
        method: "DELETE",
        headers: { "X-CSRFTOKEN": getToken() },
    });
    if (!response.ok) {
        const parsed = await response.json();
        throw new Error(parsed.message || response.statusText);
    }
};

export const fetchConceptRelationships = async (conceptId: string) => {
    const params = new URLSearchParams({
        concept: conceptId,
    });

    const url = `${generateArchesURL("arches_lingo:api-lingo-concept-relationships")}?${params.toString()}`;
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchLanguages = async () => {
    const url = generateArchesURL("arches:language");
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed.languages as Language[];
};

export const fetchI18nData = async (languageCode?: string) => {
    const url = generateArchesURL("arches:get_frontend_i18n_data");
    const headers: Record<string, string> = {};
    if (languageCode) {
        headers["Accept-Language"] = languageCode;
    }
    const response = await fetch(url, { headers });
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed as {
        enabled_languages: Record<string, string>;
        translations: Record<string, Record<string, string | string[]>>;
        language: string;
    };
};

export const fetchConcepts = async () => {
    const response = await fetch(arches.urls.api_concepts);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchConceptChildren = async (conceptId: string) => {
    const response = await fetch(arches.urls.api_concept_children(conceptId));
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed.children;
};

export const fetchConceptAncestorPaths = async (conceptId: string) => {
    const url = generateArchesURL("arches_lingo:api-concept-ancestors", {
        concept_id: conceptId,
    });
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed.paths;
};

export const fetchLifecycleStates = async (): Promise<LifecycleState[]> => {
    const response = await fetch(
        generateArchesURL("arches_lingo:api-lingo-lifecycle-states"),
    );
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchControlledListOptions = async (controlledListId: string) => {
    const response = await fetch(arches.urls.controlled_list(controlledListId));
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const importThesaurus = async (file: File, overwriteOption: string) => {
    const formData = new FormData();
    formData.append("action", "start");
    formData.append("mode", "ui");
    // moduleId normally fetched in context of BDM, but needed to get throough ETLManagerView POST
    const lingoImporterModuleId = "11cad3ca-e155-44b1-9910-c50b3def47f6";
    formData.append("module", lingoImporterModuleId);

    // Mimic Bulk Data Manager behavior - 'Start' request initializes new load event
    const startResponse = await fetch(arches.urls.etl_manager, {
        method: "POST",
        headers: { "X-CSRFTOKEN": getToken() },
        body: formData,
    });

    if (startResponse.ok) {
        const parsed = await startResponse.json();
        const loadId = parsed.result.load_id;
        formData.append("load_id", loadId);
        formData.append("overwrite_option", overwriteOption);
        formData.append("file", file);
        formData.set("action", "write");
        // Subsequent 'Write' request to actually upload the file and start the import
        const response = await fetch(arches.urls.etl_manager, {
            method: "POST",
            headers: { "X-CSRFTOKEN": getToken() },
            body: formData,
        });

        try {
            const parsed = await response.json();
            if (response.ok) {
                return parsed;
            }
            throw new Error(parsed.message);
        } catch (error) {
            throw new Error((error as Error).message || response.statusText, {
                cause: error,
            });
        }
    }
};

export const fetchDereferencedResource = async (
    resourceType: "concept" | "scheme",
    resourceInstanceId: string,
    format: string,
): Promise<Blob | null> => {
    const urlName =
        resourceType === "concept"
            ? "arches_lingo:concept"
            : "arches_lingo:scheme";

    const path = generateArchesURL(urlName, { id: resourceInstanceId });
    const response = await fetch(`${path}?format=${format}`);

    if (response.status === 404) return null;
    if (!response.ok) throw new Error(response.statusText);
    return await response.blob();
};

export const exportThesaurus = async (
    scope: ThesaurusExportScope,
    format: string,
    fileName?: string,
): Promise<ThesaurusExportResponse> => {
    const formData = new FormData();
    if ("scheme_id" in scope) {
        formData.append("resourceid", scope.scheme_id);
    } else if ("concept_id" in scope) {
        formData.append("resourceid", scope.concept_id);
    } else if ("concept_set_id" in scope) {
        formData.append("concept_set_id", String(scope.concept_set_id));
    } else {
        formData.append("query", JSON.stringify(scope.query));
    }
    formData.append("format", format);
    if (fileName) {
        formData.append("filename", fileName);
    }
    const response = await fetch(
        generateArchesURL("arches_lingo:api-lingo-export"),
        {
            method: "POST",
            headers: { "X-CSRFTOKEN": getToken() },
            body: formData,
        },
    );
    try {
        const parsed = await response.json();
        if (response.ok) {
            return parsed;
        }
        throw new Error(parsed.message || parsed.data?.message);
    } catch (error) {
        throw new Error((error as Error).message || response.statusText, {
            cause: error,
        });
    }
};

export const fetchUserNotifications = async (
    items: number,
    page: number,
    unreadOnly: boolean,
) => {
    const params = new URLSearchParams({
        items: items.toString(),
        page: page.toString(),
    });
    if (unreadOnly) {
        params.append("unread_only", unreadOnly.toString());
    }
    const url = `${arches.urls.get_notifications}?${params.toString()}`;
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const dismissNotifications = async (notificationIds: string[]) => {
    const formData = new FormData();
    formData.append("dismissals", JSON.stringify(notificationIds));
    const url = arches.urls.dismiss_notifications;
    const response = await fetch(url, {
        method: "POST",
        headers: { "X-CSRFTOKEN": getToken() },
        body: formData,
    });
    if (!response.ok) throw new Error(await readErrorMessage(response));
    return response.json();
};

export const fetchResourceEditLog = async (
    resourceId: string,
): Promise<{ resourceid: string; edits: EditLogEntry[] }> => {
    const url = generateArchesURL("arches_lingo:api-lingo-edit-log", {
        resourceid: resourceId,
    });
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const revertResourceToTimestamp = async (
    resourceId: string,
    timestamp: string,
): Promise<{
    status: "ok" | "partial_success";
    message: string;
    errors?: string[];
}> => {
    const url = generateArchesURL("arches_lingo:api-lingo-edit-log", {
        resourceid: resourceId,
    });
    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFTOKEN": getToken(),
            "Content-Type": "application/json",
        },
        body: JSON.stringify({ timestamp }),
    });
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const getSearchExportFile = async (exportId: string) => {
    const params = new URLSearchParams({
        exportid: exportId,
    });
    const url = `${arches.urls.get_export_file}?${params.toString()}`;
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchResourceIdentifiers = async (resourceId: string) => {
    const url = generateArchesURL("arches:api-resource-identifiers", {
        resourceid: resourceId,
    });

    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const upsertSchemeIdentifier = async (
    schemeResourceInstanceId: string,
    identifier: string,
) => {
    const url = generateArchesURL("arches_lingo:api-scheme-identifier", {
        scheme_resource_instance_id: schemeResourceInstanceId,
    });
    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFTOKEN": getToken(),
            "Content-Type": "application/json",
        },
        body: JSON.stringify({ identifier }),
    });
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchConceptIdentifierCounter = async (
    schemeResourceInstanceId: string,
) => {
    const url = generateArchesURL(
        "arches_lingo:api-concept-identifier-counter",
        {
            scheme_resource_instance_id: schemeResourceInstanceId,
        },
    );

    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const createConceptIdentifierCounter = async (
    schemeResourceInstanceId: string,
    startNumber: number = 1,
) => {
    const url = generateArchesURL(
        "arches_lingo:api-concept-identifier-counter",
        {
            scheme_resource_instance_id: schemeResourceInstanceId,
        },
    );

    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFTOKEN": getToken(),
            "Content-Type": "application/json",
        },
        body: JSON.stringify({
            start_number: startNumber,
        }),
    });

    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchResourceInstanceLifecycleStates = async () => {
    const resourceInstanceLifecycleStateUrl = generateArchesURL(
        "arches:api_resource_instance_lifecycle_states",
    );

    const response = await fetch(resourceInstanceLifecycleStateUrl);
    const parsedResponseBody = await response.json();
    if (!response.ok) {
        throw new Error(parsedResponseBody.message || response.statusText);
    }
    return parsedResponseBody;
};

export const fetchResourceInstanceLifecycleState = async (
    resourceId: string,
) => {
    const resourceInstanceLifecycleStateUrl = generateArchesURL(
        "arches:api_resource_instance_lifecycle_state",
        {
            resourceid: resourceId,
        },
    );

    const response = await fetch(resourceInstanceLifecycleStateUrl);
    const parsedResponseBody = await response.json();
    if (!response.ok) {
        throw new Error(parsedResponseBody.message || response.statusText);
    }
    return parsedResponseBody;
};

export const updateResourceInstanceLifecycleState = async (
    resourceId: string,
    resourceInstanceLifecycleStateId: string,
) => {
    const resourceInstanceLifecycleStateUrl = generateArchesURL(
        "arches:api_resource_instance_lifecycle_state",
        {
            resourceid: resourceId,
        },
    );

    const response = await fetch(resourceInstanceLifecycleStateUrl, {
        method: "POST",
        headers: {
            "X-CSRFTOKEN": getToken(),
            "Content-Type": "application/json",
        },
        body: JSON.stringify(resourceInstanceLifecycleStateId),
    });

    const parsedResponseBody = await response.json();
    if (!response.ok) {
        throw new Error(parsedResponseBody.message || response.statusText);
    }
    return parsedResponseBody;
};

export const resolveSchemeIdentifier = async (
    schemeIdentifier: string,
): Promise<{ resourceinstanceid: string } | null> => {
    const url = generateArchesURL("arches_lingo:api-lingo-scheme-resolve", {
        scheme_identifier: schemeIdentifier,
    });

    const response = await fetch(url);
    if (response.status === 404) return null;
    const parsedResponseBody = await response.json();
    if (!response.ok) {
        throw new Error(parsedResponseBody.message || response.statusText);
    }
    return parsedResponseBody;
};

export const resolveConceptIdentifier = async (
    schemeIdentifier: string,
    conceptIdentifier: string,
): Promise<{ resourceinstanceid: string } | null> => {
    const url = generateArchesURL("arches_lingo:api-lingo-concept-resolve", {
        scheme_identifier: schemeIdentifier,
        concept_identifier: conceptIdentifier,
    });

    const response = await fetch(url);
    if (response.status === 404) return null;
    const parsedResponseBody = await response.json();
    if (!response.ok) {
        throw new Error(parsedResponseBody.message || response.statusText);
    }
    return parsedResponseBody;
};

export const resolveConceptURI = async (
    uri: string,
): Promise<{ resourceinstanceid: string } | null> => {
    const url = generateArchesURL("arches_lingo:api-lingo-concept-uri-resolve");
    const response = await fetch(`${url}?uri=${encodeURIComponent(uri)}`);
    if (response.status === 404) return null;
    const parsedResponseBody = await response.json();
    if (!response.ok) {
        throw new Error(parsedResponseBody.message || response.statusText);
    }
    return parsedResponseBody;
};

export const fetchSchemeURITemplate = async (
    schemeResourceInstanceId: string,
) => {
    const url = generateArchesURL("arches_lingo:api-scheme-url-template", {
        scheme_resource_instance_id: schemeResourceInstanceId,
    });

    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const upsertSchemeURITemplate = async (
    schemeResourceInstanceId: string,
    urlTemplate: string,
) => {
    const url = generateArchesURL("arches_lingo:api-scheme-url-template", {
        scheme_resource_instance_id: schemeResourceInstanceId,
    });

    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFTOKEN": getToken(),
            "Content-Type": "application/json",
        },
        body: JSON.stringify({
            url_template: urlTemplate,
        }),
    });

    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchSchemeAttribution = async (
    schemeResourceInstanceId: string,
) => {
    const url = generateArchesURL("arches_lingo:api-scheme-attribution", {
        scheme_resource_instance_id: schemeResourceInstanceId,
    });

    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const upsertSchemeAttribution = async (
    schemeResourceInstanceId: string,
    attribution: string,
) => {
    const url = generateArchesURL("arches_lingo:api-scheme-attribution", {
        scheme_resource_instance_id: schemeResourceInstanceId,
    });

    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFTOKEN": getToken(),
            "Content-Type": "application/json",
        },
        body: JSON.stringify({ attribution }),
    });

    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const executeAdvancedSearch = async (
    query: AdvancedSearchQuery,
    page: number = 1,
    items: number = 25,
): Promise<AdvancedSearchResponse> => {
    const url = generateArchesURL("arches_lingo:api-advanced-search");
    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFTOKEN": getToken(),
            "Content-Type": "application/json",
        },
        body: JSON.stringify({ query, page, items }),
    });
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchAdvancedSearchOptions =
    async (): Promise<AdvancedSearchOptions> => {
        const url = generateArchesURL(
            "arches_lingo:api-advanced-search-options",
        );
        const response = await fetch(url);
        const parsed = await response.json();
        if (!response.ok)
            throw new Error(parsed.message || response.statusText);
        return parsed;
    };

export const fetchSavedSearches = async (): Promise<{
    data: SavedSearchItem[];
}> => {
    const url = generateArchesURL("arches_lingo:api-saved-searches");
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const createSavedSearch = async (
    name: string,
    query: AdvancedSearchQuery,
): Promise<SavedSearchItem> => {
    const url = generateArchesURL("arches_lingo:api-saved-searches");
    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFTOKEN": getToken(),
            "Content-Type": "application/json",
        },
        body: JSON.stringify({ name, query }),
    });
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const deleteSavedSearch = async (pk: number): Promise<void> => {
    const url = generateArchesURL("arches_lingo:api-saved-search-detail", {
        pk,
    });
    const response = await fetch(url, {
        method: "DELETE",
        headers: { "X-CSRFTOKEN": getToken() },
    });
    if (!response.ok) {
        const parsed = await response.json();
        throw new Error(parsed.message || response.statusText);
    }
};

export const fetchConceptSets = async (): Promise<{
    data: ConceptSetItem[];
}> => {
    const url = generateArchesURL("arches_lingo:api-concept-sets");
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const createConceptSet = async (
    name: string,
    description: string = "",
): Promise<ConceptSetItem> => {
    const url = generateArchesURL("arches_lingo:api-concept-sets");
    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFTOKEN": getToken(),
            "Content-Type": "application/json",
        },
        body: JSON.stringify({ name, description }),
    });
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchConceptSetDetail = async (
    pk: number,
): Promise<ConceptSetDetail> => {
    const url = generateArchesURL("arches_lingo:api-concept-set-detail", {
        pk,
    });
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const deleteConceptSet = async (pk: number): Promise<void> => {
    const url = generateArchesURL("arches_lingo:api-concept-set-detail", {
        pk,
    });
    const response = await fetch(url, {
        method: "DELETE",
        headers: { "X-CSRFTOKEN": getToken() },
    });
    if (!response.ok) {
        const parsed = await response.json();
        throw new Error(parsed.message || response.statusText);
    }
};

export const addToConceptSet = async (
    pk: number,
    conceptIds: string[],
): Promise<{ added: number; member_count: number }> => {
    const url = generateArchesURL("arches_lingo:api-concept-set-members", {
        pk,
    });
    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFTOKEN": getToken(),
            "Content-Type": "application/json",
        },
        body: JSON.stringify({ concept_ids: conceptIds }),
    });
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const removeFromConceptSet = async (
    pk: number,
    conceptIds: string[],
): Promise<{ member_count: number }> => {
    const url = generateArchesURL("arches_lingo:api-concept-set-members", {
        pk,
    });
    const response = await fetch(url, {
        method: "DELETE",
        headers: {
            "X-CSRFTOKEN": getToken(),
            "Content-Type": "application/json",
        },
        body: JSON.stringify({ concept_ids: conceptIds }),
    });
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchDashboardStats = async (
    schemes?: string[],
    activityDays?: number,
): Promise<DashboardStats> => {
    const params = new URLSearchParams();
    if (schemes) {
        for (const scheme of schemes) {
            params.append("scheme", scheme);
        }
    }
    if (activityDays !== undefined) {
        params.append("days", String(activityDays));
    }
    const url = `${generateArchesURL("arches_lingo:api-lingo-dashboard")}?${params.toString()}`;
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchMissingTranslations = async (
    language: string,
    schemes?: string[],
    page = 1,
    items = 25,
): Promise<MissingTranslationsResponse> => {
    const params = new URLSearchParams({
        language,
        page: page.toString(),
        items: items.toString(),
    });
    if (schemes) {
        for (const scheme of schemes) {
            params.append("scheme", scheme);
        }
    }
    const url = `${generateArchesURL("arches_lingo:api-lingo-missing-translations")}?${params.toString()}`;
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchConceptMatchRuns = async (): Promise<{
    data: ConceptMatchRun[];
}> => {
    const url = generateArchesURL("arches_lingo:api-concept-match-runs");
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

// Null when the run is gone, since deleting is how a run is cancelled.
export const fetchConceptMatchRun = async (
    runId: number,
): Promise<ConceptMatchRun | null> => {
    const url = generateArchesURL("arches_lingo:api-concept-match-run-detail", {
        pk: runId,
    });
    const response = await fetch(url);
    if (response.status === 404) return null;
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const createConceptMatchRun = async (
    request: ConceptMatchRunRequest,
): Promise<ConceptMatchRun> => {
    const url = generateArchesURL("arches_lingo:api-concept-match-runs");
    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFTOKEN": getToken(),
            "Content-Type": "application/json",
        },
        body: JSON.stringify(request),
    });
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const deleteConceptMatchRun = async (
    runId: number,
): Promise<{ deleted: boolean }> => {
    const url = generateArchesURL("arches_lingo:api-concept-match-run-detail", {
        pk: runId,
    });
    const response = await fetch(url, {
        method: "DELETE",
        headers: { "X-CSRFTOKEN": getToken() },
    });
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const fetchConceptMatchCandidates = async (
    runId: number,
    status: ConceptMatchCandidateStatus,
    pageNumber: number,
    itemsPerPage: number,
    search: string,
): Promise<ConceptMatchCandidatePage> => {
    const parameters = new URLSearchParams({
        status,
        page: String(pageNumber),
        items: String(itemsPerPage),
    });
    if (search) {
        parameters.set("search", search);
    }
    const url = `${generateArchesURL(
        "arches_lingo:api-concept-match-candidates",
        {
            pk: runId,
        },
    )}?${parameters.toString()}`;
    const response = await fetch(url);
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const updateConceptMatchCandidates = async (
    runId: number,
    candidateIds: number[],
    status: ConceptMatchCandidateStatus,
): Promise<ConceptMatchStatusChange> => {
    const url = generateArchesURL("arches_lingo:api-concept-match-candidates", {
        pk: runId,
    });
    const response = await fetch(url, {
        method: "PATCH",
        headers: {
            "X-CSRFTOKEN": getToken(),
            "Content-Type": "application/json",
        },
        body: JSON.stringify({ candidate_ids: candidateIds, status }),
    });
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const updateAllConceptMatchCandidates = async (
    runId: number,
    status: ConceptMatchCandidateStatus,
    search: string,
): Promise<ConceptMatchStatusChange> => {
    const url = generateArchesURL("arches_lingo:api-concept-match-candidates", {
        pk: runId,
    });
    const response = await fetch(url, {
        method: "PATCH",
        headers: {
            "X-CSRFTOKEN": getToken(),
            "Content-Type": "application/json",
        },
        body: JSON.stringify({ all: true, status, search }),
    });
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

export const linkConceptMatchCandidates = async (
    runId: number,
    candidateIds: number[],
    matchType: ConceptMatchLinkType,
): Promise<ConceptMatchLinkResult> => {
    const url = generateArchesURL("arches_lingo:api-concept-match-link", {
        pk: runId,
    });
    const response = await fetch(url, {
        method: "POST",
        headers: {
            "X-CSRFTOKEN": getToken(),
            "Content-Type": "application/json",
        },
        body: JSON.stringify({
            candidate_ids: candidateIds,
            match_type: matchType,
        }),
    });
    const parsed = await response.json();
    if (!response.ok) throw new Error(parsed.message || response.statusText);
    return parsed;
};

// A proxy or server error page may not be JSON, e.g. an nginx 413 for an
// upload over its body size limit.
async function readErrorMessage(response: Response): Promise<string> {
    try {
        const parsed = await response.json();
        return parsed.message || response.statusText;
    } catch {
        return response.statusText;
    }
}

export const downloadReconciliationWorksheet = async (
    scope: ReconciliationWorksheetScope,
    language: string,
): Promise<Blob> => {
    const response = await fetch(
        generateArchesURL("arches_lingo:api-lingo-reconciliation-worksheet"),
        {
            method: "POST",
            headers: {
                "X-CSRFTOKEN": getToken(),
                "Content-Type": "application/json",
            },
            body: JSON.stringify({ scope, language }),
        },
    );
    if (!response.ok) throw new Error(await readErrorMessage(response));
    return response.blob();
};

export const previewMatchLinkImport = async (
    file: File,
    schemeId?: string,
): Promise<MatchLinkImportPreview> => {
    const formData = new FormData();
    formData.append("file", file);
    if (schemeId) formData.append("scheme_id", schemeId);
    const response = await fetch(
        generateArchesURL("arches_lingo:api-lingo-match-link-import-preview"),
        {
            method: "POST",
            headers: { "X-CSRFTOKEN": getToken() },
            body: formData,
        },
    );
    if (!response.ok) throw new Error(await readErrorMessage(response));
    return response.json();
};

export const startMatchLinkImport = async (
    importId: number,
): Promise<MatchLinkImportRecord> => {
    const response = await fetch(
        generateArchesURL("arches_lingo:api-lingo-match-link-import-apply", {
            pk: importId,
        }),
        {
            method: "POST",
            headers: { "X-CSRFTOKEN": getToken() },
        },
    );
    if (!response.ok) throw new Error(await readErrorMessage(response));
    return response.json();
};

export const fetchMatchLinkImport = async (
    importId: number,
): Promise<MatchLinkImportRecord> => {
    const response = await fetch(
        generateArchesURL("arches_lingo:api-lingo-match-link-import", {
            pk: importId,
        }),
    );
    if (!response.ok) throw new Error(await readErrorMessage(response));
    return response.json();
};

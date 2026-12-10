<script setup lang="ts">
import {
    computed,
    nextTick,
    onMounted,
    onUnmounted,
    ref,
    useTemplateRef,
    watch,
} from "vue";
import { useGettext } from "vue3-gettext";

import Button from "openvue/button";
import type { VirtualScrollerLazyEvent } from "openvue/virtualscroller";

import NotificationsPanel from "@/arches_lingo/components/header/PageHeader/components/NotificationsInteraction/components/NotificationsPanel.vue";
import { fetchUserNotifications } from "@/arches_lingo/api.ts";
import { useAnnouncer } from "@/arches_lingo/composables/useAnnouncer.ts";
import type { ComponentPublicInstance } from "vue";
import type { Notification, PaginatorDetails } from "@/arches_lingo/types.ts";
import { SEARCH_RESULTS_PER_PAGE } from "@/arches_lingo/constants.ts";

const { $gettext, $ngettext } = useGettext();
const { announce } = useAnnouncer();

const shouldShowNotificationsPanel = ref(false);
const notificationsButton = useTemplateRef<ComponentPublicInstance>(
    "notificationsButton",
);
const notifications = ref<Notification[]>([]);
const isLoading = ref(false);
const fetchError = ref<unknown>();
const showUnreadOnly = ref(true);
const currentPageNumber = ref(1);
const pageDetails = ref<PaginatorDetails | null>(null);
const resultsPerPage = ref(SEARCH_RESULTS_PER_PAGE);
const pollInterval = ref<ReturnType<typeof setInterval> | null>(null);
const POLLING_TIME_INTERVAL = 60000; // 1 minute

const hasUnreadNotifications = computed(() =>
    notifications.value.some((notif) => !notif.isread),
);

function activateHierarchyOverlay() {
    shouldShowNotificationsPanel.value = true;
}

// OpenVue Drawer doesn't return focus to its trigger.
async function onNotificationsPanelAfterHide() {
    await nextTick();
    (notificationsButton.value?.$el as HTMLElement | undefined)?.focus();
}

async function loadNotifications(
    items: number,
    pageNumber: number,
    unreadOnly: boolean,
    { shouldAnnounceNew = false } = {},
) {
    isLoading.value = true;
    let parsed;
    try {
        parsed = await fetchUserNotifications(items, pageNumber, unreadOnly);
        fetchError.value = undefined;
    } catch (error) {
        // Polling retries on its own; the panel offers Retry meanwhile.
        fetchError.value = error;
        return false;
    } finally {
        isLoading.value = false;
    }
    let newUnreadCount = 0;
    parsed.notifications.forEach((newNotif: Notification) => {
        if (
            !notifications.value.some(
                (existingNotif) => existingNotif.id === newNotif.id,
            )
        ) {
            notifications.value.push(newNotif);
            if (!newNotif.isread) {
                newUnreadCount += 1;
            }
        }
    });
    if (shouldAnnounceNew && newUnreadCount) {
        announce(
            $ngettext(
                "%{count} new notification",
                "%{count} new notifications",
                newUnreadCount,
                { count: String(newUnreadCount) },
            ),
        );
    }
    notifications.value.sort(
        (first, second) =>
            new Date(second.created).getTime() -
            new Date(first.created).getTime(),
    );
    pageDetails.value = parsed.paginator;
    return true;
}

function loadAdditionalNotifications(event: VirtualScrollerLazyEvent) {
    if (
        pageDetails.value?.has_next &&
        pageDetails.value?.total_pages !== currentPageNumber.value &&
        event.last >= notifications.value.length - 1
    ) {
        if (pollInterval.value) {
            clearInterval(pollInterval.value);
        }
        const requestedPageNumber = (currentPageNumber.value += 1);
        loadNotifications(
            resultsPerPage.value,
            requestedPageNumber,
            showUnreadOnly.value,
        ).then((wasLoaded) => {
            if (!wasLoaded && currentPageNumber.value === requestedPageNumber) {
                currentPageNumber.value = requestedPageNumber - 1;
            }
        });
        startPolling();
    }
}

function retryFetchingNotifications() {
    resetNotifications();
    loadNotifications(resultsPerPage.value, 1, showUnreadOnly.value);
}

function resetNotifications() {
    pageDetails.value = null;
    notifications.value = [];
    currentPageNumber.value = 1;
}

function startPolling() {
    pollInterval.value = setInterval(() => {
        loadNotifications(resultsPerPage.value, 1, showUnreadOnly.value, {
            shouldAnnounceNew: true,
        });
    }, POLLING_TIME_INTERVAL);
}

function stopPolling() {
    if (pollInterval.value) {
        clearInterval(pollInterval.value);
        pollInterval.value = null;
    }
}

watch(showUnreadOnly, () => {
    resetNotifications();
    if (pollInterval.value) {
        clearInterval(pollInterval.value);
    }
    loadNotifications(
        resultsPerPage.value,
        1, // start from beginning if we're changing the unread filter
        showUnreadOnly.value,
    );
    startPolling();
});

onMounted(() => {
    resetNotifications();
    loadNotifications(resultsPerPage.value, 1, showUnreadOnly.value);
    startPolling();
});

onUnmounted(() => {
    stopPolling();
});
</script>

<template>
    <div>
        <div style="position: relative; display: inline-flex">
            <span
                v-if="hasUnreadNotifications"
                class="unread-notifications-badge"
                aria-hidden="true"
            ></span>
            <Button
                ref="notificationsButton"
                icon="pi pi-bell"
                variant="text"
                class="notifications-button"
                :label="$gettext('Notifications')"
                :aria-label="
                    hasUnreadNotifications
                        ? $gettext('Notifications (unread)')
                        : undefined
                "
                @click="activateHierarchyOverlay"
            />
        </div>
        <NotificationsPanel
            v-model:should-show-notifications-panel="
                shouldShowNotificationsPanel
            "
            v-model:notifications="notifications"
            v-model:show-unread-only="showUnreadOnly"
            :is-loading="isLoading"
            :fetch-error="fetchError"
            @retry="retryFetchingNotifications"
            @load-additional-notifications="loadAdditionalNotifications"
            @after-hide="onNotificationsPanelAfterHide"
        />
    </div>
</template>

<style scoped>
.notifications-button {
    color: inherit !important;
    height: 3rem;
    border-radius: 0;
    font-size: 0.875rem;
}

.notifications-button:hover {
    background: var(--p-lingo-navigation-bar-hover-background) !important;
}

.unread-notifications-badge {
    position: absolute;
    top: 0.65rem;
    left: 0.65rem;
    width: 0.55rem;
    height: 0.55rem;
    border-radius: 50%;
    background-color: var(--p-button-danger-background);
    box-shadow: 0 0 0 0.125rem var(--p-off-white);
    z-index: 2;
}
</style>

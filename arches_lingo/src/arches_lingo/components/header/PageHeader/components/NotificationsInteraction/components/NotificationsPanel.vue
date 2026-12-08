<script setup lang="ts">
import Button from "openvue/button";
import Drawer from "openvue/drawer";
import ProgressBar from "openvue/progressbar";
import ToggleSwitch from "openvue/toggleswitch";
import VirtualScroller, {
    type VirtualScrollerLazyEvent,
} from "openvue/virtualscroller";

import FetchErrorMessage from "@/arches_lingo/components/generic/FetchErrorMessage.vue";
import NotificationRow from "@/arches_lingo/components/header/PageHeader/components/NotificationsInteraction/components/NotificationRow.vue";
import { dismissNotifications } from "@/arches_lingo/api.ts";
import type { Notification } from "@/arches_lingo/types.ts";
import { SEARCH_RESULT_ITEM_SIZE } from "@/arches_lingo/constants.ts";
import { scaleWithRootFontSize } from "@/arches_lingo/utils.ts";

const { isLoading, fetchError = undefined } = defineProps<{
    isLoading: boolean;
    fetchError?: unknown;
}>();
const emit = defineEmits([
    "load-additional-notifications",
    "after-hide",
    "retry",
]);

const shouldShowNotificationsPanel = defineModel(
    "shouldShowNotificationsPanel",
    {
        type: Boolean,
        default: false,
    },
);
const notifications = defineModel<Notification[]>("notifications", {
    default: () => [],
});
const showUnreadOnly = defineModel("showUnreadOnly", {
    type: Boolean,
    default: true,
});

function loadAdditionalNotifications(event: VirtualScrollerLazyEvent) {
    emit("load-additional-notifications", event);
}

function dismissAllNotifications() {
    dismissNotifications(
        notifications.value.map((notification) => notification.id),
    );
    notifications.value = [];
}
</script>

<template>
    <Drawer
        v-model:visible="shouldShowNotificationsPanel"
        position="right"
        style="min-width: min(32rem, 100%)"
        :header="$gettext('Notifications')"
        :pt="{
            content: {
                style: {
                    padding: '0',
                    display: 'flex',
                    flexDirection: 'column',
                    fontFamily: 'var(--p-lingo-font-family)',
                    fontWeight: '400',
                },
            },
            header: {
                style: {
                    display: 'flex',
                    justifyContent: 'space-between',
                    backgroundColor: 'var(--p-header-toolbar-background)',
                    borderBottom:
                        '0.0625rem solid var(--p-header-toolbar-border)',
                    padding: '0.25rem 0.75rem',
                    fontFamily: 'var(--p-lingo-font-family)',
                    fontSize: 'var(--p-lingo-font-size-small)',
                },
            },
            footer: {
                style: {
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    borderTop: '0.0625rem solid var(--p-header-toolbar-border)',
                    backgroundColor: 'var(--p-header-toolbar-background)',
                    padding: '0.5rem 0.75rem',
                    fontFamily: 'var(--p-lingo-font-family)',
                },
            },
        }"
        @after-hide="emit('after-hide')"
    >
        <template #default>
            <div
                v-if="fetchError && !isLoading"
                class="notification-row"
            >
                <FetchErrorMessage
                    :summary="$gettext('Notifications could not be fetched.')"
                    :error="fetchError"
                    @retry="emit('retry')"
                />
            </div>
            <template v-else-if="notifications.length === 0 && !isLoading">
                <div class="notification-row">
                    <span>
                        {{
                            showUnreadOnly
                                ? $gettext("You have no new notifications")
                                : $gettext("You have no notifications")
                        }}
                    </span>
                </div>
            </template>
            <VirtualScroller
                :items="notifications"
                :item-size="scaleWithRootFontSize(SEARCH_RESULT_ITEM_SIZE)"
                style="height: 100%"
                lazy
                :num-tolerated-items="1"
                @lazy-load="loadAdditionalNotifications"
            >
                <template #item="{ item: notification }">
                    <div class="notification-row">
                        <NotificationRow
                            :notification="notification"
                            :show-unread-only="showUnreadOnly"
                        />
                    </div>
                </template>
            </VirtualScroller>
            <ProgressBar
                v-if="isLoading"
                mode="indeterminate"
                style="height: 0.5rem"
            />
        </template>

        <template #footer>
            <span style="display: flex; align-items: center; gap: 0.5rem">
                <ToggleSwitch
                    v-model="showUnreadOnly"
                    input-id="show-unread-only"
                    class="footer-btn"
                />
                <label for="show-unread-only">{{
                    $gettext("Show Unread Only")
                }}</label>
            </span>
            <Button
                :label="$gettext('Dismiss All')"
                :disabled="
                    notifications.length === 0 || showUnreadOnly === false
                "
                severity="danger"
                class="footer-btn"
                @click="dismissAllNotifications"
            />
        </template>
    </Drawer>
</template>

<style scoped>
.notification-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    border-bottom: 0.0625rem solid var(--p-header-toolbar-border);
    padding: 1rem;
}
.footer-btn {
    font-family: var(--p-lingo-font-family);
}
:deep(.p-progressbar .p-progressbar-value) {
    background: var(--p-primary-800);
}
</style>

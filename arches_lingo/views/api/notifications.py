import json

from django.core.paginator import Paginator

from arches.app.models.models import UserXNotification
from arches.app.utils.response import JSONResponse
from arches.app.views.notifications import NotificationView

from arches_lingo.permissions import is_authenticated_user
from arches_lingo.utils.anonymous_exports import get_anonymous_export_load_ids

DEFAULT_NOTIFICATIONS_PER_PAGE = 10


class LingoNotificationView(NotificationView):
    """Core's notifications, limited for anonymous visitors to those about the
    exports they started. Core would show every visitor the notifications of
    the one user they all share, with links to each other's files."""

    def get(self, request):
        if not self.is_anonymous_visitor(request):
            return super().get(request)

        notifications = self.get_visitor_notifications(request)
        unread_notifications = notifications.filter(isread=False)
        unread_only = request.GET.get("unread_only", "").lower() == "true"
        listed_notifications = unread_notifications if unread_only else notifications

        response = {"success": True}
        if page_number := request.GET.get("page"):
            paginator = Paginator(
                listed_notifications,
                int(request.GET.get("items", DEFAULT_NOTIFICATIONS_PER_PAGE)),
            )
            page = paginator.page(int(page_number))
            listed_notifications = page.object_list
            response["paginator"] = {
                "current_page": page.number,
                "total_pages": paginator.num_pages,
                "results_per_page": paginator.per_page,
                "has_next": page.has_next(),
                "total_notifications": notifications.count(),
                "unread_notifications": unread_notifications.count(),
            }
        response["notifications"] = [
            self.serialize_notification(notification)
            for notification in listed_notifications
        ]
        return JSONResponse(response)

    def post(self, request):
        if not self.is_anonymous_visitor(request):
            return super().post(request)

        dismissals = json.loads(request.POST.get("dismissals"))
        if isinstance(dismissals, str):
            dismissals = [dismissals]
        dismissed_count = (
            self.get_visitor_notifications(request)
            .filter(pk__in=dismissals)
            .update(isread=True)
        )
        return JSONResponse({"status": "success", "response": dismissed_count})

    @staticmethod
    def is_anonymous_visitor(request):
        # Core answers a request with no user at all with a 401.
        return request.user.is_authenticated and not is_authenticated_user(request.user)

    @staticmethod
    def get_visitor_notifications(request):
        return (
            UserXNotification.objects.filter(
                recipient=request.user,
                notif__context__loadid__in=get_anonymous_export_load_ids(
                    request.session
                ),
            )
            .select_related("notif")
            .order_by("-notif__created")
        )

    @staticmethod
    def serialize_notification(user_notification):
        """Return the fields core's view gives a notification with a context."""
        notification = user_notification.notif
        return {
            **user_notification.serialize(),
            "message": notification.message,
            "created": notification.created,
            "loaded_resources": notification.context.get("loaded_resources", []),
            "link": notification.context.get("link"),
            "files": notification.context.get("files", []),
        }

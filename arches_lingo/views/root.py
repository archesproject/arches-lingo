from django.shortcuts import render
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _
from django.views.decorators.csrf import ensure_csrf_cookie

from arches.app.utils.request import looks_like_api_call
from arches.app.views.base import BaseManagerView
from arches.app.views.main import custom_404


class LingoRootView(BaseManagerView):
    @method_decorator(ensure_csrf_cookie)
    def get(self, request, *args, **kwargs):
        context = self.get_context_data(main_script="views/root")
        context["page_title"] = _("Lingo")
        return render(request, "arches_lingo/root.htm", context)


def lingo_not_found(request, exception=None):
    """Serves the app for a page that does not exist, so that its own
    not-found page renders, with a 404 status."""
    # Static files are served without middleware, so they have no user.
    if (
        request.method != "GET"
        or looks_like_api_call(request)
        or not hasattr(request, "user")
    ):
        return custom_404(request, exception)
    response = LingoRootView.as_view()(request)
    response.status_code = 404
    return response

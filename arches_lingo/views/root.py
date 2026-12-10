from django.http import Http404, HttpResponsePermanentRedirect
from django.shortcuts import render
from django.utils.decorators import method_decorator
from django.utils.translation import gettext_lazy as _
from django.views.decorators.csrf import ensure_csrf_cookie

from arches.app.views.base import BaseManagerView

from arches_lingo.utils.spa_fallback import get_slash_appended_path


class LingoRootView(BaseManagerView):
    @method_decorator(ensure_csrf_cookie)
    def get(self, request, *args, **kwargs):
        context = self.get_context_data(main_script="views/root")
        context["page_title"] = _("Lingo")
        return render(request, "arches_lingo/root.htm", context)


class LingoNotFoundView(LingoRootView):
    """Serves the app for a path nothing else matched, so that its own
    not-found page renders, with a 404 status."""

    def get(self, request, *args, **kwargs):
        slash_appended_path = get_slash_appended_path(request)
        if slash_appended_path:
            return HttpResponsePermanentRedirect(slash_appended_path)
        response = super().get(request, *args, **kwargs)
        response.status_code = 404
        return response

    def http_method_not_allowed(self, request, *args, **kwargs):
        raise Http404

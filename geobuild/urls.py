"""Root URL configuration for GeoBuild."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import HttpResponseForbidden
from django.urls import include, path, re_path


def _block_private_media(request, path=""):
    return HttpResponseForbidden("Protected document. Access via authorized dashboard view.")


urlpatterns = [
    path("django-admin/", admin.site.urls),
    # Block direct unauthenticated serving of agent ID proofs
    re_path(r"^media/id_proofs/(?P<path>.*)$", _block_private_media),
    path("", include("core.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

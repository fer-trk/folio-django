from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.conf import settings
from django.urls import include, path
from django.conf.urls.static import static
from django.views.generic import RedirectView

from libros.forms import LoginForm
from libros import views as libro_views

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", libro_views.inicio, name="inicio"),
    path("biblioteca/", include("libros.urls")),
    path(
        "libros/",
        RedirectView.as_view(pattern_name="lista_libros", permanent=False),
        name="libros_legacy",
    ),
    path(
        "accounts/login/",
        LoginView.as_view(template_name="registration/login.html", authentication_form=LoginForm),
        name="login",
    ),
    path("accounts/logout/", LogoutView.as_view(), name="logout"),
    path("accounts/signup/", libro_views.registro, name="registro"),
    path(
        "media/covers/<int:owner_id>/<str:filename>",
        libro_views.cover_image,
        name="cover_image",
    ),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

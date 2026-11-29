from django.urls import path
from rest_framework.routers import SimpleRouter

from .token_views import HeaderTokenRefreshView
from .views import UserViewSet

router = SimpleRouter(trailing_slash=False)
router.register("users", UserViewSet, basename="users")

urlpatterns = [
    path("token/refresh", HeaderTokenRefreshView.as_view(), name="token-refresh"),
    *router.urls,
]

from rest_framework.routers import SimpleRouter

from .views import CategoryViewSet, PostViewSet, TagViewSet

router = SimpleRouter(trailing_slash=False)
router.register("categories", CategoryViewSet, basename="categories")
router.register("tags", TagViewSet, basename="tags")
router.register("posts", PostViewSet, basename="posts")

urlpatterns = router.urls

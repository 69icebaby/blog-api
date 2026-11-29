from django.core.cache import cache
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils.text import slugify
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from .models import Category, Post, Tag
from .permissions import PostPermission
from .serializers import (
    CategorySerializer,
    CommentSerializer,
    PostDetailSerializer,
    PostListSerializer,
    PostWriteSerializer,
    TagSerializer,
)

CACHE_TIMEOUT_SECONDS = 10 * 60
CATEGORIES_CACHE_KEY = "categories"
TAGS_CACHE_KEY = "tags"
POSTS_PAGE_SIZE = 10
POST_SLUG_MAX_LENGTH = 50
POST_SLUG_FALLBACK = "post"
FIRST_POST_SLUG_SUFFIX = 2
POST_SLUG_SUFFIX_STEP = 1


class BlogListPagination(PageNumberPagination):
    page_size = POSTS_PAGE_SIZE


class CachedListViewSet(viewsets.ViewSet):
    permission_classes = (AllowAny,)
    queryset = None
    serializer_class = None
    cache_key = ""

    def list(self, request):
        data = cache.get(self.cache_key)
        if data is None:
            serialized_data = self.serializer_class(
                self.queryset.order_by("name"), many=True
            ).data
            data = [dict(item) for item in serialized_data]
            cache.set(self.cache_key, data, CACHE_TIMEOUT_SECONDS)
        return Response(data)


class CategoryViewSet(CachedListViewSet):
    queryset = Category.objects.all()
    serializer_class = CategorySerializer
    cache_key = CATEGORIES_CACHE_KEY


class TagViewSet(CachedListViewSet):
    queryset = Tag.objects.all()
    serializer_class = TagSerializer
    cache_key = TAGS_CACHE_KEY


class PostViewSet(viewsets.ViewSet):
    permission_classes = (PostPermission,)
    lookup_value_regex = r"\d+"

    def get_permissions(self):
        if self.action in {"list", "retrieve"}:
            return [AllowAny()]
        if self.action == "comments" and self.request.method == "GET":
            return [AllowAny()]
        if self.action == "comments":
            return [IsAuthenticated()]
        return [permission() for permission in self.permission_classes]

    def _posts(self):
        return (
            Post.objects.select_related("author", "category")
            .prefetch_related("tags")
            .annotate(
                comments_count=Count(
                    "comments",
                    filter=Q(comments__post__status=Post.Status.PUBLISHED),
                    distinct=True,
                )
            )
        )

    def _get_post(self, pk, *, published_only=False):
        queryset = self._posts()
        if published_only:
            queryset = queryset.filter(status=Post.Status.PUBLISHED)
        return get_object_or_404(queryset, pk=pk)

    def _visible_detail_post(self, request, pk):
        queryset = self._posts().filter(
            Q(status=Post.Status.PUBLISHED) | Q(author=request.user)
            if request.user.is_authenticated
            else Q(status=Post.Status.PUBLISHED)
        )
        return get_object_or_404(queryset, pk=pk)

    def list(self, request):
        queryset = (
            self._posts()
            .filter(status=Post.Status.PUBLISHED)
            .order_by("-created_at", "-pk")
        )
        category_slug = request.query_params.get("category")
        if category_slug:
            queryset = queryset.filter(category__slug=category_slug)
        paginator = BlogListPagination()
        page = paginator.paginate_queryset(queryset, request, view=self)
        serializer = PostListSerializer(page, many=True)
        return paginator.get_paginated_response(serializer.data)

    def retrieve(self, request, pk=None):
        post = self._visible_detail_post(request, pk)
        self.check_object_permissions(request, post)
        return Response(PostDetailSerializer(post).data)

    def create(self, request):
        serializer = PostWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        post = serializer.save(
            author=request.user,
            slug=self._unique_slug(serializer.validated_data["title"]),
        )
        post = self._posts().get(pk=post.pk)
        return Response(PostDetailSerializer(post).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        post = self._get_post(pk)
        self.check_object_permissions(request, post)
        serializer = PostWriteSerializer(post, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        post = self._posts().get(pk=post.pk)
        return Response(PostDetailSerializer(post).data)

    def destroy(self, request, pk=None):
        post = self._get_post(pk)
        self.check_object_permissions(request, post)
        post.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    def _unique_slug(self, title):
        base_slug = (slugify(title) or POST_SLUG_FALLBACK)[:POST_SLUG_MAX_LENGTH]
        slug = base_slug
        suffix = FIRST_POST_SLUG_SUFFIX
        while Post.objects.filter(slug=slug).exists():
            suffix_text = f"-{suffix}"
            slug = (
                f"{base_slug[: POST_SLUG_MAX_LENGTH - len(suffix_text)]}{suffix_text}"
            )
            suffix += POST_SLUG_SUFFIX_STEP
        return slug

    @action(detail=True, methods=["get", "post"], url_path="comments")
    def comments(self, request, pk=None):
        post = self._get_post(pk, published_only=True)
        if request.method == "GET":
            comments = post.comments.select_related("author").order_by(
                "created_at", "pk"
            )
            return Response(CommentSerializer(comments, many=True).data)
        serializer = CommentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        comment = serializer.save(post=post, author=request.user)
        from .tasks import send_new_comment_email

        send_new_comment_email.delay(comment.id)
        return Response(
            CommentSerializer(comment).data,
            status=status.HTTP_201_CREATED,
        )

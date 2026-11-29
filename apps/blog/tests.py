from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APITestCase

from apps.auths.models import User

from .models import Category, Comment, Post, Tag
from .tasks import send_new_comment_email

BLOG_URL = "/api/blog/v1"
PASSWORD = "Orbit!Ridge2026"


@override_settings(
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
)
class BlogApiTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.author = User.objects.create_user(
            email="author@example.com",
            password=PASSWORD,
            first_name="Blog",
            last_name="Author",
        )
        self.reader = User.objects.create_user(
            email="reader@example.com",
            password=PASSWORD,
            first_name="Blog",
            last_name="Reader",
        )
        self.category = Category.objects.create(name="Django", slug="django")
        self.tag = Tag.objects.create(name="REST", slug="rest")

    def make_post(
        self, *, author=None, status=Post.Status.PUBLISHED, title="A blog post"
    ):
        post = Post.objects.create(
            author=author or self.author,
            title=title,
            slug=f"post-{Post.objects.count() + 1}",
            body="Post body",
            category=self.category,
            status=status,
        )
        post.tags.add(self.tag)
        return post

    def test_categories_and_tags_are_public_and_alphabetical(self):
        Category.objects.create(name="API", slug="api")
        Tag.objects.create(name="Async", slug="async")

        categories = self.client.get(f"{BLOG_URL}/categories")
        tags = self.client.get(f"{BLOG_URL}/tags")

        self.assertEqual(categories.status_code, 200)
        self.assertEqual([row["name"] for row in categories.data], ["API", "Django"])
        self.assertEqual([row["name"] for row in tags.data], ["Async", "REST"])

    def test_category_cache_skips_database_query_on_second_request(self):
        with CaptureQueriesContext(connection) as first_queries:
            first = self.client.get(f"{BLOG_URL}/categories")
        with CaptureQueriesContext(connection) as second_queries:
            second = self.client.get(f"{BLOG_URL}/categories")

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(len(first_queries), 1)
        self.assertEqual(len(second_queries), 0)

    def test_post_list_is_paginated_and_contains_nested_data(self):
        for index in range(11):
            self.make_post(title=f"Published post {index}")
        post = Post.objects.first()
        Comment.objects.create(post=post, author=self.reader, body="A comment")

        response = self.client.get(f"{BLOG_URL}/posts")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 11)
        self.assertEqual(len(response.data["results"]), 10)
        first = response.data["results"][0]
        self.assertIsInstance(first["author"], dict)
        self.assertIsInstance(first["category"], dict)
        self.assertEqual(first["tags"][0]["slug"], "rest")
        second_page = self.client.get(f"{BLOG_URL}/posts?page=2")
        self.assertEqual(len(second_page.data["results"]), 1)
        missing_category = self.client.get(f"{BLOG_URL}/posts?category=missing")
        self.assertEqual(missing_category.data["results"], [])

    def test_draft_is_visible_only_to_its_author(self):
        post = self.make_post(status=Post.Status.DRAFT)

        hidden = self.client.get(f"{BLOG_URL}/posts/{post.id}")
        self.client.force_authenticate(self.author)
        visible = self.client.get(f"{BLOG_URL}/posts/{post.id}")

        self.assertEqual(hidden.status_code, 404)
        self.assertEqual(visible.status_code, 200)
        self.assertIn("body", visible.data)
        self.assertIn("updated_at", visible.data)

    def test_create_assigns_author_and_unique_slug(self):
        self.client.force_authenticate(self.author)
        payload = {
            "title": "My first API post",
            "body": "Text of the post.",
            "category": self.category.id,
            "tags": [self.tag.id],
            "status": "draft",
            "author": self.reader.id,
            "slug": "chosen-by-client",
        }

        first = self.client.post(f"{BLOG_URL}/posts", payload, format="json")
        second = self.client.post(f"{BLOG_URL}/posts", payload, format="json")

        self.assertEqual(first.status_code, 201)
        self.assertEqual(first.data["slug"], "my-first-api-post")
        self.assertEqual(first.data["author"]["id"], self.author.id)
        self.assertEqual(first.data["category"]["slug"], "django")
        self.assertEqual(second.data["slug"], "my-first-api-post-2")

    def test_author_can_patch_post_without_changing_slug(self):
        post = self.make_post()
        original_slug = post.slug
        self.client.force_authenticate(self.author)

        response = self.client.patch(
            f"{BLOG_URL}/posts/{post.id}", {"title": "Updated title"}, format="json"
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["title"], "Updated title")
        self.assertEqual(response.data["slug"], original_slug)

    def test_invalid_post_data_returns_400(self):
        self.client.force_authenticate(self.author)
        payload = {
            "title": "Invalid post",
            "body": "Text",
            "category": 99999,
            "tags": [],
            "status": "scheduled",
        }

        response = self.client.post(f"{BLOG_URL}/posts", payload, format="json")

        self.assertEqual(response.status_code, 400)

    def test_post_permissions_and_invalid_ids(self):
        post = self.make_post()
        self.client.force_authenticate(self.reader)

        forbidden_patch = self.client.patch(
            f"{BLOG_URL}/posts/{post.id}", {"title": "Changed"}, format="json"
        )
        forbidden_delete = self.client.delete(f"{BLOG_URL}/posts/{post.id}")
        invalid_id = self.client.get(f"{BLOG_URL}/posts/abc")

        self.assertEqual(forbidden_patch.status_code, 403)
        self.assertEqual(forbidden_delete.status_code, 403)
        self.assertEqual(invalid_id.status_code, 404)

    def test_staff_can_delete_another_authors_post(self):
        post = self.make_post()
        staff_user = User.objects.create_user(
            email="staff@example.com",
            password=PASSWORD,
            first_name="Site",
            last_name="Staff",
            is_staff=True,
        )
        self.client.force_authenticate(staff_user)

        response = self.client.delete(f"{BLOG_URL}/posts/{post.id}")

        self.assertEqual(response.status_code, 204)
        self.assertFalse(Post.objects.filter(pk=post.pk).exists())

    @patch("apps.blog.tasks.send_new_comment_email.delay")
    def test_comments_are_public_to_read_and_require_login_to_create(self, enqueue):
        post = self.make_post()
        anonymous = self.client.post(
            f"{BLOG_URL}/posts/{post.id}/comments",
            {"body": "A comment"},
            format="json",
        )
        self.assertEqual(anonymous.status_code, 401)

        self.client.force_authenticate(self.reader)
        created = self.client.post(
            f"{BLOG_URL}/posts/{post.id}/comments",
            {"body": "A comment"},
            format="json",
        )
        listed = self.client.get(f"{BLOG_URL}/posts/{post.id}/comments")

        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["author"]["id"], self.reader.id)
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(len(listed.data), 1)
        enqueue.assert_called_once_with(created.data["id"])

    def test_draft_comments_and_empty_comment_are_rejected(self):
        draft = self.make_post(status=Post.Status.DRAFT)
        self.client.force_authenticate(self.reader)

        hidden = self.client.get(f"{BLOG_URL}/posts/{draft.id}/comments")
        empty = self.client.post(
            f"{BLOG_URL}/posts/{self.make_post().id}/comments",
            {"body": ""},
            format="json",
        )

        self.assertEqual(hidden.status_code, 404)
        self.assertEqual(empty.status_code, 400)

    def test_comment_email_is_sent_to_post_author_but_not_for_own_post(self):
        other_post = self.make_post()
        comment = Comment.objects.create(
            post=other_post, author=self.reader, body="Useful comment"
        )
        send_new_comment_email(comment.id)

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.author.email])
        self.assertEqual(mail.outbox[0].subject, 'New comment on "A blog post"')
        self.assertIn("Blog Reader", mail.outbox[0].body)
        self.assertIn("Useful comment", mail.outbox[0].body)

        own_post = self.make_post(author=self.reader)
        own_comment = Comment.objects.create(
            post=own_post, author=self.reader, body="My own comment"
        )
        send_new_comment_email(own_comment.id)
        self.assertEqual(len(mail.outbox), 1)

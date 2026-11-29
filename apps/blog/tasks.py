from celery import shared_task
from django.core.mail import send_mail

from .models import Comment


@shared_task
def send_new_comment_email(comment_id: int) -> None:
    comment = (
        Comment.objects.select_related("post", "post__author", "author")
        .filter(pk=comment_id)
        .first()
    )
    if comment is None or comment.post.author_id == comment.author_id:
        return
    author_name = f"{comment.author.first_name} {comment.author.last_name}".strip()
    send_mail(
        subject=f'New comment on "{comment.post.title}"',
        message=f"{author_name}\n\n{comment.body}",
        from_email=None,
        recipient_list=[comment.post.author.email],
    )

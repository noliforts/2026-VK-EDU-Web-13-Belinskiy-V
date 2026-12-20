from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.mail import send_mail
from django.db.models import Count, IntegerField, OuterRef, Q, Subquery, Sum
from django.db.models.functions import Coalesce
from django.templatetags.static import static
from django.utils import timezone
import requests

from .models import Answer, Question, Tag

POPULAR_TAGS_CACHE_KEY = 'sidebar_popular_tags'
BEST_MEMBERS_CACHE_KEY = 'sidebar_best_members'
SIDEBAR_CACHE_TIMEOUT = 60 * 10


def compute_popular_tags():
    return list(Tag.objects.popular(days=90).values_list('name', flat=True)[:10])


def compute_best_members():
    since = timezone.now() - timedelta(days=7)

    # Подзапросы исключают декартово произведение строк вопросов и ответов при двойном JOIN
    q_rating_sq = (
        Question.objects.filter(author=OuterRef('pk'), is_active=True, created_at__gte=since)
        .values('author')
        .annotate(total=Sum('rating'))
        .values('total')
    )
    a_rating_sq = (
        Answer.objects.filter(author=OuterRef('pk'), is_active=True, created_at__gte=since)
        .values('author')
        .annotate(total=Sum('rating'))
        .values('total')
    )
    q_count_sq = (
        Question.objects.filter(author=OuterRef('pk'), is_active=True, created_at__gte=since)
        .values('author')
        .annotate(cnt=Count('id'))
        .values('cnt')
    )
    a_count_sq = (
        Answer.objects.filter(author=OuterRef('pk'), is_active=True, created_at__gte=since)
        .values('author')
        .annotate(cnt=Count('id'))
        .values('cnt')
    )

    users = (
        User.objects.filter(is_active=True)
        .annotate(
            q_score=Coalesce(Subquery(q_rating_sq, output_field=IntegerField()), 0),
            a_score=Coalesce(Subquery(a_rating_sq, output_field=IntegerField()), 0),
            q_cnt=Coalesce(Subquery(q_count_sq, output_field=IntegerField()), 0),
            a_cnt=Coalesce(Subquery(a_count_sq, output_field=IntegerField()), 0),
        )
        .filter(Q(q_cnt__gt=0) | Q(a_cnt__gt=0))
        .order_by(-(Coalesce(Subquery(q_rating_sq, output_field=IntegerField()), 0) + Coalesce(Subquery(a_rating_sq, output_field=IntegerField()), 0)), '-q_cnt', '-a_cnt', 'username')[:10]
    )
    return [{'id': u.id, 'name': u.username} for u in users]


@shared_task
def update_popular_tags_cache():
    tags = compute_popular_tags()
    cache.set(POPULAR_TAGS_CACHE_KEY, tags, timeout=SIDEBAR_CACHE_TIMEOUT)
    return tags


@shared_task
def update_best_members_cache():
    members = compute_best_members()
    cache.set(BEST_MEMBERS_CACHE_KEY, members, timeout=SIDEBAR_CACHE_TIMEOUT)
    return members


@shared_task
def publish_new_answer_task(answer_id):
    if not settings.CENTRIFUGO_API_URL or not settings.CENTRIFUGO_API_KEY:
        return

    answer = (
        Answer.objects.filter(pk=answer_id, is_active=True)
        .select_related('author', 'author__profile', 'question')
        .first()
    )
    if not answer:
        return

    if answer.author:
        author_name = answer.author.username
        if hasattr(answer.author, 'profile') and answer.author.profile:
            author_rank = answer.author.profile.rank or 'прохожий'
            author_avatar = answer.author.profile.get_avatar()
        else:
            author_rank = 'прохожий'
            author_avatar = static('core/img/avatar.png')
    else:
        author_name = 'u/deleted'
        author_rank = 'удалён'
        author_avatar = static('core/img/avatar.png')

    channel = f'{settings.CENTRIFUGO_NAMESPACE}:question_{answer.question_id}'
    payload = {
        'id': answer.id,
        'question_id': answer.question_id,
        'text': answer.text,
        'date': answer.date,
        'rating': answer.rating,
        'is_correct': answer.is_correct,
        'author_name': author_name,
        'author_rank': author_rank,
        'author_avatar': author_avatar,
        'answers_count': answer.question.answers_count,
    }

    response = requests.post(
        settings.CENTRIFUGO_API_URL,
        headers={
            'Content-Type': 'application/json',
            'X-API-Key': settings.CENTRIFUGO_API_KEY,
        },
        json={
            'method': 'publish',
            'params': {
                'channel': channel,
                'data': payload,
            },
        },
        timeout=5,
    )
    response.raise_for_status()


@shared_task
def send_new_answer_email_task(answer_id):
    answer = (
        Answer.objects.filter(pk=answer_id, is_active=True)
        .select_related('author', 'question', 'question__author')
        .first()
    )
    if not answer or not answer.question.author or not answer.question.author.email:
        return
    if answer.author_id == answer.question.author_id:
        return

    author_name = answer.author.username if answer.author else 'u/deleted'
    question_url = answer.question.get_absolute_url()
    subject = f'Новый ответ на ваш вопрос «{answer.question.title}»'
    message = (
        f'Здравствуйте, {answer.question.author.username}!\n\n'
        f'Пользователь {author_name} оставил новый ответ на ваш вопрос '
        f'«{answer.question.title}»:\n\n'
        f'{answer.text}\n\n'
        f'Перейти к вопросу: http://localhost:8000{question_url}#answer-{answer.id}'
    )

    send_mail(
        subject=subject,
        message=message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[answer.question.author.email],
        fail_silently=False,
    )

import time

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.db import models
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST
import jwt

from core.utils import paginate

from .forms import AnswerForm, CorrectAnswerForm, QuestionForm, VoteForm
from .models import Answer, AnswerLike, Question, QuestionLike, Tag
from .tasks import publish_new_answer_task, send_new_answer_email_task


def _make_centrifugo_token(user):
    if not settings.CENTRIFUGO_TOKEN_HMAC_SECRET_KEY:
        return ''
    sub = str(user.id) if user.is_authenticated else ''
    return jwt.encode(
        {'sub': sub, 'exp': int(time.time()) + 3600},
        settings.CENTRIFUGO_TOKEN_HMAC_SECRET_KEY,
        algorithm='HS256',
    )


def index(request):
    questions = Question.objects.new()
    page = paginate(questions, request, per_page=10)
    return render(request, 'questions/index.html', {'page': page})


def hot(request):
    questions = Question.objects.hot()
    page = paginate(questions, request, per_page=10)
    return render(request, 'questions/hot.html', {'page': page})


def tag(request, tag):
    tag_obj = get_object_or_404(Tag, name=tag)
    questions = Question.objects.by_tag(tag_obj.name)
    page = paginate(questions, request, per_page=10)
    return render(request, 'questions/tag.html', {'page': page, 'tag': tag_obj.name})


def search(request):
    query = request.GET.get('q', '').strip()
    questions = Question.objects.search(query)
    page = paginate(questions, request, per_page=10)
    return render(request, 'questions/search.html', {'page': page, 'query': query})


@require_GET
def search_suggestions(request):
    query = request.GET.get('q', '').strip()
    if len(query) < 2:
        return JsonResponse({'results': []})
    items = Question.objects.search(query)[:7]
    results = [
        {'id': item.id, 'title': item.title, 'url': item.get_absolute_url()}
        for item in items
    ]
    return JsonResponse({'results': results})


def question(request, question_id):
    question_item = get_object_or_404(
        Question.objects.filter(is_active=True).select_related('author', 'author__profile'),
        pk=question_id,
    )

    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        answer_form = AnswerForm(request.POST)
        if answer_form.is_valid():
            ans = answer_form.save(question=question_item, author=request.user)
            try:
                publish_new_answer_task.delay(ans.id)
                send_new_answer_email_task.delay(ans.id)
            except Exception:
                pass
            return redirect(f'{question_item.get_absolute_url()}?page=1#answer-{ans.id}')
    else:
        answer_form = AnswerForm()

    answers = (
        question_item.answers.filter(is_active=True)
        .select_related('author', 'author__profile')
        .order_by('-created_at')
    )
    page = paginate(answers, request, per_page=5)
    return render(
        request,
        'questions/question.html',
        {
            'question': question_item,
            'page': page,
            'form': answer_form,
            'centrifugo_ws_url': settings.CENTRIFUGO_WS_URL,
            'centrifugo_token': _make_centrifugo_token(request.user),
            'centrifugo_channel': f'{settings.CENTRIFUGO_NAMESPACE}:question_{question_item.id}',
        },
    )


@login_required
def ask(request):
    if request.method == 'POST':
        form = QuestionForm(request.POST)
        if form.is_valid():
            q = form.save(author=request.user)
            return redirect(q.get_absolute_url())
    else:
        form = QuestionForm()

    return render(request, 'questions/ask.html', {'form': form})


# --- AJAX эндпоинты ---

def _handle_vote(request, target_model, like_model, filter_field, object_id):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Необходима авторизация'}, status=401)

    item = get_object_or_404(target_model, pk=object_id, is_active=True)
    form = VoteForm(request.POST)
    if not form.is_valid():
        return JsonResponse({'error': 'Неверный тип голоса'}, status=400)

    val = form.get_value()
    like, created = like_model.objects.get_or_create(
        user=request.user,
        **{filter_field: item},
        defaults={'value': val},
    )
    if created:
        delta = val
    else:
        old_val = like.value
        new_val = 0 if old_val == val else val
        delta = new_val - old_val
        like.value = new_val
        like.save(update_fields=['value'])

    target_model.objects.filter(pk=item.pk).update(rating=models.F('rating') + delta)
    item.refresh_from_db(fields=['rating'])

    return JsonResponse({'status': 'ok', 'new_rating': item.rating})


@require_POST
def vote_question(request, question_id):
    return _handle_vote(request, Question, QuestionLike, 'question', question_id)


@require_POST
def vote_answer(request, answer_id):
    return _handle_vote(request, Answer, AnswerLike, 'answer', answer_id)


@require_POST
def mark_correct_answer(request, question_id):
    if not request.user.is_authenticated:
        return JsonResponse({'error': 'Необходима авторизация'}, status=401)

    question_item = get_object_or_404(Question, pk=question_id, is_active=True)
    if request.user != question_item.author:
        return JsonResponse({'error': 'Только автор вопроса может выбирать правильный ответ'}, status=403)

    form = CorrectAnswerForm(request.POST)
    if not form.is_valid():
        return JsonResponse({'error': 'Некорректный ID ответа'}, status=400)

    answer_item = get_object_or_404(
        Answer,
        pk=form.cleaned_data['answer_id'],
        question=question_item,
        is_active=True,
    )

    if answer_item.is_correct:
        answer_item.is_correct = False
        answer_item.save(update_fields=['is_correct'])
    else:
        question_item.answers.filter(is_correct=True).update(is_correct=False)
        answer_item.is_correct = True
        answer_item.save(update_fields=['is_correct'])

    return JsonResponse({'status': 'ok', 'is_correct': answer_item.is_correct})

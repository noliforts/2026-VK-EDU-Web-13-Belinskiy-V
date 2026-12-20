from django.contrib.auth.models import User
from django.contrib.postgres.indexes import GinIndex
from django.contrib.postgres.search import SearchVector, SearchVectorField
from django.db import connection, models
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.urls import reverse

from core.models import BaseModel

from .managers import QuestionManager, TagManager


class Tag(models.Model):
    name = models.CharField(max_length=50, unique=True, db_index=True, verbose_name='Название тега')

    objects = TagManager()

    class Meta:
        verbose_name = 'Тег'
        verbose_name_plural = 'Теги'

    def __str__(self):
        return self.name


class Question(BaseModel):
    author = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='questions',
        verbose_name='Автор',
    )
    title = models.CharField(max_length=255, verbose_name='Заголовок')
    text = models.TextField(max_length=5000, verbose_name='Текст вопроса')
    tags = models.ManyToManyField(Tag, related_name='questions', blank=True, verbose_name='Теги')
    rating = models.IntegerField(default=0, db_index=True, verbose_name='Рейтинг')
    answers_count = models.PositiveIntegerField(default=0, verbose_name='Количество ответов')
    search_vector = SearchVectorField(null=True, editable=False)

    objects = QuestionManager()

    class Meta:
        verbose_name = 'Вопрос'
        verbose_name_plural = 'Вопросы'
        ordering = ['-created_at']
        indexes = [
            GinIndex(fields=['search_vector'], name='question_search_gin_idx'),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse('question', kwargs={'question_id': self.pk})

    @property
    def date(self):
        return self.created_at.strftime('%d-%b-%y %H:%M')

    @property
    def vote(self):
        return ''


class Answer(BaseModel):
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name='answers',
        verbose_name='Вопрос',
    )
    author = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='answers',
        verbose_name='Автор',
    )
    text = models.TextField(max_length=5000, verbose_name='Текст ответа')
    is_correct = models.BooleanField(default=False, verbose_name='Правильный ответ')
    rating = models.IntegerField(default=0, db_index=True, verbose_name='Рейтинг')

    class Meta:
        verbose_name = 'Ответ'
        verbose_name_plural = 'Ответы'
        ordering = ['-created_at']

    def __str__(self):
        author_name = self.author.username if self.author else 'u/deleted'
        return f'Ответ к "{self.question.title[:30]}" от {author_name}'

    @property
    def date(self):
        return self.created_at.strftime('%d-%b-%y %H:%M')

    @property
    def correct(self):
        return self.is_correct

    @property
    def vote(self):
        return ''


class QuestionLike(BaseModel):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='question_likes',
        verbose_name='Пользователь',
    )
    question = models.ForeignKey(
        Question,
        on_delete=models.CASCADE,
        related_name='likes',
        verbose_name='Вопрос',
    )
    value = models.SmallIntegerField(default=1, verbose_name='Значение (+1/-1)')

    class Meta:
        verbose_name = 'Оценка вопроса'
        verbose_name_plural = 'Оценки вопросов'
        unique_together = ('user', 'question')

    def __str__(self):
        return f'{self.user.username} -> вопрос #{self.question_id}: {self.value}'


class AnswerLike(BaseModel):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='answer_likes',
        verbose_name='Пользователь',
    )
    answer = models.ForeignKey(
        Answer,
        on_delete=models.CASCADE,
        related_name='likes',
        verbose_name='Ответ',
    )
    value = models.SmallIntegerField(default=1, verbose_name='Значение (+1/-1)')

    class Meta:
        verbose_name = 'Оценка ответа'
        verbose_name_plural = 'Оценки ответов'
        unique_together = ('user', 'answer')

    def __str__(self):
        return f'{self.user.username} -> ответ #{self.answer_id}: {self.value}'


@receiver(post_save, sender=Question)
def update_question_search_vector(sender, instance, **kwargs):
    if connection.vendor == 'postgresql':
        Question.objects.filter(pk=instance.pk).update(
            search_vector=(
                SearchVector('title', weight='A', config='russian')
                + SearchVector('text', weight='B', config='russian')
            )
        )


@receiver([post_save, post_delete], sender=Answer)
def update_question_answers_count(sender, instance, **kwargs):
    active_count = Answer.objects.filter(question_id=instance.question_id, is_active=True).count()
    Question.objects.filter(pk=instance.question_id).update(answers_count=active_count)

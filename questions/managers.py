from datetime import timedelta
import re

from django.contrib.postgres.search import SearchQuery, SearchRank
from django.db import connection, models
from django.utils import timezone


class TagManager(models.Manager):
    def popular(self, days=90):
        since = timezone.now() - timedelta(days=days)
        return (
            self.annotate(
                num_questions=models.Count(
                    'questions',
                    filter=models.Q(
                        questions__is_active=True,
                        questions__created_at__gte=since,
                    ),
                )
            )
            .filter(num_questions__gt=0)
            .order_by('-num_questions', 'name')
        )


class QuestionManager(models.Manager):
    def get_base_queryset(self):
        return (
            super()
            .get_queryset()
            .filter(is_active=True)
            .select_related('author', 'author__profile')
            .prefetch_related('tags')
        )

    def new(self):
        return self.get_base_queryset().order_by('-created_at')

    def hot(self):
        return self.get_base_queryset().order_by('-rating', '-created_at')

    def by_tag(self, tag_name):
        return self.get_base_queryset().filter(tags__name=tag_name).order_by('-created_at')

    def search(self, raw_query):
        words = re.findall(r'\w+', (raw_query or '').strip(), flags=re.UNICODE)
        if not words:
            return self.none()

        if connection.vendor != 'postgresql':
            q_filter = models.Q()
            for w in words:
                q_filter &= models.Q(title__icontains=w) | models.Q(text__icontains=w)
            return self.get_base_queryset().filter(q_filter).order_by('-rating', '-created_at')

        # Префиксный tsquery (:* ) использует тот же GIN-индекс search_vector и находит части слов при вводе
        prefix_expr = ' & '.join(f'{w}:*' for w in words)
        prefix_query = SearchQuery(prefix_expr, search_type='raw', config='russian')
        stemmed_query = SearchQuery(' '.join(words), search_type='websearch', config='russian')
        combined_query = prefix_query | stemmed_query

        return (
            self.get_base_queryset()
            .filter(search_vector=combined_query)
            .annotate(search_rank=SearchRank(models.F('search_vector'), combined_query))
            .order_by('-search_rank', '-rating', '-created_at')
        )

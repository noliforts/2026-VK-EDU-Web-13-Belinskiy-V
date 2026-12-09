from django.db import models


class TagManager(models.Manager):
    def popular(self):
        return (
            self.annotate(
                num_questions=models.Count(
                    'questions',
                    filter=models.Q(questions__is_active=True),
                )
            )
            .order_by('-num_questions')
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

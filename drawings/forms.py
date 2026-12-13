"""Формы загрузки чертежа, отметки и оценки."""
from django import forms
from django.contrib.auth import get_user_model

from projects.models import Task

from .models import Drawing, DrawingMark, DrawingReview

User = get_user_model()


def _apply_daisy(form):
    for field in form.fields.values():
        widget = field.widget
        css = widget.attrs.get('class', '')
        if isinstance(widget, forms.Select):
            extra = 'select select-bordered w-full'
        elif isinstance(widget, forms.Textarea):
            extra = 'textarea textarea-bordered w-full'
        elif isinstance(widget, forms.CheckboxInput):
            extra = 'checkbox'
        elif isinstance(widget, forms.ClearableFileInput):
            extra = 'file-input file-input-bordered w-full'
        elif isinstance(widget, forms.HiddenInput):
            extra = ''
        else:
            extra = 'input input-bordered w-full'
        if extra:
            widget.attrs['class'] = f'{css} {extra}'.strip()


class DrawingForm(forms.ModelForm):
    class Meta:
        model = Drawing
        fields = ['title', 'file', 'floor', 'section']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['floor'].required = False
        self.fields['section'].required = False
        _apply_daisy(self)


class DrawingMarkForm(forms.Form):
    x_position = forms.FloatField(widget=forms.HiddenInput(), min_value=0, max_value=100)
    y_position = forms.FloatField(widget=forms.HiddenInput(), min_value=0, max_value=100)
    mark_type = forms.ChoiceField(label='Тип', choices=DrawingMark.MarkType.choices)
    comment = forms.CharField(label='Комментарий', required=False, widget=forms.Textarea(attrs={'rows': 3}))
    create_task = forms.BooleanField(label='Создать задачу по этой отметке', required=False)
    title = forms.CharField(label='Задача', required=False)
    priority = forms.ChoiceField(label='Приоритет', required=False, choices=Task.Priority.choices)
    assigned_to = forms.ModelChoiceField(
        label='Исполнитель', required=False,
        queryset=User.objects.filter(role__in=[User.Role.WORKER, User.Role.CONTRACTOR]),
    )
    due_date = forms.DateField(
        label='Срок', required=False,
        widget=forms.DateInput(attrs={'type': 'date'}),
        input_formats=['%Y-%m-%d'],
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['due_date'].widget.format = '%Y-%m-%d'
        _apply_daisy(self)

    def clean(self):
        cleaned = super().clean()
        if cleaned.get('create_task') and not cleaned.get('title'):
            self.add_error('title', 'Укажите название задачи.')
        return cleaned


class DrawingReviewForm(forms.Form):
    quality_rating = forms.IntegerField(min_value=1, max_value=5, widget=forms.HiddenInput())
    clarity_rating = forms.IntegerField(min_value=1, max_value=5, widget=forms.HiddenInput())
    comment = forms.CharField(label='Комментарий', required=False, widget=forms.Textarea(attrs={'rows': 3}))
    has_issues = forms.BooleanField(label='Есть критические проблемы', required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_daisy(self)

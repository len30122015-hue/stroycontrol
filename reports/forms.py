"""Формы ежедневных отчётов и учёта выработки."""
from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone

from projects.mixins import accessible_projects
from projects.models import Task

from .models import DailyReport, WorkRecord

User = get_user_model()

WORK_TYPES = (
    ('кладка', 'Кладка'),
    ('бетон', 'Бетон'),
    ('отделка', 'Отделка'),
    ('монтаж', 'Монтаж'),
    ('другое', 'Другое'),
)
UNITS = (
    ('м2', 'м²'),
    ('м3', 'м³'),
    ('шт', 'шт'),
    ('кг', 'кг'),
    ('часы', 'часы'),
)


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


class MultipleFileInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class MultipleFileField(forms.FileField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('widget', MultipleFileInput(attrs={'multiple': True}))
        super().__init__(*args, **kwargs)

    def clean(self, data, initial=None):
        if not data:
            if self.required:
                raise forms.ValidationError('Выберите хотя бы один файл.')
            return []
        files = data if isinstance(data, (list, tuple)) else [data]
        return [super().clean(item, initial) for item in files if item]


class DailyReportForm(forms.ModelForm):
    photos = MultipleFileField(
        label='Фотографии',
        required=False,
        widget=MultipleFileInput(attrs={'multiple': True, 'accept': 'image/*'}),
    )

    class Meta:
        model = DailyReport
        fields = [
            'project', 'report_date', 'weather', 'completed_works',
            'materials_used', 'problems', 'plans_tomorrow', 'workers_count',
        ]
        widgets = {
            'report_date': forms.DateInput(attrs={'type': 'date'}),
            'weather': forms.TextInput(),
            'completed_works': forms.Textarea(attrs={'rows': 4}),
            'materials_used': forms.Textarea(attrs={'rows': 3}),
            'problems': forms.Textarea(attrs={'rows': 3}),
            'plans_tomorrow': forms.Textarea(attrs={'rows': 3}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields['project'].queryset = accessible_projects(user) if user else DailyReport.objects.none()
        self.fields['project'].empty_label = 'Выберите объект'
        self.fields['report_date'].widget.format = '%Y-%m-%d'
        self.fields['report_date'].input_formats = ['%Y-%m-%d']
        if not self.instance.pk and not self.initial.get('report_date'):
            self.initial['report_date'] = timezone.localdate()
        self.fields['workers_count'].widget.attrs['min'] = 0
        self.is_worker = bool(user and getattr(user, 'role', '') == User.Role.WORKER)
        if self.is_worker:
            for name in ('weather', 'materials_used', 'plans_tomorrow', 'workers_count'):
                self.fields.pop(name)
            self.fields['completed_works'].label = 'Что сделал за смену'
            self.fields['problems'].label = 'Замечания'
        _apply_daisy(self)

    def clean_report_date(self):
        report_date = self.cleaned_data.get('report_date')
        if report_date and report_date > timezone.localdate():
            raise forms.ValidationError('Дата отчёта не может быть в будущем.')
        return report_date

    def clean_workers_count(self):
        count = self.cleaned_data.get('workers_count')
        if count is not None and count < 0:
            raise forms.ValidationError('Число рабочих не может быть отрицательным.')
        return count

    def clean(self):
        cleaned = super().clean()
        project = cleaned.get('project')
        report_date = cleaned.get('report_date')
        if project and report_date:
            taken = DailyReport.objects.filter(project=project, report_date=report_date)
            if getattr(self, 'is_worker', False):
                taken = taken.filter(reported_by=self.user)
                message = 'Вы уже сдали отчёт по этому объекту за выбранную дату.'
            else:
                taken = taken.exclude(reported_by__role=User.Role.WORKER)
                message = 'Журнал по этому объекту за выбранную дату уже есть.'
            if self.instance.pk:
                taken = taken.exclude(pk=self.instance.pk)
            if taken.exists():
                self.add_error('report_date', message)
        return cleaned


class WorkRecordForm(forms.ModelForm):
    work_type = forms.ChoiceField(label='Вид работ', choices=WORK_TYPES)
    unit = forms.ChoiceField(label='Единица', choices=UNITS)

    class Meta:
        model = WorkRecord
        fields = [
            'worker', 'project', 'task', 'date', 'hours_worked',
            'work_type', 'volume_completed', 'unit', 'quality_rating',
        ]
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        projects = accessible_projects(user) if user else WorkRecord.objects.none()
        self.fields['project'].queryset = projects
        self.fields['project'].empty_label = 'Выберите объект'
        self.fields['task'].required = False
        self.fields['task'].queryset = Task.objects.filter(project__in=projects).order_by('title')
        self.fields['date'].widget.format = '%Y-%m-%d'
        self.fields['date'].input_formats = ['%Y-%m-%d']
        if not self.initial.get('date'):
            self.initial['date'] = timezone.localdate()
        self.fields['quality_rating'].required = False
        if user and user.role == User.Role.WORKER:
            self.fields['worker'].queryset = User.objects.filter(pk=user.pk)
            self.fields['worker'].initial = user.pk
            self.fields['worker'].widget = forms.HiddenInput()
            self.fields['quality_rating'].widget = forms.HiddenInput()
        elif user and user.role == User.Role.CONTRACTOR:
            from users.team import team_workers
            self.fields['worker'].queryset = team_workers(user)
        else:
            self.fields['worker'].queryset = User.objects.filter(role=User.Role.WORKER)
        _apply_daisy(self)

    def clean_hours_worked(self):
        hours = self.cleaned_data.get('hours_worked')
        if hours is None:
            return hours
        if hours <= 0 or hours > 24:
            raise forms.ValidationError('Часы должны быть больше 0 и не больше 24.')
        return hours


class WorkRecordApproveForm(forms.Form):
    quality_rating = forms.IntegerField(
        label='Оценка качества', min_value=1, max_value=5,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_daisy(self)

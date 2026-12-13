"""Формы проектов, этапов, задач и чертежей."""
from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone

from drawings.models import Drawing
from projects.models import Project, Stage, Task

User = get_user_model()


def _apply_daisy(form):
    for field in form.fields.values():
        widget = field.widget
        css = widget.attrs.get('class', '')
        if isinstance(widget, forms.Select):
            extra = 'select select-bordered w-full'
        elif isinstance(widget, forms.Textarea):
            extra = 'textarea textarea-bordered w-full'
        elif isinstance(widget, forms.FileInput):
            extra = 'file-input file-input-bordered w-full'
        elif isinstance(widget, forms.CheckboxInput):
            extra = 'checkbox'
        else:
            extra = 'input input-bordered w-full'
        widget.attrs['class'] = f'{css} {extra}'.strip()


class StageForm(forms.ModelForm):
    class Meta:
        model = Stage
        fields = [
            'name', 'description', 'order', 'planned_progress',
            'planned_start_date', 'planned_end_date', 'status',
        ]
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'planned_start_date': forms.DateInput(attrs={'type': 'date'}),
            'planned_end_date': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in ('planned_start_date', 'planned_end_date'):
            self.fields[name].widget.format = '%Y-%m-%d'
            self.fields[name].input_formats = ['%Y-%m-%d']
        _apply_daisy(self)

    def clean(self):
        cleaned = super().clean()
        start = cleaned.get('planned_start_date')
        end = cleaned.get('planned_end_date')
        if start and end and end < start:
            raise forms.ValidationError('Дата окончания не может быть раньше даты начала.')
        return cleaned


class TaskForm(forms.ModelForm):
    class Meta:
        model = Task
        fields = [
            'title', 'description', 'task_type', 'priority',
            'stage', 'assigned_to', 'due_date',
        ]
        widgets = {
            'description': forms.Textarea(attrs={'rows': 3}),
            'due_date': forms.DateInput(attrs={'type': 'date'}),
        }

    def __init__(self, *args, project=None, assigner=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['due_date'].widget.format = '%Y-%m-%d'
        self.fields['due_date'].input_formats = ['%Y-%m-%d']
        self.fields['due_date'].required = False
        self.fields['stage'].required = False
        self.fields['assigned_to'].required = False
        if assigner is not None and (assigner.is_superuser or assigner.is_city_admin):
            assignees = User.objects.filter(role=User.Role.CONTRACTOR, is_moderated=True)
            self.fields['assigned_to'].label = 'Подрядчик'
            self.fields['assigned_to'].label_from_instance = (
                lambda user: f'{user.company} — {user.display_name}' if user.company else user.display_name
            )
        elif project is not None and project.contractor_id:
            from django.db.models import Q
            from users.team import team_workers
            assignees = User.objects.filter(
                Q(pk__in=team_workers(project.contractor).values('pk'))
                | Q(pk=project.contractor_id)
            )
        else:
            assignees = User.objects.filter(
                role__in=[User.Role.WORKER, User.Role.CONTRACTOR],
            )
        self.fields['assigned_to'].queryset = assignees.order_by('company', 'last_name', 'first_name', 'username')
        if project is not None:
            self.fields['stage'].queryset = project.stages.all()
        else:
            self.fields['stage'].queryset = Stage.objects.none()
        _apply_daisy(self)

    def clean_due_date(self):
        due = self.cleaned_data.get('due_date')
        if due and due < timezone.localdate():
            raise forms.ValidationError('Срок не может быть в прошлом.')
        return due


class DrawingForm(forms.ModelForm):
    class Meta:
        model = Drawing
        fields = ['title', 'file', 'floor', 'section']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['floor'].required = False
        self.fields['section'].required = False
        _apply_daisy(self)


class ProjectFilterForm(forms.Form):
    status = forms.ChoiceField(
        label='Статус',
        required=False,
        choices=[('', 'Все статусы')] + list(Project.Status.choices),
    )
    contractor = forms.ModelChoiceField(
        label='Подрядчик',
        required=False,
        queryset=User.objects.filter(role=User.Role.CONTRACTOR).order_by(
            'last_name', 'first_name', 'username',
        ),
        empty_label='Все подрядчики',
    )
    q = forms.CharField(label='Поиск', required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _apply_daisy(self)

"""Формы команды прораба, поручений администрации и регистрации."""
import secrets

from django import forms
from django.contrib.auth import get_user_model, password_validation
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.core.exceptions import ValidationError
from django.utils import timezone

User = get_user_model()


class CrewMemberForm(forms.Form):
    last_name = forms.CharField(label='Фамилия', max_length=150)
    first_name = forms.CharField(label='Имя', max_length=150)
    specialization = forms.CharField(label='Специализация', max_length=100, required=False)
    phone = forms.CharField(label='Телефон', max_length=20, required=False)
    username = forms.CharField(label='Логин', max_length=150)
    password = forms.CharField(label='Пароль', widget=forms.PasswordInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            css = 'input input-bordered w-full'
            if name == 'password':
                field.widget.attrs['autocomplete'] = 'new-password'
            field.widget.attrs['class'] = css

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        try:
            UnicodeUsernameValidator()(username)
        except ValidationError:
            raise ValidationError('Логин может содержать буквы, цифры и символы @ . + - _')
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError('Такой логин уже занят.')
        return username

    def clean_password(self):
        password = self.cleaned_data['password']
        password_validation.validate_password(password)
        return password

    def clean_last_name(self):
        return self.cleaned_data['last_name'].strip()

    def clean_first_name(self):
        return self.cleaned_data['first_name'].strip()


class CompanyTaskForm(forms.Form):
    """Поручение администрации стройкомпании, не рабочему."""

    project = forms.ModelChoiceField(label='Объект', queryset=User.objects.none())
    contractor = forms.ModelChoiceField(label='Подрядчик', queryset=User.objects.none())
    title = forms.CharField(label='Задача', max_length=255)
    due_date = forms.DateField(
        label='Срок', required=False,
        widget=forms.DateInput(attrs={'type': 'date'}),
    )

    def __init__(self, *args, projects=None, contractors=None, **kwargs):
        super().__init__(*args, **kwargs)
        from projects.models import Project
        self.fields['project'].queryset = projects if projects is not None else Project.objects.none()
        self.fields['contractor'].queryset = contractors if contractors is not None else User.objects.none()
        self.fields['project'].empty_label = 'Выберите объект'
        self.fields['contractor'].empty_label = 'Выберите подрядчика'
        self.fields['contractor'].label_from_instance = self.company_label
        self.fields['due_date'].widget.format = '%Y-%m-%d'
        self.fields['due_date'].input_formats = ['%Y-%m-%d']
        for name, field in self.fields.items():
            if isinstance(field.widget, forms.Select):
                field.widget.attrs['class'] = 'select select-bordered select-sm w-full'
            else:
                field.widget.attrs['class'] = 'input input-bordered input-sm w-full'

    @staticmethod
    def company_label(user):
        if user.company:
            return f'{user.company} — {user.display_name}'
        return user.display_name

    def clean_title(self):
        title = self.cleaned_data['title'].strip()
        if not title:
            raise forms.ValidationError('Напишите, что нужно сделать.')
        return title

    def clean_due_date(self):
        due = self.cleaned_data.get('due_date')
        if due and due < timezone.localdate():
            raise forms.ValidationError('Срок не может быть в прошлом.')
        return due


def ensure_invite_code(user):
    """Код, который прораб даёт рабочим при регистрации."""
    if user.role != User.Role.CONTRACTOR:
        return ''
    if user.invitation_code:
        return user.invitation_code
    code = secrets.token_hex(3).upper()
    while User.objects.filter(role=User.Role.CONTRACTOR, invitation_code=code).exists():
        code = secrets.token_hex(3).upper()
    user.invitation_code = code
    user.save(update_fields=['invitation_code'])
    return code


class RegisterForm(forms.Form):
    role = forms.ChoiceField(
        label='Кто вы',
        choices=(
            (User.Role.CONTRACTOR, 'Подрядчик'),
            (User.Role.WORKER, 'Рабочий'),
        ),
        widget=forms.RadioSelect,
        initial=User.Role.CONTRACTOR,
    )
    last_name = forms.CharField(label='Фамилия', max_length=150)
    first_name = forms.CharField(label='Имя', max_length=150)
    company = forms.CharField(label='Компания', max_length=255, required=False)
    specialization = forms.CharField(label='Специализация', max_length=100, required=False)
    invitation_code = forms.CharField(label='Код прораба', max_length=32, required=False)
    phone = forms.CharField(label='Телефон', max_length=20, required=False)
    email = forms.EmailField(label='Email', required=False)
    username = forms.CharField(label='Логин', max_length=150)
    password = forms.CharField(label='Пароль', widget=forms.PasswordInput)
    password2 = forms.CharField(label='Пароль ещё раз', widget=forms.PasswordInput)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name == 'role':
                continue
            field.widget.attrs['class'] = 'input input-bordered w-full'
            if name in ('password', 'password2'):
                field.widget.attrs['autocomplete'] = 'new-password'

    def clean_username(self):
        username = self.cleaned_data['username'].strip()
        try:
            UnicodeUsernameValidator()(username)
        except ValidationError:
            raise ValidationError('Логин может содержать буквы, цифры и символы @ . + - _')
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError('Такой логин уже занят.')
        return username

    def clean_email(self):
        email = (self.cleaned_data.get('email') or '').strip()
        if email and User.objects.filter(email__iexact=email).exists():
            raise ValidationError('Такой email уже зарегистрирован.')
        return email

    def clean_password(self):
        password = self.cleaned_data['password']
        password_validation.validate_password(password)
        return password

    def clean(self):
        cleaned = super().clean()
        password = cleaned.get('password')
        if password and cleaned.get('password2') and password != cleaned.get('password2'):
            self.add_error('password2', 'Пароли не совпадают.')
        role = cleaned.get('role')
        if role == User.Role.CONTRACTOR:
            company = (cleaned.get('company') or '').strip()
            if not company:
                self.add_error('company', 'Укажите название компании.')
            cleaned['company'] = company
        elif role == User.Role.WORKER:
            code = (cleaned.get('invitation_code') or '').strip().upper()
            foreman = User.objects.filter(
                role=User.Role.CONTRACTOR,
                is_moderated=True,
                is_active=True,
                invitation_code__iexact=code,
            ).first() if code else None
            if foreman is None:
                self.add_error('invitation_code', 'Код прораба не найден. Его даёт подрядчик после модерации.')
            cleaned['invitation_code'] = code
            cleaned['foreman'] = foreman
        return cleaned

    def save(self):
        data = self.cleaned_data
        role = data['role']
        if role == User.Role.CONTRACTOR:
            user = User.objects.create_user(
                username=data['username'],
                email=data['email'],
                password=data['password'],
                role=User.Role.CONTRACTOR,
                first_name=data['first_name'].strip(),
                last_name=data['last_name'].strip(),
                phone=data['phone'].strip(),
                company=data['company'],
                is_moderated=False,
            )
            ensure_invite_code(user)
            return user
        foreman = data['foreman']
        return User.objects.create_user(
            username=data['username'],
            email=data['email'],
            password=data['password'],
            role=User.Role.WORKER,
            first_name=data['first_name'].strip(),
            last_name=data['last_name'].strip(),
            phone=data['phone'].strip(),
            specialization=data['specialization'].strip(),
            invitation_code=data['invitation_code'],
            employer=foreman,
        )

"""Форма ручного поощрения. Автоматические начисления она не заменяет."""
from django import forms


class RewardForm(forms.Form):
    title = forms.CharField(label='За что', max_length=120)
    xp = forms.IntegerField(label='Опыт', min_value=1, max_value=100, initial=10)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['title'].widget.attrs.update({
            'class': 'input input-bordered input-sm w-full',
            'placeholder': 'Аккуратная кладка',
        })
        self.fields['xp'].widget.attrs.update({
            'class': 'input input-bordered input-sm w-24',
        })

    def clean_title(self):
        title = self.cleaned_data['title'].strip()
        if not title:
            raise forms.ValidationError('Напишите, за что поощрение.')
        return title

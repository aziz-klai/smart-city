from django import forms
from django.utils import timezone

from .budget import BUDGET_MAX
from .models import Batiment, Intervention


class BatimentForm(forms.ModelForm):
    class Meta:
        model = Batiment
        fields = [
            'nom',
            'type',
            'adresse',
            'description',
            'capacite',
            'horaires',
            'etat',
            'date',
            'devis_renovation',
        ]
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date'}),
            'description': forms.Textarea(attrs={'rows': 4}),
        }


class InterventionForm(forms.ModelForm):
    class Meta:
        model = Intervention
        fields = ['nature', 'date', 'cout', 'description']
        widgets = {
            'date': forms.DateInput(attrs={'type': 'date', 'class': 'input'}),
            'cout': forms.NumberInput(attrs={'class': 'input', 'min': 0}),
            'description': forms.TextInput(attrs={'class': 'input'}),
        }

    def clean_date(self):
        date = self.cleaned_data['date']
        if date > timezone.localdate():
            raise forms.ValidationError("La date ne peut pas être dans le futur.")
        if date < self.instance.batiment.date:
            raise forms.ValidationError("La date précède la mise en service du bâtiment.")
        return date


class BudgetForm(forms.Form):
    budget = forms.IntegerField(
        min_value=1,
        max_value=BUDGET_MAX,
        widget=forms.NumberInput(attrs={'class': 'input', 'placeholder': '50000'}),
        error_messages={
            'required': 'Saisissez un budget.',
            'invalid': 'Saisissez un nombre entier de dinars.',
            'min_value': 'Le budget doit être supérieur à 0.',
            'max_value': 'Le budget ne peut pas dépasser 10 000 000 DT.',
        },
    )

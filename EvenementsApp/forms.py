from .models import Evenement
from django import forms
from django.core.exceptions import ValidationError
from django.utils import timezone


class EvenementForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        today = timezone.localdate().isoformat()
        self.fields['date_heure'].widget.attrs.update({'min': f'{today}T00:00', 'class': 'input'})
        if not self.instance.pk:
            self.fields.pop('nb_participants', None)
        else:
            self.fields['nb_participants'].label = "Nombre réel de participants (après l'événement)"

    class Meta:
        model = Evenement
        fields = "__all__"
        exclude = ['id_evenement',]  # Exclure les champs de date de création et de mise à jour 
        widgets = {
            'date_heure': forms.DateTimeInput(
                attrs={
                    'type': 'datetime-local',
                    'class': 'input',
                },
                format='%Y-%m-%dT%H:%M',
            ),
        }

    def clean_date_heure(self):
        date_heure = self.cleaned_data.get('date_heure')
        if date_heure is None:
            return date_heure

        if self.instance.pk and date_heure == self.instance.date_heure:
            return date_heure

        if timezone.is_aware(date_heure):
            date_evenement = timezone.localtime(date_heure).date()
        else:
            date_evenement = date_heure.date()

        if date_evenement < timezone.localdate():
            raise ValidationError(
                "La date de l'événement ne peut pas être antérieure à aujourd'hui."
            )
        return date_heure


class EvenementFilterForm(forms.Form):
    q = forms.CharField(required=False, label='Recherche')
    type = forms.ChoiceField(
        required=False,
        choices=(('', 'Tous les types'),) + tuple(Evenement._meta.get_field('type').choices),
        widget=forms.Select(attrs={'aria-label': 'Type'}),
    )
    statut = forms.ChoiceField(
        required=False,
        choices=(('', 'Tous les statuts'),) + tuple(Evenement._meta.get_field('statut').choices),
        widget=forms.Select(attrs={'aria-label': 'Statut'}),
    )
    date_debut = forms.DateField(
        required=False,
        label='À partir du',
        widget=forms.DateInput(attrs={'type': 'date', 'aria-label': 'Date de début'}),
    )
    date_fin = forms.DateField(
        required=False,
        label="Jusqu'au",
        widget=forms.DateInput(attrs={'type': 'date', 'aria-label': 'Date de fin'}),
    )
    tri = forms.ChoiceField(
        required=False,
        choices=(('date_asc', 'Date croissante'), ('date_desc', 'Date décroissante')),
        initial='date_asc',
        widget=forms.Select(attrs={'aria-label': 'Tri par date'}),
    )

    def clean(self):
        cleaned_data = super().clean()
        date_debut = cleaned_data.get('date_debut')
        date_fin = cleaned_data.get('date_fin')
        if date_debut and date_fin and date_debut > date_fin:
            self.add_error('date_fin', "La date de fin doit être postérieure à la date de début.")
        return cleaned_data
from django import forms
from django.utils import timezone
from DocumentsApp.models import document


class DocumentFilterForm(forms.Form):
    q = forms.CharField(required=False, label='Recherche')
    type_doc = forms.ChoiceField(
        required=False,
        label='Type',
        choices=[('', 'Tous les types'), *document._meta.get_field('type_doc').choices],
    )
    categorie = forms.ChoiceField(
        required=False,
        label='Catégorie',
        choices=[('', 'Toutes les catégories'), *document._meta.get_field('categorie').choices],
    )
    statut = forms.ChoiceField(
        required=False,
        label='Statut',
        choices=[('', 'Tous les statuts'), *document._meta.get_field('statut').choices],
    )
    date_debut = forms.DateField(
        required=False,
        label='Du',
        input_formats=['%Y-%m-%d'],
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'input'}),
    )
    date_fin = forms.DateField(
        required=False,
        label='Au',
        input_formats=['%Y-%m-%d'],
        widget=forms.DateInput(attrs={'type': 'date', 'class': 'input'}),
    )
    tri = forms.ChoiceField(
        required=False,
        label='Trier par date',
        choices=[('-date', 'Plus récents'), ('date', 'Plus anciens')],
        initial='-date',
    )

    def clean(self):
        cleaned_data = super().clean()
        date_debut = cleaned_data.get('date_debut')
        date_fin = cleaned_data.get('date_fin')
        if date_debut and date_fin and date_debut > date_fin:
            self.add_error('date_fin', 'La date de fin doit être postérieure ou égale à la date de début.')
        return cleaned_data


class DocumentForm(forms.ModelForm):
    class Meta:
        model = document
        fields ="__all__"
        exclude = ['id_doc']
        widgets = {
            'date': forms.DateInput(attrs={
                'type': 'date',
                'class': 'input',
                'min': timezone.localdate().isoformat(),
            }),
            'nom_doc': forms.TextInput(attrs={'class': 'input'}),
            'description': forms.Textarea(attrs={'class': 'input', 'rows': 4}),
            'type_doc': forms.Select(attrs={'class': 'input'}),
            'categorie': forms.Select(attrs={'class': 'input'}),
            'statut': forms.Select(attrs={'class': 'input'}),
        }

    def clean_date(self):
        date_document = self.cleaned_data['date']
        if date_document < timezone.localdate():
            raise forms.ValidationError(
                "La date du document doit être supérieure ou égale à la date d'aujourd'hui."
            )
        return date_document
        

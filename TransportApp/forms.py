import re

from django import forms
from .models import Transport
from .lieux_tunisie import (
    LIEUX_PAR_CLE,
    LIEUX_TUNISIE_TRIES,
    normaliser_lieu,
)


class TrimmedChoiceField(forms.ChoiceField):
    def to_python(self, value):
        if isinstance(value, str):
            value = value.strip()
        return super().to_python(value)


class EmptyOptionSelect(forms.Select):
    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(
            name,
            value,
            label,
            selected,
            index,
            subindex=subindex,
            attrs=attrs,
        )
        if value == '':
            option['attrs'].update({'disabled': True, 'hidden': True})
        return option


class LieuChoiceField(TrimmedChoiceField):
    def valid_value(self, value):
        return isinstance(value, str) and normaliser_lieu(value) in LIEUX_PAR_CLE


class TrimmedMultipleChoiceField(forms.MultipleChoiceField):
    def to_python(self, value):
        if isinstance(value, (list, tuple)):
            value = [
                choix.strip() if isinstance(choix, str) else choix
                for choix in value
            ]
        return super().to_python(value)


class TransportForm(forms.ModelForm):
    MESSAGES_ERREUR = {
        'invalid': 'Saisissez une valeur valide.',
        'invalid_choice': 'Sélectionnez une option valide.',
        'invalid_list': 'Sélectionnez une liste d’options valide.',
        'max_length': 'Saisissez au maximum %(limit_value)s caractères.',
        'max_value': 'La valeur doit être inférieure ou égale à %(limit_value)s.',
        'min_length': 'Saisissez au moins %(limit_value)s caractères.',
        'min_value': 'La valeur doit être supérieure ou égale à %(limit_value)s.',
    }

    CAPACITES_MAXIMALES = {
        'Bus': 150,
        'Minibus': 35,
        'Taxi collectif': 9,
        'Tramway': 400,
        'Trolleybus': 200,
        'Métro': 1500,
        'Train': 2000,
        'Autre': 2000,
    }

    type_vehicule = TrimmedChoiceField(
        choices=[('', ''), *Transport.TYPE_VEHICULE_CHOICES],
        widget=EmptyOptionSelect(attrs={'class': 'input'}),
        label='Type de véhicule',
        required=True,
    )
    jourdecirculation = TrimmedMultipleChoiceField(
        choices=Transport.JOUR_CIRCULATION_CHOICES,
        widget=forms.CheckboxSelectMultiple,
        label='Jours de circulation',
        required=True,
    )
    etat = TrimmedChoiceField(
        choices=[('', ''), *Transport.ETAT_CHOICES],
        widget=EmptyOptionSelect(attrs={'class': 'input'}),
        label='État',
        required=True,
    )
    depart = LieuChoiceField(
        choices=[('', ''), *((lieu, lieu) for lieu in LIEUX_TUNISIE_TRIES)],
        widget=EmptyOptionSelect(attrs={'class': 'input'}),
        label='Départ',
        required=True,
    )
    destination = LieuChoiceField(
        choices=[('', ''), *((lieu, lieu) for lieu in LIEUX_TUNISIE_TRIES)],
        widget=EmptyOptionSelect(attrs={'class': 'input'}),
        label='Destination',
        required=True,
    )

    class Meta:
        model = Transport
        fields = [
            'numeroLigne',
            'matricule_vehicule',
            'type_vehicule',
            'depart',
            'destination',
            'capacite',
            'heure_depart',
            'heure_arrivee',
            'jourdecirculation',
            'etat',
        ]
        labels = {
            'numeroLigne': 'Numéro de ligne',
            'matricule_vehicule': 'Matricule du véhicule',
            'type_vehicule': 'Type de véhicule',
            'depart': 'Départ',
            'destination': 'Destination',
            'capacite': 'Capacité (places)',
            'heure_depart': 'Heure de départ',
            'heure_arrivee': "Heure d'arrivée",
            'jourdecirculation': 'Jour de circulation',
            'etat': 'État',
        }
        widgets = {
            'numeroLigne': forms.TextInput(attrs={'class': 'input'}),
            'matricule_vehicule': forms.TextInput(attrs={'class': 'input'}),
            'type_vehicule': forms.Select(attrs={'class': 'input'}),
            'capacite': forms.NumberInput(attrs={'class': 'input', 'min': 1}),
            'heure_depart': forms.TimeInput(attrs={'class': 'input', 'type': 'time'}),
            'heure_arrivee': forms.TimeInput(attrs={'class': 'input', 'type': 'time'}),
            'etat': forms.Select(attrs={'class': 'input'}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.error_messages.update(self.MESSAGES_ERREUR)
            field.error_messages['required'] = (
                f'Le champ « {field.label} » est obligatoire.'
            )
        if self.instance and self.instance.pk:
            self.initial['jourdecirculation'] = self.instance.liste_jours
        else:
            self.initial['type_vehicule'] = ''
            self.initial['etat'] = ''
            self.initial['depart'] = ''
            self.initial['destination'] = ''
            self.initial['jourdecirculation'] = []

    def clean_jourdecirculation(self):
        return ','.join(self.cleaned_data['jourdecirculation'])

    def clean_matricule_vehicule(self):
        matricule = self.cleaned_data['matricule_vehicule']
        match = re.fullmatch(r'(\d{3})\s*([A-Za-z]{2})\s*(\d{4})', matricule)
        if not match:
            raise forms.ValidationError(
                'Saisissez un matricule au format 123 TU 4567.'
            )
        return f'{match.group(1)} {match.group(2).upper()} {match.group(3)}'

    def clean_type_vehicule(self):
        return self.cleaned_data['type_vehicule'].strip()

    def clean_numeroLigne(self):
        numero = self.cleaned_data['numeroLigne'].strip().upper()
        if not re.fullmatch(r'[A-Z]{0,2}\d{1,3}[A-Z]?', numero):
            raise forms.ValidationError(
                'Format requis : au plus 2 lettres, 1 à 3 chiffres, puis '
                'éventuellement 1 lettre (ex. L01, 12 ou 5A).'
            )
        return numero

    def clean_depart(self):
        depart = self.cleaned_data['depart'].strip()
        lieu = LIEUX_PAR_CLE.get(normaliser_lieu(depart))
        if not lieu:
            raise forms.ValidationError(
                'Choisissez un lieu tunisien proposé dans la liste.'
            )
        return lieu

    def clean_destination(self):
        destination = self.cleaned_data['destination'].strip()
        lieu = LIEUX_PAR_CLE.get(normaliser_lieu(destination))
        if not lieu:
            raise forms.ValidationError(
                'Choisissez un lieu tunisien proposé dans la liste.'
            )
        return lieu

    def clean_capacite(self):
        capacite = self.cleaned_data['capacite']
        type_vehicule = self.cleaned_data.get('type_vehicule')
        capacite_maximale = self.CAPACITES_MAXIMALES.get(type_vehicule)
        if capacite_maximale and capacite > capacite_maximale:
            raise forms.ValidationError(
                f"La capacité maximale pour un véhicule de type {type_vehicule} "
                f"est de {capacite_maximale} places."
            )
        return capacite

    def clean(self):
        data = super().clean()
        depart = data.get('depart')
        destination = data.get('destination')
        heure_depart = data.get('heure_depart')
        heure_arrivee = data.get('heure_arrivee')
        if depart and destination and depart.lower() == destination.lower():
            self.add_error(
                'destination',
                'Le départ et la destination doivent être différents.',
            )
        if heure_depart and heure_arrivee and heure_arrivee <= heure_depart:
            self.add_error(
                'heure_arrivee',
                "L'heure d'arrivée doit être postérieure à l'heure de départ.",
            )

        jours = set((data.get('jourdecirculation') or '').split(','))
        if (
            not all((
                data.get('numeroLigne'),
                depart,
                data.get('matricule_vehicule'),
                data.get('etat'),
                heure_depart,
                heure_arrivee,
                jours,
            ))
            or data.get('etat') == 'hors_service'
        ):
            return data
        transports = Transport.objects.exclude(etat='hors_service')
        if self.instance.pk:
            transports = transports.exclude(pk=self.instance.pk)

        doublon = transports.filter(
            numeroLigne__iexact=data['numeroLigne'],
            depart__iexact=depart,
            heure_depart=heure_depart,
        ).exclude(jourdecirculation='')
        if any(jours.intersection(transport.liste_jours) for transport in doublon):
            self.add_error(
                'numeroLigne',
                'Un transport identique existe déjà pour cette ligne, ce départ, '
                "cette heure et au moins un jour sélectionné."
            )

        chevauchement = transports.filter(
            matricule_vehicule__iexact=data['matricule_vehicule'],
            heure_depart__lt=heure_arrivee,
            heure_arrivee__gt=heure_depart,
        )
        if any(jours.intersection(transport.liste_jours) for transport in chevauchement):
            self.add_error(
                'matricule_vehicule',
                'Ce véhicule est déjà affecté à un transport qui chevauche cet horaire '
                'un même jour.'
            )
        return data


class PredictionAffluenceForm(forms.Form):
    HEURES_CHOICES = [('', '')] + [
        (f'{heure:02}:00', f'{heure:02}:00')
        for heure in range(24)
    ]

    jour = TrimmedChoiceField(
        choices=[('', ''), *Transport.JOUR_CIRCULATION_CHOICES],
        widget=EmptyOptionSelect(attrs={'class': 'input'}),
        label='Jour',
        required=True,
    )
    heure = TrimmedChoiceField(
        choices=HEURES_CHOICES,
        widget=EmptyOptionSelect(attrs={'class': 'input'}),
        label='Heure de départ',
        required=True,
    )
    type_vehicule = TrimmedChoiceField(
        choices=[('', ''), *Transport.TYPE_VEHICULE_CHOICES],
        widget=EmptyOptionSelect(attrs={'class': 'input'}),
        label='Type de véhicule',
        required=True,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.initial.update({nom: '' for nom in self.fields})
        for field in self.fields.values():
            field.error_messages['required'] = (
                f'Le champ « {field.label} » est obligatoire.'
            )
            field.error_messages['invalid_choice'] = (
                'Sélectionnez une option valide.'
            )
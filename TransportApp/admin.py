from django.contrib import admin
from .models import Transport


@admin.register(Transport)
class TransportAdmin(admin.ModelAdmin):
    list_display = (
        'numeroLigne',
        'depart',
        'destination',
        'matricule_vehicule',
        'type_vehicule',
        'etat',
    )
    list_filter = ('etat', 'type_vehicule')
    search_fields = ('numeroLigne', 'depart', 'destination', 'matricule_vehicule')

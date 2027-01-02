from django.urls import path

from .views import (
    CreateBatiment,
    DeleteBatiment,
    DetailBatiment,
    ListeBatiment,
    UpdateBatiment,
    export_batiments,
)
from .views_maintenance import (
    ajouter_intervention,
    budget_travaux,
    maintenance,
    supprimer_intervention,
)

app_name = 'Batiments'

urlpatterns = [
    path('', ListeBatiment.as_view(), name='liste_batiment'),
    path('export/<str:format>/', export_batiments, name='export_batiments'),
    path('ajouter/', CreateBatiment.as_view(), name='ajouter_batiment'),
    path('maintenance/', maintenance, name='maintenance'),
    path('budget/', budget_travaux, name='budget_travaux'),
    path('<int:pk>/interventions/ajouter/', ajouter_intervention, name='ajouter_intervention'),
    path('interventions/<int:pk>/supprimer/', supprimer_intervention, name='supprimer_intervention'),
    path('<int:pk>/', DetailBatiment.as_view(), name='detail_batiment'),
    path('<int:pk>/modifier/', UpdateBatiment.as_view(), name='modifier_batiment'),
    path('<int:pk>/supprimer/', DeleteBatiment.as_view(), name='supprimer_batiment'),
]

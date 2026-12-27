from django.urls import path
from . import views

app_name = 'Transport'

urlpatterns = [
    path('', views.liste_transports, name='liste_transports'),
    path('detail/<int:id>/', views.detail_transport, name='detail_transport'),
    path('ajouter/', views.ajouter_transport, name='ajouter_transport'),
    path('modifier/<int:id>/', views.modifier_transport, name='modifier_transport'),
    path('supprimer/<int:id>/', views.supprimer_transport, name='supprimer_transport'),
    path('statistiques/', views.statistiques, name='statistiques'),
    path('prediction-affluence/', views.prediction_affluence, name='prediction_affluence'),
    path('export/csv/', views.export_csv, name='export_csv'),
    path('export/excel/', views.export_excel, name='export_excel'),
    path('export/pdf/', views.export_pdf, name='export_pdf'),
]
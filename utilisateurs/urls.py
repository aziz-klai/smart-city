from django.urls import path
from django.contrib.auth.views import LoginView, LogoutView
from . import views

app_name = 'utilisateurs'
from . import views_recuperation as recuperation

urlpatterns = [
    path('mot-de-passe-oublie/', recuperation.oubli, name='oubli'),
    path('verification-otp/', recuperation.verification, name='verification_otp'),
    path('renvoyer-otp/', recuperation.renvoi, name='renvoyer_otp'),
    path('nouveau-mot-de-passe/', recuperation.nouveau, name='nouveau_mot_de_passe'),
    path('', LoginView.as_view(template_name='comptes/login.html'), name='connexion'),
    path('inscription/', views.inscription, name='inscription'),
    path('deconnexion/', LogoutView.as_view(), name='deconnexion'),
    path('activite-securite-ia/', views.activite_securite_ia, name='ia_dashboard'),
    path('alertes/compteur/', views.compteur_ia, name='compteur_ia'),
    path('activite-securite-ia/etat/', views.etat_ia, name='etat_ia'),
    path('activite-securite-ia/demo/', views.alerte_demo, name='alerte_demo'),
    path('alertes/', views.alertes_connexion, name='alertes'),
    path('alertes/<int:pk>/', views.detail_alerte, name='detail_alerte'),
    path('alertes/<int:pk>/traitement/', views.traiter_alerte, name='traiter_alerte'),
    path('activite-securite-ia/simulation/', views.simuler_connexion_inhabituelle, name='simuler_ia'),
    path('profil/', views.profil, name='profil'),
    path('profil/mot-de-passe/', views.mot_de_passe, name='mot_de_passe'),
    path('profil/desactiver/', views.desactiver_mon_compte, name='desactiver_mon_compte'),
    path('gestion/', views.liste, name='liste'),
    path('gestion/export/csv/', views.export_csv, name='export_csv'),
    path('gestion/export/excel/', views.export_excel, name='export_excel'),
    path('gestion/export/pdf/', views.export_pdf, name='export_pdf'),
    path('gestion/ajouter/', views.ajouter, name='ajouter'),
    path('gestion/<int:pk>/', views.detail, name='detail'),
    path('gestion/<int:pk>/modifier/', views.modifier, name='modifier'),
    path('gestion/<int:pk>/supprimer/', views.supprimer, name='supprimer'),
    path('gestion/<int:pk>/desactiver/', views.desactiver, name='desactiver'),
]

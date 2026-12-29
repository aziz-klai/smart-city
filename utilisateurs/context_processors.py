from .models import AlerteConnexion


def alertes_non_lues(request):
    if request.user.is_authenticated and request.user.is_staff:
        return {
            'alertes_non_lues': AlerteConnexion.objects.filter(
                lue=False,
                statut=AlerteConnexion.Statut.A_TRAITER,
            ).count(),
        }
    return {'alertes_non_lues': 0}

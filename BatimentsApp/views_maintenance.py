"""Maintenance prédictive et budget de travaux."""
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from .budget import planifier
from .forms import BudgetForm, InterventionForm
from .ia import ModeleIndisponible, analyser, charger_modele
from .models import Batiment, Intervention


def _batiments():
    return Batiment.objects.prefetch_related('interventions')


@login_required
@require_GET
def maintenance(request):
    try:
        analyses = analyser(_batiments())
        mesures = charger_modele()['mesures']
    except ModeleIndisponible:
        return render(request, 'Batiments/maintenance.html', {'indisponible': True})
    codes = [a['niveau']['code'] for a in analyses]
    return render(request, 'Batiments/maintenance.html', {
        'analyses': analyses,
        'mesures': mesures,
        'eleves': codes.count('eleve'),
        'moderes': codes.count('modere'),
        'faibles': codes.count('faible'),
        'moyenne': round(sum(a['risque'] for a in analyses) / len(analyses)) if analyses else 0,
    })


@login_required
@require_GET
def budget_travaux(request):
    form = BudgetForm(request.GET if 'budget' in request.GET else None)
    contexte = {'form': form}
    if form.is_valid():
        try:
            contexte['resultat'] = planifier(_batiments(), form.cleaned_data['budget'])
        except ModeleIndisponible:
            contexte['indisponible'] = True
    return render(request, 'Batiments/budget.html', contexte)


@login_required
@require_POST
def ajouter_intervention(request, pk):
    batiment = get_object_or_404(Batiment, pk=pk)
    form = InterventionForm(request.POST, instance=Intervention(batiment=batiment))
    if form.is_valid():
        form.save()
        messages.success(request, 'Intervention enregistrée. Le risque a été recalculé.')
        return redirect('Batiments:detail_batiment', pk=pk)
    return render(
        request, 'Batiments/detail.html',
        contexte_detail(batiment, form), status=400,
    )


@login_required
@require_POST
def supprimer_intervention(request, pk):
    intervention = get_object_or_404(Intervention, pk=pk)
    intervention.delete()
    messages.success(request, 'Intervention supprimée. Le risque a été recalculé.')
    return redirect('Batiments:detail_batiment', pk=intervention.batiment_id)


def contexte_detail(batiment, form=None):
    """Données de la fiche : risque, historique et formulaire d'intervention."""
    try:
        analyse = analyser([batiment])[0]
    except ModeleIndisponible:
        analyse = None
    return {
        'object': batiment,
        'analyse': analyse,
        'interventions': batiment.interventions.all(),
        'form': form or InterventionForm(),
    }

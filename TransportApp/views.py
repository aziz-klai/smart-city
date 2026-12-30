import csv
from datetime import datetime, time
from io import BytesIO
from xml.sax.saxutils import escape

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Case, Count, IntegerField, Q, Sum, Value, When
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404

from .affluence import (
    ErreurModeleAffluence,
    charger_modele_affluence,
    predire_affluence,
)
from .forms import PredictionAffluenceForm, TransportForm
from .models import Transport


# ---------- Détection des champs du modèle ----------
NOMS_CHAMPS = [f.name for f in Transport._meta.fields]


def _premier_champ(*candidats):
    for c in candidats:
        if c in NOMS_CHAMPS:
            return c
    return None


CHAMP_ETAT = _premier_champ('etat', 'statut')
CHAMP_TYPE = _premier_champ('type_vehicule')
CHAMP_JOUR = _premier_champ('jourdecirculation', 'jours', 'jour')
CHAMP_HEURE_DEPART = _premier_champ('heure_depart', 'heureDepart', 'heure_de_depart')


# ---------- Recherche + filtres + tri (US 5.5, 5.6, 5.7) ----------
def _transports_filtres(request):
    q = request.GET.get('q', '').strip()
    transports = Transport.objects.all()
    if q:
        transports = transports.filter(
            Q(numeroLigne__icontains=q) |
            Q(depart__icontains=q) |
            Q(destination__icontains=q) |
            Q(matricule_vehicule__icontains=q) |
            Q(type_vehicule__icontains=q) |
            Q(jourdecirculation__icontains=q)
        )
    for champ, parametre in (
        (CHAMP_ETAT, 'etat'),
        (CHAMP_TYPE, 'type_vehicule'),
    ):
        valeur = request.GET.get(parametre, '').strip()
        if champ and valeur:
            transports = transports.filter(**{f'{champ}__iexact': valeur})
    jour = request.GET.get('jour', '').strip()
    if jour:
        transports = transports.filter(jourdecirculation__icontains=jour)
    if request.GET.get('tri') == 'heure' and CHAMP_HEURE_DEPART:
        return transports.order_by(CHAMP_HEURE_DEPART, 'numeroLigne')
    if q:
        transports = transports.annotate(
            pertinence=Case(
                When(numeroLigne__icontains=q, then=Value(0)),
                When(
                    Q(depart__icontains=q) | Q(destination__icontains=q),
                    then=Value(1),
                ),
                default=Value(2),
                output_field=IntegerField(),
            ),
        )
        return transports.order_by('pertinence', 'numeroLigne')
    return transports.order_by('numeroLigne')


def _choix(champ):
    """Retourne [(valeur, libellé)] à partir des choix du champ, sinon des valeurs existantes."""
    if not champ:
        return []
    field = Transport._meta.get_field(champ)
    if field.choices:
        return list(field.flatchoices)
    valeurs = Transport.objects.values_list(champ, flat=True).distinct().order_by(champ)
    return [(v, v) for v in valeurs if v]


def _statistiques_transports(transports):
    total = transports.count()
    capacite_totale = transports.aggregate(total=Sum('capacite'))['total'] or 0
    repartition_etats = list(
        transports.values('etat').annotate(nombre=Count('pk')).order_by('etat')
    )
    repartition_types = list(
        transports.values('type_vehicule')
        .annotate(nombre=Count('pk'))
        .order_by('type_vehicule')
    )

    def preparer_donut(groupes, champ, choix):
        libelles = dict(choix)
        couleurs = ('#2563eb', '#16a34a', '#f59e0b', '#8b5cf6', '#ef4444', '#0891b2')
        decalage = 0
        resultat = []
        for index, groupe in enumerate(groupes):
            pourcentage = groupe['nombre'] / total * 100 if total else 0
            resultat.append({
                'libelle': libelles.get(groupe[champ]) or groupe[champ] or 'Non renseigné',
                'nombre': groupe['nombre'],
                'pourcentage': pourcentage,
                'decalage': decalage,
                'couleur': couleurs[index % len(couleurs)],
            })
            decalage += pourcentage
        return resultat

    comptage_jours = {}
    for jours in transports.values_list('jourdecirculation', flat=True):
        for jour in set((jours or '').split(',')):
            if jour:
                comptage_jours[jour] = comptage_jours.get(jour, 0) + 1
    ordre_jours = dict(
        (jour, index) for index, (jour, _) in enumerate(Transport.JOUR_CIRCULATION_CHOICES)
    )
    libelles_jours = dict(Transport.JOUR_CIRCULATION_CHOICES)
    maximum_jour = max(comptage_jours.values(), default=0)
    jours = [
        {
            'libelle': libelles_jours.get(jour, jour),
            'nombre': nombre,
            'pourcentage': nombre / maximum_jour * 100 if maximum_jour else 0,
        }
        for jour, nombre in sorted(
            comptage_jours.items(),
            key=lambda element: ordre_jours.get(element[0], len(ordre_jours)),
        )
    ]
    return {
        'total': total,
        'disponibles': transports.filter(etat='disponible').count(),
        'maintenance': transports.filter(etat='maintenance').count(),
        'capacite_totale': capacite_totale,
        'etats': preparer_donut(
            repartition_etats, 'etat', Transport.ETAT_CHOICES,
        ),
        'types': preparer_donut(
            repartition_types, 'type_vehicule', Transport.TYPE_VEHICULE_CHOICES,
        ),
        'jours': jours,
    }


# ---------- Liste avec pagination (US 5.8) ----------
@login_required
def liste_transports(request):
    transports_filtres = _transports_filtres(request)
    statistiques_liste = _statistiques_transports(transports_filtres)
    page = Paginator(transports_filtres, 10).get_page(request.GET.get('page'))
    parametres = request.GET.copy()
    parametres.pop('page', None)
    contexte = {
        'transports': page,
        'page': page,
        'total': page.paginator.count,
        'q': request.GET.get('q', '').strip(),
        'etat': request.GET.get('etat', ''),
        'type_vehicule': request.GET.get('type_vehicule', ''),
        'jour': request.GET.get('jour', ''),
        'tri': request.GET.get('tri', ''),
        'etats': _choix(CHAMP_ETAT),
        'types': _choix(CHAMP_TYPE),
        'jours': Transport.JOUR_CIRCULATION_CHOICES,
        'querystring': parametres.urlencode(),
        'statistiques': statistiques_liste,
        'charts_donut': [
            ('Répartition par état', statistiques_liste['etats']),
            ('Répartition par type de véhicule', statistiques_liste['types']),
        ],
    }
    return render(request, 'transport/liste.html', contexte)


@login_required
def detail_transport(request, id):
    transport = get_object_or_404(Transport, id=id)
    return render(request, 'transport/detail.html', {'transport': transport})


@login_required
def ajouter_transport(request):
    form = TransportForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Transport ajouté avec succès.")
        return redirect('Transport:liste_transports')
    return render(request, 'transport/form.html', {'form': form, 'titre': 'Ajouter un transport', 'modifier': False})


@login_required
def modifier_transport(request, id):
    transport = get_object_or_404(Transport, id=id)
    form = TransportForm(request.POST or None, instance=transport)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, "Transport modifié avec succès.")
        return redirect('Transport:liste_transports')
    return render(request, 'transport/form.html', {'form': form, 'titre': 'Modifier le transport', 'modifier': True})


@login_required
def supprimer_transport(request, id):
    transport = get_object_or_404(Transport, id=id)
    if request.method == 'POST':
        transport.delete()
        messages.success(request, "Transport supprimé.")
        return redirect('Transport:liste_transports')
    return render(request, 'transport/confirmer_suppression.html', {'transport': transport})


# ---------- Exports (US 5.10) ----------
def _donnees_export(request):
    colonnes = [f for f in Transport._meta.fields if f.name != 'id']
    entetes = [str(f.verbose_name).capitalize() for f in colonnes]
    lignes = []
    for t in _transports_filtres(request):
        ligne = []
        for f in colonnes:
            valeur = getattr(t, f.name)
            if f.choices:
                valeur = getattr(t, f'get_{f.name}_display')()
            if valeur is None:
                valeur = ''
            elif not isinstance(valeur, (int, float)):
                valeur = str(valeur)
            ligne.append(valeur)
        lignes.append(ligne)
    return entetes, lignes


@login_required
def export_csv(request):
    entetes, lignes = _donnees_export(request)
    reponse = HttpResponse(content_type='text/csv; charset=utf-8')
    reponse['Content-Disposition'] = 'attachment; filename="transports.csv"'
    reponse.write('\ufeff')  # pour que Excel lise bien les accents
    writer = csv.writer(reponse, delimiter=';')
    writer.writerow(entetes)
    writer.writerows(lignes)
    return reponse


@login_required
def export_excel(request):
    from openpyxl import Workbook
    from openpyxl.styles import Font

    entetes, lignes = _donnees_export(request)
    wb = Workbook()
    ws = wb.active
    ws.title = 'Transports'
    ws.append(entetes)
    for cellule in ws[1]:
        cellule.font = Font(bold=True)
    for ligne in lignes:
        ws.append(ligne)
    for colonne in ws.columns:
        largeur = max(len(str(c.value or '')) for c in colonne)
        ws.column_dimensions[colonne[0].column_letter].width = min(largeur + 2, 40)
    reponse = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    reponse['Content-Disposition'] = 'attachment; filename="transports.xlsx"'
    wb.save(reponse)
    return reponse


@login_required
def export_pdf(request):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    entetes, lignes = _donnees_export(request)
    buffer = BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=18,
        rightMargin=18,
        topMargin=36,
        bottomMargin=36,
    )
    styles = getSampleStyleSheet()
    style_cellule = ParagraphStyle(
        'CelluleTransport',
        parent=styles['BodyText'],
        fontSize=6,
        leading=7,
        spaceAfter=0,
    )
    style_entete = ParagraphStyle(
        'EnteteTransport',
        parent=style_cellule,
        textColor=colors.white,
        fontName='Helvetica-Bold',
    )
    contenu = [
        Paragraph('Rapport des transports', styles['Title']),
        Spacer(1, 12),
        Paragraph(f"Généré le {datetime.now():%d/%m/%Y à %H:%M}", styles['Normal']),
        Spacer(1, 12),
    ]
    tableau = Table(
        [
            [Paragraph(escape(entete), style_entete) for entete in entetes],
            *[
                [Paragraph(escape(str(valeur)), style_cellule) for valeur in ligne]
                for ligne in lignes
            ],
        ],
        repeatRows=1,
        colWidths=[document.width / len(entetes)] * len(entetes),
    )
    tableau.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1f4e78')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#eef3f8')]),
    ]))
    contenu.append(tableau)
    document.build(contenu)

    reponse = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    reponse['Content-Disposition'] = 'attachment; filename="transports.pdf"'
    return reponse


@login_required
def prediction_affluence(request):
    form = PredictionAffluenceForm(request.GET if request.GET else None)
    erreur = ''
    prediction = None

    if form.is_bound and form.is_valid():
        try:
            modele = charger_modele_affluence()
            if modele is None:
                erreur = 'Le modèle de prédiction est introuvable.'
            else:
                transport = Transport(
                    jourdecirculation=form.cleaned_data['jour'],
                    heure_depart=time.fromisoformat(form.cleaned_data['heure']),
                    type_vehicule=form.cleaned_data['type_vehicule'],
                )
                prediction = predire_affluence(modele, transport)[0]
                prediction['heure'] = form.cleaned_data['heure']
                prediction['type_vehicule'] = dict(
                    Transport.TYPE_VEHICULE_CHOICES,
                )[form.cleaned_data['type_vehicule']]
        except ErreurModeleAffluence as erreur_modele:
            erreur = str(erreur_modele)

    return render(request, 'transport/prediction_affluence.html', {
        'form': form,
        'erreur': erreur,
        'prediction': prediction,
    })
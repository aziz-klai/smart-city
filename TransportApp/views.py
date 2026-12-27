import csv
from datetime import datetime, timedelta
from io import BytesIO
from xml.sax.saxutils import escape

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Avg, Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.utils import timezone

from .affluence import caracteristiques_prediction, charger_modele_affluence
from .forms import TransportForm
from .models import HistoriqueTrajet, Transport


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


# ---------- Liste avec pagination (US 5.8) ----------
@login_required
def liste_transports(request):
    transports_filtres = _transports_filtres(request)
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
def statistiques(request):
    transports = _transports_filtres(request)

    def repartition(champ):
        choix = dict(Transport._meta.get_field(champ).flatchoices)
        groupes = transports.values(champ).annotate(nombre=Count('pk')).order_by(champ)
        return [
            {
                'libelle': choix.get(groupe[champ]) or groupe[champ] or 'Non renseigné',
                'nombre': groupe['nombre'],
            }
            for groupe in groupes
        ]

    capacite = transports.aggregate(total=Sum('capacite'), moyenne=Avg('capacite'))
    repartition_jours = {}
    for jours in transports.values_list(CHAMP_JOUR, flat=True):
        for jour in set((jours or '').split(',')):
            if jour:
                repartition_jours[jour] = repartition_jours.get(jour, 0) + 1
    libelles_jours = dict(Transport.JOUR_CIRCULATION_CHOICES)
    repartition_lignes = [
        {
            'libelle': groupe['numeroLigne'],
            'nombre': groupe['nombre'],
        }
        for groupe in transports.values('numeroLigne')
        .annotate(nombre=Count('pk'))
        .order_by('numeroLigne')
    ]
    return render(request, 'transport/statistiques.html', {
        'total': transports.count(),
        'capacite_totale': capacite['total'] or 0,
        'capacite_moyenne': capacite['moyenne'] or 0,
        'etats': repartition(CHAMP_ETAT),
        'types': repartition(CHAMP_TYPE),
        'jours': [
            {
                'libelle': libelles_jours.get(jour, jour),
                'nombre': nombre,
            }
            for jour, nombre in sorted(repartition_jours.items())
        ],
        'lignes': repartition_lignes,
    })


@login_required
def prediction_affluence(request):
    jours = Transport.JOUR_CIRCULATION_CHOICES
    index_jours = {jour: index for index, (jour, _) in enumerate(jours)}
    lignes = list(
        Transport.objects.exclude(etat='hors_service')
        .values_list('numeroLigne', flat=True)
        .distinct()
        .order_by('numeroLigne')
    )
    ligne_selectionnee = request.GET.get('ligne', '').strip()
    jour_selectionne = request.GET.get('jour', '').strip()
    erreur = ''
    predictions = []

    if ligne_selectionnee or jour_selectionne:
        if not ligne_selectionnee or not jour_selectionne:
            erreur = 'Sélectionnez une ligne et un jour pour afficher la prédiction.'
        elif ligne_selectionnee.casefold() not in {ligne.casefold() for ligne in lignes}:
            erreur = 'La ligne sélectionnée est inconnue ou hors service.'
        elif jour_selectionne not in index_jours:
            erreur = 'Le jour sélectionné est invalide.'
        elif not HistoriqueTrajet.objects.filter(
            numero_ligne__iexact=ligne_selectionnee,
        ).exists():
            erreur = 'Aucune donnée historique disponible pour cette ligne.'
        else:
            modele = charger_modele_affluence()
            if modele is None:
                erreur = (
                    'Le modèle de prédiction n’est pas encore entraîné. '
                    'Exécutez la commande « entrainer_affluence ».'
                )
            else:
                aujourd_hui = timezone.localdate()
                jours_avant_depart = (
                    index_jours[jour_selectionne] - aujourd_hui.weekday()
                ) % 7
                date_prediction = aujourd_hui + timedelta(days=jours_avant_depart)
                historiques = list(
                    HistoriqueTrajet.objects.filter(date__lt=date_prediction)
                    .order_by('date', 'heure', 'pk')
                )
                departs = [
                    transport
                    for transport in Transport.objects.filter(
                        numeroLigne__iexact=ligne_selectionnee,
                    ).exclude(etat='hors_service').exclude(heure_depart__isnull=True)
                    .order_by('heure_depart', 'pk')
                    if jour_selectionne in transport.liste_jours
                ]
                if not departs:
                    erreur = 'Aucun départ n’est programmé pour cette ligne et ce jour.'
                else:
                    caracteristiques = [
                        caracteristiques_prediction(
                            historiques,
                            transport.numeroLigne,
                            transport.destination,
                            date_prediction,
                            transport.heure_depart,
                        )
                        for transport in departs
                    ]
                    taux_previsionnes = modele['pipeline'].predict(caracteristiques)
                    for transport, taux in zip(departs, taux_previsionnes):
                        taux = min(1.0, max(0.0, float(taux)))
                        if taux < 0.5:
                            niveau = 'Faible'
                            classe = 'faible'
                        elif taux <= 0.8:
                            niveau = 'Moyenne'
                            classe = 'moyenne'
                        else:
                            niveau = 'Forte'
                            classe = 'forte'
                        predictions.append({
                            'transport': transport,
                            'taux': taux,
                            'pourcentage': taux * 100,
                            'niveau': niveau,
                            'classe': classe,
                            'forte_affluence': taux > 0.8,
                        })

    return render(request, 'transport/prediction_affluence.html', {
        'lignes': lignes,
        'jours': jours,
        'ligne_selectionnee': ligne_selectionnee,
        'jour_selectionne': jour_selectionne,
        'erreur': erreur,
        'predictions': predictions,
    })
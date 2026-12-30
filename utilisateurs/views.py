import csv
import logging
from functools import wraps
from io import BytesIO
from xml.sax.saxutils import escape

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.core.exceptions import PermissionDenied
from django.utils.functional import SimpleLazyObject
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST
from uuid import uuid4
from .context_processors import alertes_non_lues
from django.http import Http404, HttpResponse, HttpResponseBadRequest, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .forms import (
    CreationUtilisateurForm,
    InscriptionUtilisateurForm,
    ModificationUtilisateurForm,
    InformationsUtilisateurForm,
)
from .models import AlerteConnexion, JournalConnexion, Utilisateur
from .services.recuperation import apres_changement
from .services.ia import ModeleIAIndisponible
from .services.ia.calendrier import TUNIS
from .services.ia.demo import (
    charger_evenements_demo,
    simuler_connexion_inhabituelle as executer_simulation,
)
from django.http import JsonResponse
from .services.ia.dashboard import incidents, securite_demo
from .services.ia.security import bilan, nom_profil
from .services.ia.storage import charger_modele


AGE_GROUPS = (
    ('18-25', 18, 25, '#0d9488'),
    ('26-35', 26, 35, '#0ea5e9'),
    ('36-49', 36, 49, '#f59e0b'),
    ('50+', 50, None, '#64748b'),
)

EXPORT_HEADERS = (
    'Nom',
    'Prénom',
    'Adresse e-mail',
    'Téléphone',
    'Date de naissance',
    'Âge',
    'Rôle',
    'Statut',
    'Créé le',
)

logger = logging.getLogger(__name__)


def administrateur_requis(view):
    @login_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied('Accès réservé aux administrateurs.')
        return view(request, *args, **kwargs)
    return wrapper


def _date_anniversaire(today, age):
    try:
        return today.replace(year=today.year - age)
    except ValueError:
        return today.replace(year=today.year - age, month=2, day=28)


def _age_a_la_date(date_naissance, today):
    if not date_naissance:
        return None
    return today.year - date_naissance.year - (
        (today.month, today.day) < (date_naissance.month, date_naissance.day)
    )


def _verrouiller_administrateurs_actifs():
    return list(
        Utilisateur.objects.select_for_update()
        .filter(is_staff=True, is_active=True)
        .order_by('pk')
        .values_list('pk', flat=True)
    )


def _est_dernier_administrateur_actif(utilisateur, administrateurs_actifs):
    return (
        utilisateur.pk in administrateurs_actifs
        and len(administrateurs_actifs) == 1
    )


def utilisateurs_filtres(request):
    utilisateurs = Utilisateur.objects.all()
    recherche = request.GET.get('q', '').strip()
    if recherche:
        utilisateurs = utilisateurs.filter(
            Q(nom__icontains=recherche)
            | Q(prenom__icontains=recherche)
            | Q(email__icontains=recherche)
        )

    statut = request.GET.get('statut')
    if statut == 'actif':
        utilisateurs = utilisateurs.filter(is_active=True)
    elif statut == 'inactif':
        utilisateurs = utilisateurs.filter(is_active=False)

    age = request.GET.get('age')
    today = timezone.localdate()
    for label, minimum, maximum, _ in AGE_GROUPS:
        if age == label:
            utilisateurs = utilisateurs.filter(
                date_naissance__lte=_date_anniversaire(today, minimum)
            )
            if maximum is not None:
                utilisateurs = utilisateurs.filter(
                    date_naissance__gt=_date_anniversaire(today, maximum + 1)
                )
            break

    tris = {
        'nom': ('nom', 'prenom', 'pk'),
        '-nom': ('-nom', '-prenom', 'pk'),
        '-date_joined': ('-date_joined', 'pk'),
        'date_naissance': ('date_naissance', 'pk'),
    }
    return utilisateurs.order_by(
        *tris.get(request.GET.get('tri'), ('nom', 'prenom', 'pk'))
    )


def statistiques_utilisateurs():
    tous = Utilisateur.objects.all()
    aujourd_hui = timezone.localdate()
    dates_naissance = list(tous.values_list('date_naissance', flat=True))
    ages = [
        age
        for date_naissance in dates_naissance
        if (age := _age_a_la_date(date_naissance, aujourd_hui)) is not None
    ]
    ages_valides = [age for age in ages if age >= 18]
    ages_non_conformes = sum(age < 18 for age in ages)
    ages_non_renseignes = sum(date_naissance is None for date_naissance in dates_naissance)

    def repartition(elements, total):
        return [
            {
                'label': label,
                'count': count,
                'pct': round(count * 100 / total, 1) if total else 0,
                'couleur': couleur,
            }
            for label, count, couleur in elements
        ]

    groupes_age = []
    for label, minimum, maximum, couleur in AGE_GROUPS:
        count = sum(
            minimum <= age and (maximum is None or age <= maximum)
            for age in ages_valides
        )
        groupes_age.append((label, count, couleur))
    groupes_age.extend(
        (
            ('Non renseigné', ages_non_renseignes, '#94a3b8'),
            ('Données non conformes', ages_non_conformes, '#dc2626'),
        )
    )
    total = tous.count()
    repartition_age = repartition(groupes_age, total)
    decalage_donut = 0
    for groupe in repartition_age:
        groupe['donut_pct'] = (
            groupe['count'] * 100 / total if total else 0
        )
        groupe['donut_offset'] = decalage_donut
        decalage_donut += groupe['donut_pct']

    actifs = tous.filter(is_active=True).count()
    inactifs = total - actifs
    administrateurs = tous.filter(is_staff=True).count()
    agents = total - administrateurs
    return {
        'total': total,
        'actifs': actifs,
        'inactifs': inactifs,
        'administrateurs': administrateurs,
        'agents': agents,
        'age_moyen': round(sum(ages_valides) / len(ages_valides))
        if ages_valides
        else '—',
        'repartition': repartition_age,
        'repartition_statut': repartition(
            (
                ('Actifs', actifs, '#16a34a'),
                ('Inactifs', inactifs, '#64748b'),
            ),
            total,
        ),
        'repartition_role': repartition(
            (
                ('Agents municipaux', agents, '#2563eb'),
                ('Administrateurs', administrateurs, '#7c3aed'),
            ),
            total,
        ),
    }


def inscription(request):
    if request.user.is_authenticated:
        return redirect('Evenement:liste_evenement')
    form = InscriptionUtilisateurForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Votre compte a été créé. Vous pouvez maintenant vous connecter.')
        return redirect('utilisateurs:connexion')
    return render(request, 'comptes/inscription.html', {'form': form})


def contexte_liste(request, formulaire=None):
    utilisateurs = utilisateurs_filtres(request)
    parametres_pagination = request.GET.copy()
    parametres_pagination.pop('page', None)
    parametres_export = request.GET.copy()
    parametres_export.pop('page', None)
    return {
        'page_obj': Paginator(utilisateurs, 10).get_page(request.GET.get('page')),
        'stats': statistiques_utilisateurs(),
        'form': formulaire or CreationUtilisateurForm(),
        'pagination_query': parametres_pagination.urlencode()
        + ('&' if parametres_pagination else ''),
        'export_query': parametres_export.urlencode(),
    }


@administrateur_requis
def liste(request):
    return render(request, 'utilisateurs/liste.html', contexte_liste(request))


def lignes_export(utilisateurs):
    for utilisateur in utilisateurs.iterator():
        yield (
            utilisateur.nom,
            utilisateur.prenom,
            utilisateur.email,
            utilisateur.telephone,
            utilisateur.date_naissance.strftime('%d/%m/%Y')
            if utilisateur.date_naissance
            else '',
            utilisateur.age if utilisateur.age is not None else '',
            'Administrateur' if utilisateur.is_staff else 'Agent municipal',
            utilisateur.get_statut_display(),
            timezone.localtime(utilisateur.date_joined).strftime('%d/%m/%Y %H:%M'),
        )


def _valeur_tableur(valeur):
    if isinstance(valeur, str) and valeur.startswith(('=', '+', '-', '@')):
        return "'" + valeur
    return valeur


@administrateur_requis
def export_csv(request):
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="utilisateurs.csv"'
    response.write('\ufeff')
    writer = csv.writer(response)
    writer.writerow(EXPORT_HEADERS)
    writer.writerows(
        tuple(_valeur_tableur(value) for value in row)
        for row in lignes_export(utilisateurs_filtres(request))
    )
    return response


@administrateur_requis
def export_excel(request):
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.title = 'Utilisateurs'
    worksheet.freeze_panes = 'A2'
    worksheet.auto_filter.ref = 'A1:I1'
    worksheet.append(EXPORT_HEADERS)

    header_fill = PatternFill(fill_type='solid', fgColor='0D9488')
    for cell in worksheet[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal='center')

    for index, width in enumerate((20, 20, 34, 20, 20, 10, 23, 16, 22), start=1):
        column = worksheet.cell(row=1, column=index).column_letter
        worksheet.column_dimensions[column].width = width

    for row in lignes_export(utilisateurs_filtres(request)):
        worksheet.append(tuple(_valeur_tableur(value) for value in row))
    if worksheet.max_row > 1:
        worksheet.auto_filter.ref = f'A1:I{worksheet.max_row}'

    fichier = BytesIO()
    workbook.save(fichier)
    response = HttpResponse(
        fichier.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="utilisateurs.xlsx"'
    return response


@administrateur_requis
def export_pdf(request):
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name='EnTeteTableau',
            parent=styles['BodyText'],
            fontName='Helvetica-Bold',
            fontSize=7,
            leading=8,
            textColor=colors.white,
            alignment=TA_LEFT,
        )
    )
    styles.add(
        ParagraphStyle(
            name='CelluleTableau',
            parent=styles['BodyText'],
            fontSize=7,
            leading=8,
            alignment=TA_LEFT,
        )
    )
    styles.add(
        ParagraphStyle(
            name='TitreRapport',
            parent=styles['Title'],
            textColor=colors.HexColor('#0f766e'),
            alignment=TA_LEFT,
        )
    )

    date_generation = timezone.localdate().strftime('%d/%m/%Y')
    entetes = [Paragraph(header, styles['EnTeteTableau']) for header in EXPORT_HEADERS]
    lignes = [entetes]
    lignes.extend(
        [Paragraph(escape(str(value)), styles['CelluleTableau']) for value in row]
        for row in lignes_export(utilisateurs_filtres(request))
    )
    tableau = Table(
        lignes,
        colWidths=(
            23 * mm,
            23 * mm,
            43 * mm,
            28 * mm,
            22 * mm,
            10 * mm,
            31 * mm,
            20 * mm,
            34 * mm,
        ),
        repeatRows=1,
        hAlign='LEFT',
    )
    tableau.setStyle(
        TableStyle(
            [
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0d9488')),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), (colors.white, colors.HexColor('#f3f6fa'))),
                ('GRID', (0, 0), (-1, -1), 0.25, colors.HexColor('#dbe3eb')),
                ('VALIGN', (0, 0), (-1, -1), 'TOP'),
                ('LEFTPADDING', (0, 0), (-1, -1), 4),
                ('RIGHTPADDING', (0, 0), (-1, -1), 4),
                ('TOPPADDING', (0, 0), (-1, -1), 5),
                ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ]
        )
    )

    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="utilisateurs.pdf"'
    document = SimpleDocTemplate(
        response,
        pagesize=landscape(A4),
        rightMargin=12 * mm,
        leftMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title='Rapport des utilisateurs',
        author='Smart City',
    )
    document.build(
        [
            Paragraph('Rapport des utilisateurs', styles['TitreRapport']),
            Paragraph(f'Date de génération : {date_generation}', styles['Normal']),
            Spacer(1, 8 * mm),
            tableau,
        ]
    )
    return response


@administrateur_requis
def ajouter(request):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    form = CreationUtilisateurForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, 'Utilisateur créé avec succès.')
        return redirect('utilisateurs:liste')
    return render(request, 'utilisateurs/liste.html', contexte_liste(request, form), status=400)


@administrateur_requis
def detail(request, pk):
    user_obj = get_object_or_404(Utilisateur, pk=pk)
    return render(request, 'utilisateurs/detail.html', {'user_obj': user_obj})


@administrateur_requis
def modifier(request, pk):
    user_obj = get_object_or_404(Utilisateur, pk=pk)
    form = ModificationUtilisateurForm(request.POST or None, instance=user_obj)
    if request.method == 'POST':
        with transaction.atomic():
            administrateurs_actifs = _verrouiller_administrateurs_actifs()
            user_obj = get_object_or_404(
                Utilisateur.objects.select_for_update(),
                pk=pk,
            )
            form = ModificationUtilisateurForm(
                request.POST,
                instance=user_obj,
            )
            if form.is_valid():
                new_is_staff = form.cleaned_data['role'] == 'admin'
                new_is_active = form.cleaned_data['statut'] == 'actif'
                quitte_role_admin = not new_is_staff or not new_is_active
                dernier_admin = (
                    user_obj.is_staff
                    and user_obj.is_active
                    and quitte_role_admin
                    and _est_dernier_administrateur_actif(
                        user_obj,
                        administrateurs_actifs,
                    )
                )
                if dernier_admin:
                    form.add_error(
                        None,
                        'Vous ne pouvez pas retirer, désactiver ou rétrograder '
                        'le dernier administrateur actif.',
                    )
                elif user_obj.pk == request.user.pk and quitte_role_admin:
                    form.add_error(
                        None,
                        'Vous ne pouvez pas désactiver ou rétrograder votre '
                        'propre compte administrateur.',
                    )
                else:
                    form.save()
                    messages.success(request, 'Utilisateur modifié avec succès.')
                    return redirect('utilisateurs:liste')
    return render(request, 'utilisateurs/modifier.html', {'form': form, 'user_obj': user_obj})


@administrateur_requis
def supprimer(request, pk):
    user_obj = get_object_or_404(Utilisateur, pk=pk)
    if user_obj.pk == request.user.pk and request.method != 'POST':
        messages.error(request, 'Vous ne pouvez pas supprimer votre propre compte.')
        return redirect('utilisateurs:liste')
    if request.method == 'POST':
        with transaction.atomic():
            administrateurs_actifs = _verrouiller_administrateurs_actifs()
            user_obj = get_object_or_404(
                Utilisateur.objects.select_for_update(),
                pk=pk,
            )
            if (
                user_obj.is_staff
                and user_obj.is_active
                and _est_dernier_administrateur_actif(
                    user_obj,
                    administrateurs_actifs,
                )
            ):
                messages.error(
                    request,
                    'Vous ne pouvez pas supprimer le dernier administrateur actif.',
                )
            elif user_obj.pk == request.user.pk:
                messages.error(request, 'Vous ne pouvez pas supprimer votre propre compte.')
            else:
                user_obj.delete()
                messages.success(request, 'Compte supprimé avec succès.')
        return redirect('utilisateurs:liste')
    return render(request, 'utilisateurs/supprimer.html', {'user_obj': user_obj})


@administrateur_requis
def desactiver(request, pk):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    with transaction.atomic():
        administrateurs_actifs = _verrouiller_administrateurs_actifs()
        user_obj = get_object_or_404(
            Utilisateur.objects.select_for_update(),
            pk=pk,
        )
        if (
            user_obj.is_staff
            and user_obj.is_active
            and _est_dernier_administrateur_actif(
                user_obj,
                administrateurs_actifs,
            )
        ):
            messages.error(
                request,
                'Vous ne pouvez pas désactiver le dernier administrateur actif.',
            )
        elif user_obj.pk == request.user.pk:
            messages.error(request, 'Vous ne pouvez pas désactiver votre propre compte.')
        else:
            user_obj.is_active = False
            user_obj.save(update_fields=['is_active'])
            messages.success(request, 'Compte désactivé.')
    return redirect('utilisateurs:liste')


@login_required
def profil(request):
    form = InformationsUtilisateurForm(request.POST or None, instance=request.user)
    if request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Votre profil a été mis à jour.')
        return redirect('utilisateurs:profil')
    return render(request, 'comptes/profil.html', {'form': form})


@login_required
def mot_de_passe(request):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    form = PasswordChangeForm(request.user, request.POST)
    if form.is_valid():
        with transaction.atomic():
            user = form.save()
            apres_changement(user)
        update_session_auth_hash(request, user)
        messages.success(request, 'Votre mot de passe a été modifié.')
    else:
        messages.error(request, 'Mot de passe non modifié : ' + ' '.join(str(e) for errors in form.errors.values() for e in errors))
    return redirect('utilisateurs:profil')


@login_required
def desactiver_mon_compte(request):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    with transaction.atomic():
        administrateurs_actifs = _verrouiller_administrateurs_actifs()
        utilisateur = get_object_or_404(
            Utilisateur.objects.select_for_update(),
            pk=request.user.pk,
        )
        if (
            utilisateur.is_staff
            and utilisateur.is_active
            and _est_dernier_administrateur_actif(
                utilisateur,
                administrateurs_actifs,
            )
        ):
            messages.error(
                request,
                'Vous ne pouvez pas désactiver le dernier administrateur actif.',
            )
            return redirect('utilisateurs:profil')
        utilisateur.is_active = False
        utilisateur.save(update_fields=['is_active'])
    logout(request)
    return redirect('utilisateurs:connexion')


def _evenements_reels():
    return [
        {
            'analyse': entree.score_anomalie is not None,
            'date_heure': entree.date_heure,
            'succes': entree.succes,
            'navigateur': entree.navigateur,
            'ip_pseudonym': entree.adresse_ip_pseudonymisee,
            'echecs_recents': entree.echecs_recents,
            'profil_id': str(entree.utilisateur_id or f'inconnu-{entree.pk}'),
        }
        for entree in JournalConnexion.objects.only(
            'utilisateur_id', 'date_heure', 'succes', 'score_anomalie',
            'navigateur', 'adresse_ip_pseudonymisee', 'echecs_recents',
        ).order_by('date_heure', 'pk').iterator()
    ]


def _ligne_alerte_reelle(alerte):
    utilisateur = alerte.utilisateur
    return {
        'profil_id': str(alerte.connexion.utilisateur_id or f'inconnu-{alerte.connexion_id}'),
        'date_heure': alerte.connexion.date_heure,
        'identifiant': (f'{utilisateur.prenom} {utilisateur.nom}'.strip() or utilisateur.email) if utilisateur else 'Utilisateur inconnu',
        'statut': alerte.get_statut_display(),
        'succes': alerte.connexion.succes,
        'navigateur': alerte.connexion.navigateur,
        'ip': alerte.connexion.adresse_ip_pseudonymisee,
        'echecs': alerte.connexion.echecs_recents,
        'indices': alerte.indices,
        'niveau_risque': alerte.niveau_risque,
        'url': 'utilisateurs:detail_alerte',
        'pk': alerte.pk,
        'source_modele': alerte.connexion.source_modele,
    }


@administrateur_requis
@timezone.override(TUNIS)
def activite_securite_ia(request):
    source = request.GET.get('source') or (request.session.get('ia_source', 'reel') if settings.AI_DEMO_MODE else 'reel')
    periode = request.GET.get('periode', 'tout')
    if source not in ('demo', 'reel') or periode not in ('tout', '1', '7', '30'):
        return HttpResponseBadRequest('Filtre invalide.')
    demo = source == 'demo'
    if demo and not settings.AI_DEMO_MODE:
        raise Http404
    if request.session.get('ia_source') != source:
        request.session['ia_source'] = source
    maintenant = timezone.now().astimezone(TUNIS)
    evenements, groupes, dates, profils = [], [], [], []
    indisponible = False
    if demo:
        try:
            evenements = charger_evenements_demo()
            cache = securite_demo(charger_modele('anomalie', 'demo'), evenements)
            groupes, dates = cache['groupes'], cache['dates']
            profils = [(p, nom_profil(p)) for p in cache['profils_demo']]
        except (FileNotFoundError, ModeleIAIndisponible):
            indisponible = True
    else:
        evenements = _evenements_reels()
        dates = [e['date_heure'] for e in evenements if e['analyse']]
        alertes = AlerteConnexion.objects.select_related('connexion', 'utilisateur').filter(
            connexion__date_heure__lte=maintenant
        ).defer('utilisateur__password')
        lignes = [_ligne_alerte_reelle(a) for a in alertes]
        if lignes:
            groupes = incidents(evenements, lignes, False)

    contexte = bilan(dates, groupes, maintenant, periode, demo,
                     request.session.get('ia_essais', []) if demo else [])
    contexte.update(
        mode_demo=demo, source=source, mode_demo_actif=settings.AI_DEMO_MODE,
        periode=periode, profils_demo=profils, indisponible=indisponible,
        page=Paginator(contexte.pop('groupes'), 5).get_page(request.GET.get('page')),
    )
    def total_jour(succes):
        return sum(e['succes'] == succes and e['date_heure'].astimezone(TUNIS).date() == maintenant.date()
                   for e in evenements)
    contexte['connexions_reussies'] = SimpleLazyObject(lambda: total_jour(True))
    contexte['tentatives_echouees'] = SimpleLazyObject(lambda: total_jour(False))
    return render(request, 'utilisateurs/activite_securite_ia.html', contexte)


@administrateur_requis
@timezone.override(TUNIS)
def alertes_connexion(request):
    alertes = AlerteConnexion.objects.select_related(
        'connexion',
        'utilisateur',
        'traitee_par',
    ).order_by('-creee_le')
    return render(request, 'utilisateurs/alertes.html', {'alertes': alertes})


@administrateur_requis
@timezone.override(TUNIS)
def detail_alerte(request, pk):
    alerte = get_object_or_404(
        AlerteConnexion.objects.select_related('connexion', 'utilisateur', 'traitee_par'),
        pk=pk,
    )
    if not alerte.lue:
        alerte.lue = True
        alerte.save(update_fields=('lue',))
    return render(request, 'utilisateurs/detail_alerte.html', {'alerte': alerte})


@administrateur_requis
def traiter_alerte(request, pk):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    alerte = get_object_or_404(AlerteConnexion, pk=pk)
    statut = request.POST.get('statut')
    if statut not in (
        AlerteConnexion.Statut.CONFIRMEE,
        AlerteConnexion.Statut.FAUSSE_ALERTE,
        AlerteConnexion.Statut.TRAITEE,
    ):
        return HttpResponseBadRequest('Statut de traitement invalide.')
    modifie = AlerteConnexion.objects.filter(pk=pk, statut=AlerteConnexion.Statut.A_TRAITER).update(
        statut=statut, lue=True, traitee_le=timezone.now(), traitee_par=request.user)
    if not modifie:
        return JsonResponse({'erreur': 'Alerte déjà traitée.'}, status=409)
    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'message': AlerteConnexion.Statut(statut).label})
    messages.success(request, 'Le statut de l’alerte a été mis à jour.')
    return redirect('utilisateurs:detail_alerte', pk=alerte.pk)


@administrateur_requis
@timezone.override(TUNIS)
def simuler_connexion_inhabituelle(request):
    if request.method != 'POST':
        return HttpResponseNotAllowed(['POST'])
    if not settings.AI_DEMO_MODE:
        raise Http404('Le mode démonstration est désactivé.')
    scenario = request.POST.get('scenario')
    profil = request.POST.get('profil_id')
    try:
        if scenario == 'inhabituelle' and _notification_demo(request):
            return JsonResponse({'erreur': 'Traitez la notification en attente dans la cloche Démo.'}, status=409)
        resultat = executer_simulation(profil, scenario) if scenario else executer_simulation(profil)
    except (FileNotFoundError, ModeleIAIndisponible, ValueError):
        logger.exception('Échec de la simulation de connexion.')
        if scenario:
            return JsonResponse({'erreur': 'Test indisponible pour ce profil.'}, status=400)
        messages.error(request, 'Test indisponible.')
    else:
        verdict = 'Connexion inhabituelle détectée' if resultat['anomalie'] else 'Aucune anomalie retenue'
        if scenario:
            notification = None
            instant = resultat['date_heure'].astimezone(TUNIS)
            inhabituel = scenario == 'inhabituelle'
            essai = {
                'profil': profil, 'nom': nom_profil(profil), 'instant': instant.isoformat(),
                'date': instant.strftime('%d/%m/%Y à %H h %M'),
                'execution': timezone.now().astimezone(TUNIS).strftime('%d/%m/%Y à %H h %M'),
                'succes': not inhabituel, 'echecs': 3 if inhabituel else 0,
                'nav_etat': 'Inconnu' if inhabituel else 'Connu',
                'ip_etat': 'Inconnu' if inhabituel else 'Connu',
                'habitude': resultat.get('habitude'),
                'niveau': resultat['niveau_risque'] if resultat['anomalie'] else 'faible',
                'indices': resultat['indices'],
            }
            if resultat['anomalie'] and _notification_demo(request):
                return JsonResponse({'erreur': 'Traitez d’abord la notification en attente.'}, status=409)
            if resultat['anomalie']:
                notification = dict(essai, id=uuid4().hex, statut='À traiter', lue=False)
                request.session['ia_demo'] = notification
            request.session['ia_essais'] = [*request.session.get('ia_essais', []), notification or essai]
            return JsonResponse({
                'notification': notification, 'en_attente': _notification_demo(request), 'execution': essai['execution'], 'date': essai['date'],
                'verdict': verdict,
                'heure': timezone.localtime(resultat['date_heure']).strftime('%H h %M'),
                'niveau': resultat['niveau_risque'] if resultat['anomalie'] else 'faible',
                'indices': ' '.join(resultat['indices']) or 'Aucun écart significatif avec les habitudes du profil.',
                'prediction': resultat['prediction_modele'],
            })
        messages.info(request, verdict)
    return redirect(f"{reverse('utilisateurs:ia_dashboard')}?source=demo")


def _notification_demo(request):
    alerte = request.session.get('ia_demo') if settings.AI_DEMO_MODE else None
    return alerte if alerte and alerte.get('statut') == 'À traiter' else None


@administrateur_requis
@never_cache
@require_GET
def compteur_ia(request):
    if request.GET.get('source') == 'demo':
        return JsonResponse({'demo': _notification_demo(request)})
    return JsonResponse(alertes_non_lues(request))


@administrateur_requis
@never_cache
@require_POST
def alerte_demo(request):
    if settings.AI_DEMO_MODE and request.POST.get('action') == 'reinitialiser':
        for cle in ('ia_demo', 'ia_essais', 'ia_derniere_decision'):
            request.session.pop(cle, None)
        return JsonResponse({'demo': None, 'message': 'Démonstration réinitialisée.'})
    alerte = _notification_demo(request)
    if not alerte or request.POST.get('id') != alerte['id']:
        raise Http404
    action = request.POST.get('action')
    if action == 'reset':
        request.session['ia_essais'] = [e for e in request.session.get('ia_essais', []) if e.get('id') != alerte['id']]
        del request.session['ia_demo']
        return JsonResponse({'demo': None})
    decisions = {'confirmee': 'Anomalie confirmée', 'fausse_alerte': 'Fausse alerte'}
    if action in decisions and alerte['statut'] == 'À traiter':
        request.session['ia_derniere_decision'] = dict(alerte, statut=decisions[action], lue=True)
        request.session['ia_essais'] = [
            request.session['ia_derniere_decision'] if e.get('id') == alerte['id'] else e
            for e in request.session.get('ia_essais', [])
        ]
        del request.session['ia_demo']
        return JsonResponse({'demo': None, 'message': decisions[action]})
    elif action != 'lire':
        return JsonResponse({'erreur': 'Action indisponible'}, status=400)
    alerte['lue'] = True
    request.session['ia_demo'] = alerte
    return JsonResponse({'demo': alerte})


@administrateur_requis
@never_cache
@require_GET
def etat_ia(request):
    demo = request.GET.get('source') == 'demo'
    if demo and not settings.AI_DEMO_MODE:
        raise Http404

    def modele(source):
        try:
            return charger_modele('anomalie', source)
        except ModeleIAIndisponible:
            return None

    reel = modele('reel')
    initial = modele('demo') if demo or not reel else None
    actif = initial if demo else reel or initial
    stats = JournalConnexion.objects.aggregate(total=Count('pk'), analyses=Count('score_anomalie'))
    return JsonResponse({
        **stats, 'manque_tentatives': max(0, 30 - stats['total']),
        'source': ('réelle' if actif is reel else 'synthétique') if actif else 'indisponible',
        'secours': not reel and bool(initial),
        'entrainement': actif.get('nombre_entrainement', getattr(actif.get('modele'), '_n_samples', None)) if actif else None,
        'metriques': actif.get('metriques') if actif else None,
    })

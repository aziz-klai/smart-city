import csv
from functools import wraps
from io import BytesIO
from xml.sax.saxutils import escape

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth import update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse, HttpResponseNotAllowed
from django.shortcuts import get_object_or_404, redirect, render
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
from .models import Utilisateur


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
        user = form.save()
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

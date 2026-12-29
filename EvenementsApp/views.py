import csv
from datetime import datetime
from html import escape
from io import BytesIO

from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import render
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.generic import DeleteView, DetailView, ListView, CreateView, UpdateView, View
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Q, Sum
from .forms import EvenementFilterForm, EvenementForm

from .models import Evenement
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


EXPORT_HEADERS = (
    'ID',
    'Nom',
    'Description',
    'Type',
    'Date et heure',
    'Lieu',
    'Capacité',
    'Statut',
)


def get_evenements_queryset(params):
    filter_form = EvenementFilterForm(params)
    queryset = Evenement.objects.all()
    direction = ''
    if filter_form.is_valid():
        filtres = filter_form.cleaned_data
        recherche = filtres['q'].strip()
        if recherche:
            recherche_q = Q(nom__icontains=recherche)
            if recherche.isdigit():
                recherche_q |= Q(id_evenement=int(recherche))
            queryset = queryset.filter(recherche_q)
        if filtres['type']:
            queryset = queryset.filter(type=filtres['type'])
        if filtres['statut']:
            queryset = queryset.filter(statut=filtres['statut'])
        if filtres['date_debut']:
            queryset = queryset.filter(date_heure__date__gte=filtres['date_debut'])
        if filtres['date_fin']:
            queryset = queryset.filter(date_heure__date__lte=filtres['date_fin'])
        direction = '-' if filtres['tri'] == 'date_desc' else ''
    return queryset.order_by(f'{direction}date_heure', 'id_evenement'), filter_form


def get_evenement_export_rows(queryset, excel_dates=False):
    for evenement in queryset.iterator():
        date_heure = evenement.date_heure
        if timezone.is_aware(date_heure):
            date_heure = timezone.localtime(date_heure)
        if excel_dates:
            date_export = date_heure.replace(tzinfo=None)
        else:
            date_export = date_heure.strftime('%d/%m/%Y %H:%M')
        yield (
            evenement.id_evenement,
            evenement.nom,
            evenement.description,
            evenement.get_type_display(),
            date_export,
            evenement.lieu,
            evenement.capacite,
            evenement.get_statut_display(),
        )


def safe_csv_value(value):
    if isinstance(value, str) and value.lstrip(' \t\r\n').startswith(('=', '+', '-', '@')):
        return "'" + value
    return value


def export_evenements_csv(queryset):
    response = HttpResponse(content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="evenements.csv"'
    response.write('\ufeff')
    csv_writer = csv.writer(response)
    csv_writer.writerow(EXPORT_HEADERS)
    for row in get_evenement_export_rows(queryset):
        csv_writer.writerow([safe_csv_value(value) for value in row])
    return response


def export_evenements_excel(queryset):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = 'Événements'
    sheet.append(EXPORT_HEADERS)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color='FFFFFF')
        cell.fill = PatternFill(fill_type='solid', fgColor='0D9488')
    for row in get_evenement_export_rows(queryset, excel_dates=True):
        sheet.append(row)
        for cell in sheet[sheet.max_row]:
            if isinstance(cell.value, str):
                cell.data_type = 's'
        sheet.cell(row=sheet.max_row, column=5).number_format = 'dd/mm/yyyy hh:mm'
    sheet.freeze_panes = 'A2'
    sheet.auto_filter.ref = sheet.dimensions
    for column, width in {
        'A': 10, 'B': 24, 'C': 48, 'D': 18,
        'E': 20, 'F': 24, 'G': 14, 'H': 18,
    }.items():
        sheet.column_dimensions[column].width = width

    output = BytesIO()
    workbook.save(output)
    response = HttpResponse(
        output.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="evenements.xlsx"'
    return response


def export_evenements_pdf(queryset):
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=landscape(A4),
        title='Liste des événements',
    )
    styles = getSampleStyleSheet()
    cell_style = ParagraphStyle('EventCell', parent=styles['BodyText'], fontSize=7, leading=9)
    header_style = ParagraphStyle(
        'EventHeader',
        parent=cell_style,
        fontName='Helvetica-Bold',
        textColor=colors.white,
    )

    table_rows = [[Paragraph(escape(header), header_style) for header in EXPORT_HEADERS]]
    for row in get_evenement_export_rows(queryset):
        table_rows.append([
            Paragraph(escape(str(value)).replace('\n', '<br/>'), cell_style)
            for value in row
        ])
    table = Table(
        table_rows,
        colWidths=[35, 75, 235, 60, 75, 100, 45, 70],
        repeatRows=1,
    )
    table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0D9488')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#CBD5E1')),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F8FAFC')]),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
        ('TOPPADDING', (0, 0), (-1, -1), 5),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
    ]))
    document.build([
        Paragraph('Liste des événements', styles['Title']),
        Spacer(1, 12),
        table,
    ])
    response = HttpResponse(output.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="evenements.pdf"'
    return response


# Create your views here.

class Liste_Evenement(LoginRequiredMixin, ListView):
    model = Evenement
    template_name = 'evenement/list.html'
    paginate_by = 10

    def get_queryset(self):
        queryset, self.filter_form = get_evenements_queryset(self.request.GET)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        stats = Evenement.objects.aggregate(
            total=Count('pk'),
            capacite=Sum('capacite'),
        )
        status_counts = dict(
            Evenement.objects.values_list('statut').annotate(nombre=Count('pk'))
        )
        context.update({
            'filter_form': self.filter_form,
            'total_evenements': stats['total'],
            'capacite_totale': stats['capacite'] or 0,
            'evenements_prevus': status_counts.get('p', 0),
            'evenements_en_cours': status_counts.get('EC', 0),
            'statut_statistiques': [
                {
                    'code': code,
                    'label': label,
                    'nombre': status_counts.get(code, 0),
                }
                for code, label in Evenement._meta.get_field('statut').choices
            ],
        })
        query_params = self.request.GET.copy()
        query_params.pop('page', None)
        context['pagination_query'] = query_params.urlencode()
        return context


class Export_Evenement(LoginRequiredMixin, View):
    def get(self, request, *args, **kwargs):
        queryset, filter_form = get_evenements_queryset(request.GET)
        if not filter_form.is_valid():
            return HttpResponseBadRequest(
                f"Critères de filtrage invalides : {filter_form.errors.as_text()}"
            )

        format_export = request.GET.get('format', 'csv').lower()
        exporters = {
            'csv': export_evenements_csv,
            'xlsx': export_evenements_excel,
            'pdf': export_evenements_pdf,
        }
        exporter = exporters.get(format_export)
        if exporter is None:
            return HttpResponseBadRequest('Format d’export non pris en charge.')
        return exporter(queryset)


class Detail_Evenement(LoginRequiredMixin, DetailView):
    model=Evenement
    template_name='evenement/detail.html'


class Delete_Evenement(LoginRequiredMixin, DeleteView):
    model=Evenement
    template_name='evenement/delete.html'
    success_url=reverse_lazy('Evenement:liste_evenement')  #redirection vers la liste après suppression


class Create_Evenement(LoginRequiredMixin, CreateView):
     model=Evenement
     template_name='evenement/form.html'
     form_class = EvenementForm
     success_url=reverse_lazy('Evenement:liste_evenement')  #redirection vers la liste après création


class Update_Evenement(LoginRequiredMixin, UpdateView):
     model=Evenement
     template_name='evenement/form.html'
     form_class = EvenementForm
     success_url=reverse_lazy('Evenement:liste_evenement')  #redirection vers la liste après mise à jour

# Create your views here.


from datetime import datetime
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from .ia import predire_depuis_valeurs

@login_required
def predire_participants_api(request):
    try:
        type_ = request.GET['type']
        capacite = int(request.GET['capacite'])
        lieu = request.GET.get('lieu', '')
        dt = datetime.fromisoformat(request.GET['date_heure'])
    except (KeyError, ValueError):
        return JsonResponse({'erreur': "Remplissez le type, la date, le lieu et la capacité."}, status=400)
    n = predire_depuis_valeurs(type_, dt, lieu, capacite)
    if n is None:
        return JsonResponse({'erreur': "Modèle non entraîné : lancez entrainer_participants."}, status=503)
    return JsonResponse({'participants': n, 'taux': round(n * 100 / capacite) if capacite else 0})

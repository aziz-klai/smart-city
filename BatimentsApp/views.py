import csv
import io
import re
import zipfile
from collections import Counter
from xml.sax.saxutils import escape

from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.urls import reverse_lazy
from django.utils import timezone
from django.views.generic import DeleteView, DetailView, ListView, CreateView, UpdateView

from .forms import BatimentForm
from .models import Batiment
from .views_maintenance import contexte_detail


PAGE_SIZES = (10, 25, 50)
SORT_OPTIONS = {
    'nom', '-nom', 'adresse', '-adresse', 'type', '-type',
    'etat', '-etat', 'capacite', '-capacite', 'date', '-date',
}
TYPE_COULEURS = {
    'hv': '#2563eb',
    'bib': '#7c3aed',
    'cc': '#0d9488',
    'cs': '#f59e0b',
    'sm': '#0ea5e9',
    'adm': '#db2777',
    'a': '#94a3b8',
}
ETAT_COULEURS = {'b': '#16a34a', 'm': '#d97706', 'mv': '#dc2626'}
# (libellé, âge minimum, âge maximum exclu, couleur)
TRANCHES_AGE = (
    ('Moins de 10 ans', 0, 10, '#0d9488'),
    ('10 à 24 ans', 10, 25, '#0ea5e9'),
    ('25 à 49 ans', 25, 50, '#f59e0b'),
    ('50 ans et plus', 50, None, '#64748b'),
)
EXPORT_HEADERS = (
    'Nom', 'Type', 'Adresse', 'Capacité', 'Horaires', 'Date de mise en service', 'État',
)


def get_batiments_queryset(request):
    queryset = Batiment.objects.all()
    recherche = request.GET.get('q', '').strip()
    if recherche:
        filtres = Q(nom__icontains=recherche) | Q(adresse__icontains=recherche)
        if recherche.isdigit():
            filtres |= Q(id_batiment=int(recherche))
        queryset = queryset.filter(filtres)

    type_batiment = request.GET.get('type', '').strip()
    if type_batiment in dict(Batiment.TYPE_CHOICES):
        queryset = queryset.filter(type=type_batiment)

    etat = request.GET.get('etat', '').strip()
    if etat in dict(Batiment.ETAT_CHOICES):
        queryset = queryset.filter(etat=etat)

    tri = request.GET.get('tri', '').strip()
    if tri not in SORT_OPTIONS:
        tri = 'nom'
    return queryset.order_by(tri, 'pk')


def _repartition(elements, total):
    """Ajoute à chaque ligne son pourcentage et sa position dans l'anneau."""
    lignes = []
    debut = 0
    for label, count, couleur in elements:
        part = count * 100 / total if total else 0
        lignes.append({
            'label': label,
            'count': count,
            'pct': round(part, 1),
            'part': part,
            'debut': debut,
            'couleur': couleur,
        })
        debut += part
    return lignes


def statistiques_batiments():
    """Statistiques de tous les bâtiments, indépendantes des filtres de la liste."""
    batiments = list(Batiment.objects.values('type', 'etat', 'capacite', 'date'))
    total = len(batiments)
    types = Counter(b['type'] for b in batiments)
    etats = Counter(b['etat'] for b in batiments)

    aujourd_hui = timezone.localdate()
    ages = [
        aujourd_hui.year - b['date'].year
        - ((aujourd_hui.month, aujourd_hui.day) < (b['date'].month, b['date'].day))
        for b in batiments if b['date'] <= aujourd_hui
    ]
    tranches = [
        (label, sum(mini <= age and (maxi is None or age < maxi) for age in ages), couleur)
        for label, mini, maxi, couleur in TRANCHES_AGE
    ]
    if len(ages) < total:
        tranches.append(('Pas encore en service', total - len(ages), '#7c3aed'))

    return {
        'total': total,
        'capacite_totale': sum(b['capacite'] for b in batiments),
        'age_moyen': round(sum(ages) / len(ages)) if ages else None,
        'a_surveiller': etats['m'] + etats['mv'],
        'repartition': _repartition(
            [(label, types[code], TYPE_COULEURS[code]) for code, label in Batiment.TYPE_CHOICES],
            total,
        ),
        'repartition_etat': _repartition(
            [(label, etats[code], ETAT_COULEURS[code]) for code, label in Batiment.ETAT_CHOICES],
            total,
        ),
        'repartition_age': _repartition(tranches, total),
    }


class ListeBatiment(LoginRequiredMixin, ListView):
    model = Batiment
    template_name = 'Batiments/list.html'
    paginate_by = 10

    def get_queryset(self):
        return get_batiments_queryset(self.request)

    def get_paginate_by(self, queryset):
        try:
            page_size = int(self.request.GET.get('page_size', self.paginate_by))
        except (TypeError, ValueError):
            page_size = self.paginate_by
        return page_size if page_size in PAGE_SIZES else self.paginate_by

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['stats'] = statistiques_batiments()
        context['page_sizes'] = PAGE_SIZES
        context['selected_page_size'] = self.get_paginate_by(self.object_list)
        return context


@login_required
def export_batiments(request, format):
    batiments = get_batiments_queryset(request)
    if format == 'csv':
        return _export_csv(batiments)
    if format == 'excel':
        return _export_excel(batiments)
    if format == 'pdf':
        return _export_pdf(batiments)
    raise Http404('Format d’export non pris en charge.')


def _export_rows(batiments):
    for batiment in batiments:
        yield (
            batiment.nom,
            batiment.get_type_display(),
            batiment.adresse,
            batiment.capacite,
            batiment.horaires,
            batiment.date.strftime('%d/%m/%Y'),
            batiment.get_etat_display(),
        )


def _export_csv(batiments):
    output = io.StringIO(newline='')
    writer = csv.writer(output)
    writer.writerow(EXPORT_HEADERS)
    writer.writerows(_export_rows(batiments))
    response = HttpResponse(output.getvalue().encode('utf-8-sig'), content_type='text/csv; charset=utf-8')
    response['Content-Disposition'] = 'attachment; filename="batiments.csv"'
    return response


def _excel_cell(value, column, row):
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', '', str(value))
    return (
        f'<c r="{column}{row}" t="inlineStr"><is><t xml:space="preserve">'
        f'{escape(text)}</t></is></c>'
    )


def _export_excel(batiments):
    rows = [EXPORT_HEADERS, *_export_rows(batiments)]
    sheet_rows = []
    for row_number, values in enumerate(rows, start=1):
        cells = ''.join(
            _excel_cell(value, chr(65 + column), row_number)
            for column, value in enumerate(values)
        )
        sheet_rows.append(f'<row r="{row_number}">{cells}</row>')
    sheet = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f'<sheetData>{"".join(sheet_rows)}</sheetData></worksheet>'
    )
    workbook_files = {
        '[Content_Types].xml': (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
            '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
            '</Types>'
        ),
        '_rels/.rels': (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>'
        ),
        'xl/workbook.xml': (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<sheets><sheet name="Bâtiments" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        'xl/_rels/workbook.xml.rels': (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
            '</Relationships>'
        ),
        'xl/worksheets/sheet1.xml': sheet,
    }
    output = io.BytesIO()
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as workbook:
        for path, content in workbook_files.items():
            workbook.writestr(path, content.encode('utf-8'))
    response = HttpResponse(
        output.getvalue(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
    )
    response['Content-Disposition'] = 'attachment; filename="batiments.xlsx"'
    return response


def _pdf_text(value):
    encoded = str(value).encode('cp1252', errors='replace')
    escaped = bytearray()
    for byte in encoded:
        if byte in (ord('\\'), ord('('), ord(')')):
            escaped.extend(b'\\' + bytes((byte,)))
        elif byte < 32 or byte > 126:
            escaped.extend(f'\\{byte:03o}'.encode('ascii'))
        else:
            escaped.append(byte)
    return bytes(escaped)


def _pdf_page(lines):
    commands = [b'BT /F1 15 Tf 36 560 Td (' + _pdf_text('Bâtiments municipaux') + b') Tj ET']
    y = 535
    for index, value in enumerate(EXPORT_HEADERS):
        x = (36, 132, 220, 420, 470, 590, 695)[index]
        commands.append(
            b'BT /F1 8 Tf ' + str(x).encode('ascii') + b' ' + str(y).encode('ascii')
            + b' Td (' + _pdf_text(value[:22]) + b') Tj ET'
        )
    y -= 18
    for row in lines:
        for index, value in enumerate(row):
            x = (36, 132, 220, 420, 470, 590, 695)[index]
            max_chars = (18, 16, 36, 8, 20, 12, 12)[index]
            commands.append(
                b'BT /F1 8 Tf ' + str(x).encode('ascii') + b' ' + str(y).encode('ascii')
                + b' Td (' + _pdf_text(str(value)[:max_chars]) + b') Tj ET'
            )
        y -= 12
    return b'\n'.join(commands)


def _export_pdf(batiments):
    rows = list(_export_rows(batiments))
    pages = [rows[index:index + 38] for index in range(0, len(rows), 38)] or [[]]
    objects = {
        1: b'<< /Type /Catalog /Pages 2 0 R >>',
        3: b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',
    }
    page_ids = []
    for page_number, page_rows in enumerate(pages):
        page_id = 4 + page_number * 2
        content_id = page_id + 1
        page_ids.append(page_id)
        content = _pdf_page(page_rows)
        objects[page_id] = (
            f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] '
            f'/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>'
        ).encode('ascii')
        objects[content_id] = (
            f'<< /Length {len(content)} >>\nstream\n'.encode('ascii')
            + content + b'\nendstream'
        )
    objects[2] = (
        f'<< /Type /Pages /Kids [{" ".join(f"{page_id} 0 R" for page_id in page_ids)}] '
        f'/Count {len(page_ids)} >>'
    ).encode('ascii')

    output = bytearray(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n')
    offsets = [0] * (max(objects) + 1)
    for object_id in range(1, max(objects) + 1):
        offsets[object_id] = len(output)
        output.extend(f'{object_id} 0 obj\n'.encode('ascii'))
        output.extend(objects[object_id])
        output.extend(b'\nendobj\n')
    xref_offset = len(output)
    output.extend(f'xref\n0 {len(offsets)}\n'.encode('ascii'))
    output.extend(b'0000000000 65535 f \n')
    for offset in offsets[1:]:
        output.extend(f'{offset:010d} 00000 n \n'.encode('ascii'))
    output.extend(
        f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n'
        f'startxref\n{xref_offset}\n%%EOF'.encode('ascii')
    )
    response = HttpResponse(bytes(output), content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="batiments.pdf"'
    return response


class DetailBatiment(LoginRequiredMixin, DetailView):
    model = Batiment
    template_name = 'Batiments/detail.html'

    def get_context_data(self, **kwargs):
        return {**super().get_context_data(**kwargs), **contexte_detail(self.object)}


class DeleteBatiment(LoginRequiredMixin, DeleteView):
    model = Batiment
    template_name = 'Batiments/delete.html'
    success_url = reverse_lazy('Batiments:liste_batiment')


class CreateBatiment(LoginRequiredMixin, CreateView):
    model = Batiment
    template_name = 'Batiments/form.html'
    form_class = BatimentForm
    success_url = reverse_lazy('Batiments:liste_batiment')


class UpdateBatiment(LoginRequiredMixin, UpdateView):
    model = Batiment
    template_name = 'Batiments/form.html'
    form_class = BatimentForm
    success_url = reverse_lazy('Batiments:liste_batiment')
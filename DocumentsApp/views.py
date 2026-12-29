from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin
from django.db.models import Count, Q
from django.http import Http404, HttpResponse, HttpResponseBadRequest
from django.urls import reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView


from .exports import documents_csv, documents_excel, documents_pdf
from .forms import DocumentFilterForm, DocumentForm
from .models import document
from django.shortcuts import render
from .ia import recherche_intelligente




def filtered_documents(request):
    filter_form = DocumentFilterForm(request.GET)
    if not filter_form.is_valid():
        return document.objects.none(), filter_form

    filters = filter_form.cleaned_data
    queryset = document.objects.all()
    query = filters.get('q', '').strip()
    if query:
        search_filter = (
            Q(id_doc__icontains=query)
            | Q(nom_doc__icontains=query)
            | Q(type_doc__icontains=query)
            | Q(categorie__icontains=query)
        )
        matching_types = [
            value for value, label in document._meta.get_field('type_doc').choices
            if query.casefold() in value.casefold() or query.casefold() in label.casefold()
        ]
        matching_categories = [
            value for value, label in document._meta.get_field('categorie').choices
            if query.casefold() in value.casefold() or query.casefold() in label.casefold()
        ]
        if matching_types:
            search_filter |= Q(type_doc__in=matching_types)
        if matching_categories:
            search_filter |= Q(categorie__in=matching_categories)
        queryset = queryset.filter(search_filter)
    if filters.get('type_doc'):
        queryset = queryset.filter(type_doc=filters['type_doc'])
    if filters.get('categorie'):
        queryset = queryset.filter(categorie=filters['categorie'])
    if filters.get('statut'):
        queryset = queryset.filter(statut=filters['statut'])
    if filters.get('date_debut'):
        queryset = queryset.filter(date__gte=filters['date_debut'])
    if filters.get('date_fin'):
        queryset = queryset.filter(date__lte=filters['date_fin'])

    return queryset.order_by(filters.get('tri') or '-date', 'id_doc'), filter_form


class Liste_Document(LoginRequiredMixin, ListView):
    model = document
    template_name = 'document/list.html'
    paginate_by = 10

    def get_queryset(self):
        queryset, self.filter_form = filtered_documents(self.request)
        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['filter_form'] = getattr(self, 'filter_form', DocumentFilterForm())
        context['document_stats'] = document.objects.aggregate(
            total=Count('pk'),
            en_cours=Count('pk', filter=Q(statut='En_cours')),
            valides=Count('pk', filter=Q(statut='Valide')),
            archives=Count('pk', filter=Q(statut='Archive')),
        )
        return context

class Detail_Document(LoginRequiredMixin, DetailView):
    model = document
    template_name = 'document/detail.html'

class Delete_Document(LoginRequiredMixin, DeleteView):
    model = document
    template_name = 'document/delete.html'
    success_url = reverse_lazy('Document:listdocument')

class Create_Document(LoginRequiredMixin, CreateView):
    model = document
    template_name = 'document/form.html'
    form_class = DocumentForm
    success_url = reverse_lazy('Document:listdocument')


class Update_Document(LoginRequiredMixin, UpdateView):
    model = document
    template_name = 'document/form.html'
    form_class = DocumentForm
    success_url = reverse_lazy('Document:listdocument')


@login_required
def export_documents(request, export_format):
    exporters = {
        'csv': (documents_csv, 'text/csv; charset=utf-8', 'documents.csv'),
        'excel': (
            documents_excel,
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
            'documents.xlsx',
        ),
        'pdf': (documents_pdf, 'application/pdf', 'rapport_documents.pdf'),
    }
    if export_format not in exporters:
        raise Http404('Format d’export non pris en charge.')

    queryset, filter_form = filtered_documents(request)
    if filter_form.errors:
        return HttpResponseBadRequest('Les filtres transmis sont invalides.')

    rows = list(queryset)
    exporter, content_type, filename = exporters[export_format]
    response = HttpResponse(exporter(rows), content_type=content_type)
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response


@login_required
def recherche_ia(request):
    q = request.GET.get('q', '')
    return render(request, 'document/recherche_ia.html', {'q': q, 'resultats': recherche_intelligente(q)})




from django.http import JsonResponse
from .ia_classification import suggerer_categorie


@login_required
def suggerer_categorie_api(request):
    texte = f"{request.GET.get('nom', '')} {request.GET.get('description', '')}".strip()
    if not texte:
        return JsonResponse({'erreur': "Écrivez d'abord le nom ou la description du document."}, status=400)
    resultat = suggerer_categorie(texte)
    if resultat is None:
        return JsonResponse({'erreur': "Modèle non entraîné : lancez python manage.py entrainer_classification."}, status=503)
    libelles = dict(document._meta.get_field('categorie').choices)
    resultat['libelle'] = libelles.get(resultat['categorie'], resultat['categorie'])
    resultat['top3'] = [[libelles.get(c, c), p] for c, p in resultat['top3']]
    return JsonResponse(resultat)

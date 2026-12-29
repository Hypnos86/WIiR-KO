import logging
import datetime
from django.contrib.auth import authenticate, login
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin, UserPassesTestMixin
from django.core.paginator import Paginator
from django.db.models import Count, Max, Sum
from django.db.models.functions import ExtractYear
from django.http import HttpResponse, FileResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.views import View
import csv
from django.contrib.auth.models import User
from main.models import CountyCard, HelpInfo
from units.models import Unit, County
from invoices.models import DocumentTypes, Invoice, InvoiceItems, Paragraph
from main.charts import paragraph_chart
from main.reports import annual_costs, payment_years
from core.permissions import PermissionChecker
from core.data_db import ParagraphEnum
from django.db.models import Q

logger = logging.getLogger(__name__)


class CurrentDate():
    def current_year(self):
        return datetime.date.today().year

    def current_date(self):
        return datetime.date.today()


currentDate = CurrentDate()

TEMPLATE_ERROR = "main/error.html"


def handle_exception(request, e, method):
    context = {
        "error": e,
        "method": method,
    }
    logger.error("Error: %s", e)
    return render(request, TEMPLATE_ERROR, context)


# Create your views here.
class WelcomeView(View):
    template_name = 'main/welcome.html'
    method = 'WelcomeView'

    def get(self, request):
        # te sprawdzenia muszą byc
        user_has_perm_add_invoice = PermissionChecker.has_model_perm(request.user, Invoice, ("add",))
        user_has_perm_add_unit = PermissionChecker.has_model_perm(request.user, Unit, ('add',))

        try:
            yearObject = CurrentDate()
            year = yearObject.current_year()

            counties = CountyCard.objects.annotate(unit_count=Count("unit")).order_by("id_order")
            if not request.user.is_authenticated or not request.user.has_perm('units.view_unit'):
                counties = counties.exclude(name="KWP Poznań")

            context = {'counties': counties, 
                        'user_has_perm_add_invoice': user_has_perm_add_invoice,
                        'user_has_perm_add_unit': user_has_perm_add_unit,
                        'year': year}
            return render(request, self.template_name, context)
        except Exception as e:
            return handle_exception(request, e, self.method)


class LoginView(View):
    template_name = 'main/registration/login.html'
    template_welcome = 'main/welcome.html'
    method = 'LoginView'

    def get(self, request):
        try:
            return render(request, self.template_name)
        except Exception as e:
            return handle_exception(request, e, self.method)

    def post(self, request):
        user = authenticate(request, username=request.POST.get("username", ""),
                            password=request.POST.get("password", ""))
        if user is not None:
            login(request, user)
            messages.success(request, "Zalogowano")
        else:
            messages.error(request, "Błędna nazwa użytkownika lub hasło", extra_tags="login")
        return redirect("main:welcome")


class HelpModalView(View):
    def get(self, request):
        return render(request, "main/modal_help.html", {"content": HelpInfo.objects.last()})


class UnitsListMainView(View):
    template_name = 'main/list_units.html'
    method = 'UnitsListMainView'

    def get(self, request, countySlug):
        try:
            yearObject = CurrentDate()
            year = yearObject.current_year()
            units = Unit.objects.filter(county_unit__slug=countySlug).select_related("type", "county_unit")
            activeUnits = sum(unit.status for unit in units)
            archiveUnits = len(units) - activeUnits
            county = CountyCard.objects.get(slug=countySlug)
            context = {'units': units,
                       'slug': countySlug, 'county': county, 'slugCounty': countySlug,
                       'activeUnits': activeUnits,
                       'archiveUnits': archiveUnits, 'year': year}
            return render(request, self.template_name, context)
        except Exception as e:
            return handle_exception(request, e, self.method)


class CostListMainView(View):
    template_name = "main/cost_list_unit_main.html"
    preview_size = 4

    def get(self, request, countyCardSlug, unitSlug, year):
        unit = get_object_or_404(
            Unit.objects.select_related("type", "county_unit"),
            slug=unitSlug, county_unit__slug=countyCardSlug,
        )
        years = {currentDate.current_year(), year}
        years.update(day.year for day in unit.items.dates("invoice_id__date", "year"))
        items = (
            unit.items.filter(invoice_id__date__year=year)
            .select_related("paragraph", "invoice_id__doc_types", "contract_types")
            .order_by("paragraph__paragraph", "-invoice_id__date", "-pk")
        )
        sections = {}
        documents = set()
        for item in items.iterator():
            documents.add(item.invoice_id_id)
            if item.paragraph_id not in sections:
                sections[item.paragraph_id] = {
                    "paragraph": item.paragraph, "preview": [], "total": 0, "count": 0,
                }
            section = sections[item.paragraph_id]
            section["total"] += item.sum
            section["count"] += 1
            if len(section["preview"]) < self.preview_size:
                section["preview"].append(item)

        return render(request, self.template_name, {
            "unit": unit, "year": year, "years": sorted(years, reverse=True),
            "sections": list(sections.values()), "document_count": len(documents),
            "total": sum(section["total"] for section in sections.values()),
        })


class UsersSiteView(LoginRequiredMixin, UserPassesTestMixin, View):
    template = 'main/site_users.html'
    method = 'UsersSiteView'

    def test_func(self):
        return self.request.user.is_superuser

    def get(self, request):
        try:
            query = request.GET.get('q', '').strip()[:100]
            status = request.GET.get('status', '')
            role = request.GET.get('role', '')
            if status not in ('active', 'inactive'):
                status = ''
            if role not in ('superuser', 'staff', 'user'):
                role = ''

            counts = User.objects.aggregate(
                total=Count('pk'),
                active=Count('pk', filter=Q(is_active=True)),
                staff=Count('pk', filter=Q(is_staff=True, is_superuser=False)),
            )
            users = User.objects.prefetch_related('groups').order_by('username', 'pk')
            if query:
                users = users.filter(
                    Q(username__icontains=query) | Q(first_name__icontains=query)
                    | Q(last_name__icontains=query) | Q(email__icontains=query)
                )
            if status:
                users = users.filter(is_active=(status == 'active'))
            if role == 'superuser':
                users = users.filter(is_superuser=True)
            elif role == 'staff':
                users = users.filter(is_staff=True, is_superuser=False)
            elif role == 'user':
                users = users.filter(is_staff=False)

            filters = {'q': query, 'status': status, 'role': role}
            filter_query = request.GET.copy()
            filter_query.pop('page', None)
            filter_query['q'] = query
            filter_query['status'] = status
            filter_query['role'] = role
            context = {
                'users': Paginator(users, 20).get_page(request.GET.get('page')),
                'counts': counts, 'filters': filters,
                'filter_query': filter_query.urlencode(),
            }
            return render(request, self.template, context)
        except Exception as e:
            return handle_exception(request, e, self.method)


class ArchiveYearCostListView(View):
    template_name = 'main/modal_archive_years.html'
    method = 'ArchiveYearCostListView'

    def get(self, request, unitSlug, paragraphSlug):
        try:
            currentYear = currentDate.current_year()
            unit = Unit.objects.get(slug=unitSlug)
            countySlug = unit.county_unit.slug
            items = InvoiceItems.objects.filter(paragraph__slug=paragraphSlug, unit__id=unit.id)
            yearsSet = set([year.invoice_id.date.year for year in items])
            yearsSet.add(currentYear)
            years = sorted(yearsSet, reverse=True)

            context = {'countySlug': countySlug, 'unitSlug': unitSlug, 'paragraphSlug': paragraphSlug, 'years': years,
                       'unitCost': False, 'archiveYears': True}
            return render(request, self.template_name, context)
        except Exception as e:
            return handle_exception(request, e, self.method)


class ArchiveYearUnitCostListView(View):
    template_name = 'main/modal_archive_years.html'
    method = 'ArchiveYearUnitCostListView'

    def get(self, request, slugCounty):
        try:
            currentYear = currentDate.current_year()
            yearsSet = set(InvoiceItems.objects.filter(
                unit__county_unit__slug=slugCounty,
            ).values_list('invoice_id__date_of_payment__year', flat=True).distinct())
            yearsSet.add(currentYear)
            years = sorted(yearsSet, reverse=True)
            context = {'slugCounty': slugCounty, 'years': years, 'archiveYearsUnitCost': True}
            return render(request, self.template_name, context)
        except Exception as e:
            return handle_exception(request, e, self.method)


class ArchiveYearUnitMainView(View):
    template_name = 'main/modal_archive_years.html'
    method = 'ArchiveYearUnitMainView'

    def get(self, request, slugUnit):
        try:
            currentYear = currentDate.current_year()
            unit = Unit.objects.get(slug=slugUnit)
            countySlug = unit.county_unit.slug
            items = InvoiceItems.objects.filter(unit__slug=slugUnit)
            yearsSet = set([year.invoice_id.date.year for year in items])
            yearsSet.add(currentYear)
            years = sorted(yearsSet, reverse=True)
            context = {'countySlug': countySlug, 'unitSlug': slugUnit, 'years': years, 'year': currentYear,
                       'archiveYearsUnitMain': True}
            return render(request, self.template_name, context)
        except Exception as e:
            return handle_exception(request, e, self.method)


class ArchiveYearStatisticView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "main.can_see_statistics"
    template_name = 'main/modal_archive_years.html'
    method = 'ArchiveYearStatisticView'

    def get(self, request):
        try:
            context = {"years": payment_years(), "archiveYearsStatistic": True}
            return render(request, self.template_name, context)
        except Exception as e:
            return handle_exception(request, e, self.method)


class InvoicesListView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "invoices.view_invoice"
    paginate_by = 50

    def get(self, request):
        query = request.GET.get("q", "").strip()
        year = request.GET.get("year", "")
        kind = request.GET.get("kind", "")
        incomplete = request.GET.get("incomplete") == "1"
        invoices = Invoice.objects.select_related("doc_types")
        if query:
            invoices = invoices.filter(
                Q(no_invoice__icontains=query) | Q(sum__icontains=query.replace(",", "."))
                | Q(pk__in=InvoiceItems.objects.filter(paragraph__paragraph__icontains=query).values("invoice_id"))
                | Q(doc_types__type__istartswith=query) | Q(information__icontains=query)
            )
        years = [str(y) for y in payment_years()]
        if year in years:
            invoices = invoices.filter(date_of_payment__year=int(year))
        if kind:
            invoices = invoices.filter(doc_types__type=kind)
        if incomplete:
            invoices = invoices.filter(Q(items__isnull=True) | Q(sum__isnull=True)).distinct()
        summary = invoices.aggregate(total=Sum("sum"), missing=Count("pk", filter=Q(sum__isnull=True)))
        invoices = invoices.annotate(item_count=Count("items")).order_by("-date_receipt", "-pk")
        page = Paginator(invoices, self.paginate_by).get_page(request.GET.get("page"))
        return render(request, "main/site_invoice.html", {
            "invoices": page, "q": query, "year": year, "years": years, "kind": kind,
            "kinds": DocumentTypes.objects.all(), "incomplete": incomplete, "summary": summary,
        })


class InvoiceInfoView(View):
    template_name = 'main/modal_info_invoice.html'
    method = 'InvoiceInfoView'

    def get(self, request, id):
        try:
            invoice = get_object_or_404(Invoice.objects.select_related("doc_types"), pk=id)
            items = invoice.items.select_related("unit__type", "unit__county_unit", "section", "group", "paragraph")
            if not request.user.is_authenticated:
                items = items.filter(section__section="75405")
            context = {"invoice": invoice, "items": items, "year": currentDate.current_year()}
            return render(request, self.template_name, context)

        except Exception as e:
            return handle_exception(request, e, self.method)


class CostsDetailsListView(View):
    template_name = "main/cost_list_unit_details.html"
    paginate_by = 40

    def get(self, request, countyCardSlug, unitSlug, paragraphSlug, year):
        unit = get_object_or_404(
            Unit.objects.select_related("type", "county_unit"),
            slug=unitSlug, county_unit__slug=countyCardSlug,
        )
        paragraph = get_object_or_404(Paragraph, slug=paragraphSlug)
        history = unit.items.filter(paragraph=paragraph)
        years = {currentDate.current_year(), year}
        years.update(day.year for day in history.dates("invoice_id__date", "year"))
        items = history.filter(invoice_id__date__year=year)
        summary = items.aggregate(
            last_update=Max("change_date"), total=Sum("sum", default=0),
            documents=Count("invoice_id", distinct=True),
        )
        rows = items.select_related("invoice_id__doc_types", "contract_types").order_by(
            "-invoice_id__date", "-pk"
        )
        page = Paginator(rows, self.paginate_by).get_page(request.GET.get("page"))
        return render(request, self.template_name, {
            "unit": unit, "items": page, "summary": summary, "year": year,
            "years": sorted(years, reverse=True), "paragraph": paragraph,
            "measure": dict(entry.value for entry in ParagraphEnum).get(paragraph.paragraph, ""),
        })


class ParagraphModalView(View):
    template_name = 'main/modal_paragraph.html'
    method = 'ParagraphModalView'

    def get(self, request):
        try:
            paragraphs = Paragraph.objects.all()
            context = {'paragraphs': paragraphs}
            return render(request, self.template_name, context)

        except Exception as e:
            return handle_exception(request, e, self.method)


class ParagraphCostListView(LoginRequiredMixin, View):
    template_name_media = 'main/cost_list_media.html'
    template_name_general = 'main/cost_list_general.html'
    paginate_by = 80
    method = 'ParagraphCostListView'

    def get(self, request, paragraphSlug):

        if paragraphSlug in [
            ParagraphEnum.MEDIA1.value[0], ParagraphEnum.MEDIA2.value[0], ParagraphEnum.MEDIA3.value[0],
            ParagraphEnum.MEDIA4.value[0]]:
            try:
                paragraph = Paragraph.objects.get(slug=paragraphSlug)
                items = InvoiceItems.objects.filter(paragraph__slug=paragraphSlug)

                paginator = Paginator(items, self.paginate_by)
                page_number = request.GET.get('page')
                items_pages = paginator.get_page(page_number)

                unitOfMeasure = None
                for parEnum in ParagraphEnum:
                    if paragraphSlug == parEnum.value[0]:
                        unitOfMeasure = parEnum.value[1]

                query = "Wyczyść"
                search = "Szukaj"
                q = request.GET.get("q")

                if q:
                    items = items.filter(invoice_id__no_invoice__icontains=q) \
                            | items.filter(invoice_id__doc_types__type__startswith=q) \
                            | items.filter(unit__unit_full_name__icontains=q) \
                            | items.filter(information__icontains=q)

                    context = {'items': items, 'paragraph': paragraph,
                               'unitOfMeasure': unitOfMeasure, "query": query, 'q': q}
                    return render(request, self.template_name_media, context)
                else:
                    context = {'items': items_pages, 'paragraph': paragraph, 'unitOfMeasure': unitOfMeasure,
                               "search": search, 'q': q}
                    return render(request, self.template_name_media, context)

            except Exception as e:
                return handle_exception(request, e, self.method)
        else:
            try:
                paragraph = Paragraph.objects.get(slug=paragraphSlug)
                items = InvoiceItems.objects.filter(paragraph__slug=paragraphSlug)

                paginator = Paginator(items, self.paginate_by)
                page_number = request.GET.get('page')
                items_pages = paginator.get_page(page_number)

                query = "Wyczyść"
                search = "Szukaj"
                q = request.GET.get("q")

                if q:
                    items = items.filter(invoice_id__no_invoice__icontains=q) \
                            | items.filter(invoice_id__doc_types__type__startswith=q) \
                            | items.filter(unit__unit_full_name__icontains=q) \
                            | items.filter(information__icontains=q)

                    context = {'items': items, 'paragraph': paragraph, 'query': query, 'q': q}
                    return render(request, self.template_name_general, context)
                else:
                    context = {'items': items_pages, 'paragraph': paragraph, "search": search, 'q': q}
                    return render(request, self.template_name_general, context)

            except Exception as e:
                return handle_exception(request, e, self.method)


def unit_history(items, *, media=False, show_empty=False):
    """Grupuj po terminie płatności, zachowując różnicę między zerem a brakiem pozycji."""
    if media:
        items = items.filter(paragraph__paragraph__startswith="4260").exclude(
            contract_types__type__icontains="Sprzedaż"
        )
    entries = (
        items.values("paragraph_id", year=ExtractYear("invoice_id__date_of_payment"))
        .annotate(amount=Sum("consumption" if media else "sum"), updated=Max("change_date"))
        .order_by()
    )
    amounts = {}
    years = set()
    for entry in entries:
        years.add(entry["year"])
        amounts.setdefault(entry["paragraph_id"], {})[entry["year"]] = entry["amount"]

    years = sorted(years, reverse=True)
    paragraphs = Paragraph.objects.order_by("paragraph")
    if not show_empty:
        paragraphs = paragraphs.filter(pk__in=amounts)
    measures = dict(entry.value for entry in ParagraphEnum)
    rows = []
    for paragraph in paragraphs:
        values = amounts.get(paragraph.pk, {})
        rows.append({
            "paragraph": paragraph, "measure": measures.get(paragraph.paragraph, "").replace("m3", "m³"),
            "values": [values.get(year) for year in years],
            "total": sum(values.values()) if not media and values else None,
        })
    result = {
        "years": years, "rows": rows,
        "updated": max((entry["updated"] for entry in entries), default=None),
    }
    if not media:
        totals = [sum(values.get(year, 0) for values in amounts.values()) for year in years]
        result.update(totals=totals, total=sum(totals), paragraph_count=len(amounts))
    return result


class UnitDetailsView(View):
    def get(self, request, unitSlug):
        unit = get_object_or_404(Unit.objects.select_related("type", "county_unit"), slug=unitSlug)
        show_empty = request.GET.get("all") == "1"
        year = request.GET.get("year", "")
        if len(year) != 4 or not year.isdecimal() or not int(year):
            year = currentDate.current_year()
        return render(request, "main/unit_details_info.html", {
            "unit": unit, "history": unit_history(unit.items.all(), show_empty=show_empty),
            "show_empty": show_empty,
            "year": int(year),
        })


class MediaInfoUnitView(View):
    def get(self, request, id):
        unit = get_object_or_404(Unit.objects.select_related("type"), pk=id)
        return render(request, "main/modal_info_unit.html", {
            "unit": unit, "history": unit_history(unit.items.all(), media=True),
        })


class MediaInfoCountyView(View):
    def get(self, request, countyCardSlug, year):
        county = get_object_or_404(CountyCard, slug=countyCardSlug)
        paragraphs = list(Paragraph.objects.filter(paragraph__startswith='4260').order_by('paragraph'))
        usage = (
            InvoiceItems.objects.filter(
                unit__county_unit=county, invoice_id__date_of_payment__year=year,
                paragraph__in=paragraphs,
            ).exclude(contract_types__type__icontains='Sprzedaż')
            .values('unit_id', 'paragraph_id')
            .annotate(total=Sum('consumption', default=0))
        )
        amounts = {}
        for item in usage:
            amounts.setdefault(item['unit_id'], {})[item['paragraph_id']] = item['total']
        measures = dict(entry.value for entry in ParagraphEnum)
        rows = [
            {
                'unit': unit,
                'media': [
                    {'paragraph': paragraph, 'total': amounts[unit.pk].get(paragraph.pk, 0),
                     'measure': measures.get(paragraph.paragraph, '').replace('m3', 'm³')}
                    for paragraph in paragraphs
                ],
            }
            for unit in Unit.objects.filter(county_unit=county, pk__in=amounts).select_related('type').order_by('city', 'address')
        ]
        return render(request, 'main/modal_info_county_media.html', {
            'county': county, 'year': year, 'rows': rows,
        })


class MediaInfoAllCountyView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "main.can_see_statistics"

    def get(self, request, year):
        paragraphs = list(Paragraph.objects.filter(paragraph__startswith="4260").order_by("paragraph"))
        usage = (
            InvoiceItems.objects.filter(invoice_id__date_of_payment__year=year, paragraph__in=paragraphs)
            .exclude(contract_types__type__icontains="Sprzedaż")
            .values("unit__county_unit_id", "paragraph_id")
            .annotate(amount=Sum("consumption", default=0)).order_by()
        )
        amounts = {}
        totals = {}
        for entry in usage:
            amounts.setdefault(entry["unit__county_unit_id"], {})[entry["paragraph_id"]] = entry["amount"]
            paragraph_id = entry["paragraph_id"]
            totals[paragraph_id] = totals.get(paragraph_id, 0) + entry["amount"]
        measures = dict(entry.value for entry in ParagraphEnum)
        summary = [
            {"paragraph": paragraph, "total": totals.get(paragraph.pk, 0),
             "measure": measures.get(paragraph.paragraph, "").replace("m3", "m³")}
            for paragraph in paragraphs
        ]
        rows = [
            {"county": county, "media": [
                {"paragraph": paragraph, "total": amounts[county.pk].get(paragraph.pk, 0),
                 "measure": measures.get(paragraph.paragraph, "").replace("m3", "m³")}
                for paragraph in paragraphs
            ]}
            for county in CountyCard.objects.filter(pk__in=amounts).order_by("name")
        ]
        return render(request, "main/modal_info_all_county_media.html", {
            "year": year, "summary": summary, "rows": rows,
        })


class CountyCostUnitListView(View):
    template_name = 'main/cost_list_county_unit.html'

    def get(self, request, countyCardSlug, year):
        county = get_object_or_404(CountyCard, slug=countyCardSlug)
        units = list(Unit.objects.filter(county_unit=county).select_related('type').order_by('city', 'address', 'pk'))
        paragraphs = list(Paragraph.objects.order_by('paragraph'))
        entries = InvoiceItems.objects.filter(
            unit__county_unit=county, invoice_id__date_of_payment__year=year,
        ).values('unit_id', 'paragraph_id').annotate(total=Sum('sum'))
        unit_amounts = {}
        paragraph_amounts = {}
        for entry in entries:
            unit_amounts.setdefault(entry['unit_id'], {})[entry['paragraph_id']] = entry['total']
            paragraph_id = entry['paragraph_id']
            paragraph_amounts[paragraph_id] = paragraph_amounts.get(paragraph_id, 0) + entry['total']

        rows = []
        booked_units = 0
        for unit in units:
            amounts = unit_amounts.get(unit.pk, {})
            costs = [
                {'paragraph': paragraph, 'total': amounts[paragraph.pk]}
                for paragraph in paragraphs if paragraph.pk in amounts
            ]
            if costs:
                booked_units += 1
            rows.append({'unit': unit, 'costs': costs, 'total': sum(cost['total'] for cost in costs)})

        paragraph_totals = [
            {'paragraph': paragraph, 'total': paragraph_amounts[paragraph.pk]}
            for paragraph in paragraphs if paragraph.pk in paragraph_amounts
        ]
        years = set(InvoiceItems.objects.filter(unit__county_unit=county).values_list(
            'invoice_id__date_of_payment__year', flat=True,
        ).distinct())
        years.update((year, currentDate.current_year()))
        report = {
            'rows': rows,
            'paragraphs': paragraph_totals,
            'total': sum(row['total'] for row in rows),
            'booked_units': booked_units,
        }
        return render(request, self.template_name, {
            'county': county, 'year': year, 'report': report,
            'years': sorted(years, reverse=True),
        })


class CreateCSVForCountyUnit(View):
    method = 'CreateCSVForCountyUnit'

    def get(self, request, countyCardSlug, year):
        try:
            nowDate = currentDate.current_date()
            county = CountyCard.objects.get(slug=countyCardSlug)
            units = Unit.objects.filter(county_unit=county)
            paragraphs = Paragraph.objects.all()
            objectDatas = []

            for unit in units:
                policeUnit = f'{unit.type.type_full} {unit.city}'
                status = unit.status
                items = unit.items.all()
                costObjectDict = {}
                address = unit.address
                objectName = unit.object_name

                # Inicjujemy kwoty dla wszystkich paragrafów jako 0
                for paragraph in paragraphs:
                    costObjectDict[paragraph.paragraph] = 0

                for item in items:
                    if item.invoice_id.date_of_payment.year == year:
                        paragraph = item.paragraph.paragraph
                        sumUnit = item.sum
                        costObjectDict[paragraph] += sumUnit

                costObjectList = [{'paragraph': paragraph, 'sum': sumUnit} for paragraph, sumUnit in
                                  costObjectDict.items()]

                objectDatas.append({'unit': policeUnit, 'address': address, 'objectName': objectName, 'status': status,
                                    'objects': costObjectList})
            # Tworzymy słownik do przechowywania sum paragrafów
            paragraphSums = {}
            # Iterujemy przez objectDatas i zliczamy sumy do stopki
            for unit_data in objectDatas:
                for object in unit_data['objects']:
                    paragraph = object['paragraph']
                    sum_value = object['sum']
                    # Dodajemy sumę do istniejącej sumy paragrafu lub inicjujemy nową
                    if paragraph in paragraphSums:
                        paragraphSums[paragraph] += sum_value
                    else:
                        paragraphSums[paragraph] = sum_value
            # ---------------------------------------------
            response = HttpResponse(content_type='text/csv')
            response['Content-Disposition'] = f'attachment; filename="{countyCardSlug} za {year}-koszty.csv"'
            # Ustawienie kodowania utf-8
            response.write(u'\ufeff'.encode('utf8'))
            # Tworzenie obiektu writer i zapis do pliku csv
            writer = csv.writer(response, delimiter=';', dialect='excel', lineterminator='\n')
            # Dodaj linię z tekstem

            response.write(f'Zestawienie kosztów dla {county} ({year} rok). Stan na {nowDate.strftime("%d.%m.%Y")}\n')

            writer.writerow(['Jednostka', 'Adres'] + [paragraph.paragraph for paragraph in paragraphs])
            for row in objectDatas:
                paragtaphSum = [str(item['sum']).replace('.', ',') for item in row['objects']]

                writer.writerow([row['unit'], row['address']] + paragtaphSum)

            writer.writerow(
                ['', 'Razem'] + [str(paragraphSums.get(paragraph, 0)).replace('.', ',') for paragraph in
                                 paragraphSums])

            return response
        except Exception as e:
            return handle_exception(request, e, self.method)


class CreateGraphView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "main.can_see_statistics"

    def get(self, request, year, par):
        if not 1 <= year <= 9999:
            return HttpResponse(status=400)
        paragraph = get_object_or_404(Paragraph, paragraph=par)
        report = annual_costs(year, code=paragraph.paragraph)
        return FileResponse(
            paragraph_chart(paragraph, year, report), content_type="image/png",
            as_attachment=True, filename=f"WIiR-KO_wydatki_{paragraph.slug}_{year}.png",
        )


class CreateCSVForCostListUnitDetails(View):
    method = 'CreateCSVForCostListUnitDetails'

    # TODO priorytetem jest ja funkcja

    def get(self, request, unitSlug, paragraphSlug, year):
        try:
            nowDate = currentDate.current_date()
            unit = get_object_or_404(Unit, slug=unitSlug)
            items = InvoiceItems.objects.filter(unit__slug=unitSlug, paragraph__slug=paragraphSlug,
                                                invoice_id__date__year=year).order_by('-invoice_id__date')

            response = HttpResponse(content_type='text/csv')
            response[
                'Content-Disposition'] = f'attachment; filename="Zestawienie_kosztów_{unit.id} - {nowDate.strftime("%d.%m.%Y")}.csv"'
            # Ustawienie kodowania utf-8
            response.write(u'\ufeff'.encode('utf8'))
            # Tworzenie obiektu writer i zapis do pliku csv
            writer = csv.writer(response, delimiter=';', dialect='excel', lineterminator='\n')
            # response.write(f'Zestawienie jednostek. Stan na {nowDate.strftime("%d.%m.%Y")}\n')
            writer.writerow([f"Zestawienie dokumentów na {year}"])
            writer.writerow([f'Stan na {nowDate.strftime("%d.%m.%Y")}r.'])
            writer.writerow([f'Jednostka: {unit}'])
            writer.writerow(
                ['Data faktury', 'Nr. Dokumentu', 'Okres', 'Nr. licznika', 'Stan licznika', 'Zużycie', 'Kwota',
                 'Typ umowy', 'Informacje'])

            for item in items:
                writer.writerow(
                    [item.invoice_id.date, item.invoice_id.no_invoice, f'{item.period_from} - {item.period_to}',
                     item.measurementSystemNumber, item.counterReading, item.consumption, item.sum, item.contract_types,
                     item.information])

            return response
        except Exception as e:
            return handle_exception(request, e, self.method)

# class CreateBackupDB(View):
#     template_error = 'main/error.html'
#     method = 'CreateBackupDB'
#
#     def get(self, request):
#         try:
#             # Ścieżka do katalogu kopii zapasowej bazy danych
#             BACKUP_FOLDER = os.path.join(settings.BASE_DIR, 'dbBackup')
#
#             # Ścieżka do oryginalnej bazy danych
#             DB_MAIN = os.path.join(settings.BASE_DIR, 'db.sqlite3')
#
#             # Tworzenie katalogu na kopie zapasowe, jeśli nie istnieje
#             if not os.path.exists(BACKUP_FOLDER):
#                 os.makedirs(BACKUP_FOLDER)
#
#             # Generowanie nazwy pliku na podstawie aktualnego czasu
#             timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
#             backup_filename = f"db_backup_{timestamp}.sqlite3"  # Nowa nazwa pliku kopii zapasowej
#
#             # Ścieżka do nowej kopii zapasowej bazy danych
#             NEW_BACKUP_PATH = os.path.join(BACKUP_FOLDER, backup_filename)
#
#             # Wykonanie kopii zapasowej bazy danych z nową nazwą pliku
#             shutil.copy2(DB_MAIN, NEW_BACKUP_PATH)
#             return HttpResponse(status=200)
#         except Exception as e:
#             context = {'error': e, 'method': self.method}
#             logger.error("Error: %s", e)
#             return render(request, self.template_error, context, status=500)

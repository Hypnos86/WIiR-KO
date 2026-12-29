import csv
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from itertools import groupby
from operator import attrgetter
from urllib.parse import urlencode

from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.core.paginator import Paginator
from django.db.models import Count, Q, Sum
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import render
from django.utils.timezone import localdate
from django.views import View

from invoices.models import Invoice, InvoiceItems, Paragraph
from main.models import CountyCard
from units.models import County, TypeUnit, Unit


def csv_download(filename):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}.csv"'
    response.write("\ufeff")
    return response, csv.writer(response, delimiter=";")


class UnitReport(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "units.view_unit"

    def filtered_units(self, params, type_units=None):
        units = Unit.objects.select_related("county_unit", "county_swop", "type")
        query = params.get("q", "").strip()
        kind = type_units or params.get("type", "")
        county = params.get("county", "")
        status = params.get("status", "")
        if query:
            units = units.filter(
                Q(unit_full_name__icontains=query) | Q(object_name__icontains=query)
                | Q(county_swop__name__icontains=query) | Q(county_unit__name__icontains=query)
                | Q(city__icontains=query) | Q(address__icontains=query)
                | Q(type__type_full__icontains=query) | Q(type__type_short__icontains=query)
                | Q(manager__icontains=query) | Q(information__icontains=query)
            )
        if kind:
            units = units.filter(type__type_short=kind)
        if county:
            units = units.filter(county_unit__slug=county)
        if status in ("active", "archive"):
            units = units.filter(status=status == "active")
        filters = {"q": query, "type": kind, "county": county, "status": status}
        return units.order_by("county_unit__id_order", "city", "address", "pk"), filters


class UnitsView(UnitReport):
    def get(self, request, type_units=None):
        units, filters = self.filtered_units(request.GET, type_units)
        counts = units.aggregate(
            active=Count("pk", filter=Q(status=True)),
            archive=Count("pk", filter=Q(status=False)),
            police=Count("pk", filter=Q(manager="Policja")),
            other=Count("pk", filter=~Q(manager="Policja")),
        )
        page = Paginator(units, 50).get_page(request.GET.get("page"))
        return render(request, "main/site_units.html", {
            "units": page, "counts": counts, "filters": filters, "filter_query": urlencode(filters),
            "types": TypeUnit.objects.all(), "counties": CountyCard.objects.all(),
            "year": localdate().year,
        })


class CreateCSVForUnit(UnitReport):
    def get(self, request):
        units, _ = self.filtered_units(request.GET)
        today = localdate().strftime("%d.%m.%Y")
        response, writer = csv_download(f"Zest.Jedn.gr.6 - {today}")
        writer.writerow(["Zestawienie jednostek", f"Stan na {today}r."])
        writer.writerow(["Powiat", "Rozdział", "Rodzaj jednostki", "Adres", "Kod pocztowy",
                         "Miasto", "Nazwa obiektu", "Administrator", "Status obiektu", "Informacje"])
        for unit in units.prefetch_related("county_swop__section").iterator(chunk_size=500):
            writer.writerow([unit.county_swop.name, unit.county_swop.section.first(), unit.type.type_full,
                             unit.address, unit.zip_code, unit.city, unit.object_name, unit.manager,
                             unit.status, unit.information])
        return response


def payment_range(params):
    try:
        start = date.fromisoformat(params.get("from", ""))
        end = date.fromisoformat(params.get("to", ""))
    except ValueError:
        raise ValueError("Podaj obie daty w prawidłowym formacie.") from None
    if start > end:
        raise ValueError("Data początkowa nie może być późniejsza niż końcowa.")
    return start, end


def payment_report(start, end):
    invoices = Invoice.objects.filter(date_of_payment__range=(start, end)).select_related(
        "doc_types"
    ).order_by("date_of_payment", "no_invoice", "pk")
    days = []
    missing = 0
    for day, group in groupby(invoices.iterator(), key=attrgetter("date_of_payment")):
        documents = list(group)
        missing += sum(doc.sum is None for doc in documents)
        total = sum((doc.sum for doc in documents if doc.sum is not None), Decimal(0))
        days.append({"date": day, "documents": documents, "total": total})
    return {
        "days": days, "missing": missing,
        "count": sum(len(day["documents"]) for day in days),
        "total": sum((day["total"] for day in days), Decimal(0)),
    }


class TrezorViews(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "main.can_use_trezor"

    def get(self, request):
        today = localdate()
        first = today.replace(day=1)
        last = today.replace(day=monthrange(today.year, today.month)[1])
        context = {
            "shortcuts": [
                ("Dziś", today, today), ("Najbliższe 7 dni", today, today + timedelta(days=6)),
                ("Ten miesiąc", first, last),
                ("Ten rok", date(today.year, 1, 1), date(today.year, 12, 31)),
            ],
            "date_from": request.GET.get("from", ""), "date_to": request.GET.get("to", ""),
        }
        try:
            if "from" in request.GET or "to" in request.GET:
                start, end = payment_range(request.GET)
            else:
                start, end = first, last
        except ValueError as error:
            context["error"] = str(error)
        else:
            context.update(date_from=start.isoformat(), date_to=end.isoformat(), start=start, end=end,
                           report=payment_report(start, end))
        return render(request, "main/site_trezor.html", context)


def money(amount):
    return f"{amount:.2f}".replace(".", ",")


class CreateCSVForTrezor(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "main.can_use_trezor"

    def get(self, request):
        try:
            start, end = payment_range(request.GET)
        except ValueError as error:
            return HttpResponseBadRequest(str(error))
        mode = request.GET.get("mode", "daily")
        if mode not in ("daily", "documents"):
            return HttpResponseBadRequest("Nieznany rodzaj zestawienia.")
        report = payment_report(start, end)
        label = "dziennie" if mode == "daily" else "dokumenty"
        response, writer = csv_download(f"Trezor_{label}_{start}_{end}")
        if mode == "daily":
            writer.writerow(["Termin płatności", "Liczba dokumentów", "Bez kwoty", "Suma znanych kwot [zł]"])
            for day in report["days"]:
                docs = day["documents"]
                missing = sum(doc.sum is None for doc in docs)
                writer.writerow([day["date"].strftime("%d.%m.%Y"), len(docs), missing,
                                 money(day["total"]) if missing < len(docs) else ""])
        else:
            writer.writerow(["Termin płatności", "Rodzaj", "Numer dokumentu", "Data wystawienia",
                             "Data wpływu", "Kwota brutto [zł]", "Uwagi"])
            for day in report["days"]:
                for doc in day["documents"]:
                    writer.writerow([
                        day["date"].strftime("%d.%m.%Y"), csv_text(doc.doc_types.type),
                        csv_text(doc.no_invoice), doc.date.strftime("%d.%m.%Y"),
                        doc.date_receipt.strftime("%d.%m.%Y"),
                        money(doc.sum) if doc.sum is not None else "",
                        "Brak kwoty" if doc.sum is None else "",
                    ])
        return response


def csv_text(value):
    # Pola tekstowe w arkuszu nie powinny działać jak formuły.
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def payment_years():
    return sorted({localdate().year, *(d.year for d in Invoice.objects.dates("date_of_payment", "year"))},
                  reverse=True)


def annual_costs(year, code="", posted_only=False):
    paragraphs = Paragraph.objects.order_by("paragraph")
    if code:
        paragraphs = paragraphs.filter(paragraph=code)
    paragraphs = list(paragraphs)
    # Jeden wynik na jednostkę SWOP i paragraf, także gdy korekty zerują sumę.
    amounts = InvoiceItems.objects.filter(
        invoice_id__date_of_payment__year=year, paragraph__in=paragraphs
    ).values("unit__county_swop_id", "paragraph_id").annotate(total=Sum("sum")).order_by()
    cells = {(r["unit__county_swop_id"], r["paragraph_id"]): r["total"] for r in amounts}
    booked = {county for county, _ in cells}
    if posted_only:
        used = {paragraph for _, paragraph in cells}
        paragraphs = [p for p in paragraphs if p.pk in used]
    totals = [Decimal(0)] * len(paragraphs)
    rows = []
    for county in County.objects.prefetch_related("section").order_by("id_order", "pk"):
        if posted_only and county.pk not in booked:
            continue
        values = [cells.get((county.pk, p.pk)) for p in paragraphs]
        row_total = Decimal(0)
        for index, value in enumerate(values):
            if value is not None:
                totals[index] += value
                row_total += value
        section = county.section.first()
        rows.append({"name": county.name, "section": section.section if section else "—",
                     "amounts": values, "total": row_total})
    return {"rows": rows, "paragraphs": paragraphs, "totals": totals,
            "total": sum(totals, Decimal(0)), "booked_count": len(booked)}


class StatisticsView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "main.can_see_statistics"
    export = False

    def get(self, request, year=None):
        year = localdate().year if year is None else year
        if not 1 <= year <= 9999:
            return HttpResponseBadRequest("Nieprawidłowy rok.")
        code = request.GET.get("paragraph", "")
        posted_only = request.GET.get("posted") == "1"
        report = annual_costs(year, code, posted_only)
        if self.export:
            response, writer = csv_download(f"Statystyki_{year}")
            writer.writerow(["Jednostka", "Rozdział", "Razem [zł]"] +
                            [f"§ {p.paragraph}" for p in report["paragraphs"]])
            for row in report["rows"]:
                writer.writerow([csv_text(row["name"]), row["section"], money(row["total"])] +
                                [money(v) if v is not None else "" for v in row["amounts"]])
            writer.writerow(["Razem", "", money(report["total"])] + [money(v) for v in report["totals"]])
            return response
        for row in report["rows"]:
            row["cells"] = list(zip(report["paragraphs"], row["amounts"]))
        report["total_cells"] = list(zip(report["paragraphs"], report["totals"]))
        return render(request, "main/site_statistics.html", {
            "year": year, "years": sorted(set(payment_years()) | {year}, reverse=True),
            "all_paragraphs": Paragraph.objects.order_by("paragraph"),
            "report": report, "code": code, "posted": posted_only,
        })

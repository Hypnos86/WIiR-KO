import csv
import logging
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.views import View
from invoices.models import Invoice, InvoiceItems, DocumentTypes, ContractTypes
from invoices.forms import InvoiceForm, InvoiceItemsForm
from django.db.models import Sum, F
from django.utils import timezone
from core.data_db import ParagraphEnum

logger = logging.getLogger(__name__)

TEMPLATE_ERROR = "main/error.html"


def handle_exception(request, e, method):
    context = {
        "error": e,
        "method": method,
    }
    logger.error("Error: %s", e)
    return render(request, TEMPLATE_ERROR, context)


class NewInvoiceView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "invoices.add_invoice"
    template_name = "invoices/form_invoice.html"

    def get(self, request):
        form = InvoiceForm(initial={
            "doc_types": DocumentTypes.objects.first(),
            "date_receipt": timezone.localdate(),
        })
        return render(request, self.template_name, {"form": form, "new": True})

    def post(self, request):
        form = InvoiceForm(request.POST)
        if form.is_valid():
            form.instance.author = request.user
            invoice = form.save()
            messages.success(request, "Utworzono dokument.")
            return redirect("invoices:addItems", invoiceSlug=invoice.slug)
        return render(request, self.template_name, {"form": form, "new": True})


class EditInvoiceView(LoginRequiredMixin, PermissionRequiredMixin, View):
    template_name = "invoices/form_invoice.html"

    def get_permission_required(self):
        if self.request.method == "POST" or self.request.GET.get("edit") == "1":
            return ("invoices.change_invoice",)
        return ("invoices.view_invoice",)

    def get(self, request, invoiceSlug):
        invoice = get_object_or_404(Invoice.objects.select_related("doc_types"), slug=invoiceSlug)
        form = InvoiceForm(instance=invoice) if request.GET.get("edit") == "1" else None
        return render(request, self.template_name, {"invoice": invoice, "form": form})

    def post(self, request, invoiceSlug):
        invoice = get_object_or_404(Invoice, slug=invoiceSlug)
        form = InvoiceForm(request.POST, instance=invoice)
        if form.is_valid():
            form.instance.author = request.user
            invoice = form.save()
            messages.success(request, "Zapisano zmiany dokumentu.")
            return redirect("invoices:editInvoice", invoiceSlug=invoice.slug)
        # ModelForm przypisuje poprawne pola do instancji nawet przy błędzie innego pola.
        invoice.refresh_from_db()
        return render(request, self.template_name, {"invoice": invoice, "form": form})


class AddInvoiceItemsView(LoginRequiredMixin, PermissionRequiredMixin, View):
    template_name = "invoices/form_items.html"
    editing = False

    def get_permission_required(self):
        if self.editing:
            return ("invoices.change_invoiceitems",)
        if self.request.method == "POST":
            return ("invoices.add_invoiceitems",)
        return ("invoices.view_invoice",)

    def get(self, request, invoiceSlug, itemId=None):
        return self.show_form(request, invoiceSlug, itemId)

    def post(self, request, invoiceSlug, itemId=None):
        return self.show_form(request, invoiceSlug, itemId)

    def show_form(self, request, slug, item_id):
        invoice = get_object_or_404(Invoice.objects.select_related("doc_types"), slug=slug)
        items = invoice.items.select_related("unit__type", "section", "group", "paragraph", "contract_types")
        item = get_object_or_404(items, pk=item_id) if self.editing else None
        initial = {} if item else {"contract_types": ContractTypes.objects.first()}
        form = InvoiceItemsForm(request.POST if request.method == "POST" else None,
                                instance=item, initial=initial)
        if form.is_valid():
            instance = form.save(commit=False)
            instance.invoice_id = invoice
            instance.author = request.user
            instance.save()
            messages.success(request, "Zapisano zmiany pozycji." if self.editing else "Dodano pozycję.")
            return redirect("invoices:addItems", invoiceSlug=slug)

        sums = items.values("section__section", "section__name").annotate(total=Sum("sum")).order_by("section__section")
        measures = {code: unit.replace("m3", "m³") for code, unit in (entry.value for entry in ParagraphEnum)}
        for row in items:
            row.measure = measures.get(row.paragraph.paragraph, "")
        return render(request, self.template_name, {
            "form": form, "invoice": invoice, "items": items, "section_totals": sums, "measures": measures,
            "edit_item": self.editing, "item_id": item_id, "on_items": True,
        })


class EditInvoiceItemsView(AddInvoiceItemsView):
    editing = True


class DeleteInvoiceView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "invoices.delete_invoice"

    def post(self, request, invoiceSlug):
        get_object_or_404(Invoice, slug=invoiceSlug).delete()
        return redirect("main:invoiceSite")


class DeleteInvoiceItemView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "invoices.delete_invoiceitems"

    def post(self, request, invoiceSlug, item_id):
        get_object_or_404(InvoiceItems, pk=item_id, invoice_id__slug=invoiceSlug).delete()
        messages.success(request, "Usunięto pozycję.")
        return redirect("invoices:addItems", invoiceSlug=invoiceSlug)


class CreateCSVForItems(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "invoices.view_invoice"
    method = 'CreateCSVForItems'

    def get(self, request, invoice_id):
        try:
            invoice = get_object_or_404(Invoice, pk=invoice_id)
            objectsForFile = invoice.items.values(
                "section__section", county=F("unit__county_swop__name")
            ).annotate(sum=Sum("sum")).order_by("section__section", "county")

            response = HttpResponse(content_type='text/csv')
            response['Content-Disposition'] = f'attachment; filename="Podzial_{invoice.slug}.csv"'
            # Ustawienie kodowania utf-8
            response.write(u'\ufeff'.encode('utf8'))

            # Tworzenie obiektu writer i zapis do pliku csv
            writer = csv.writer(response, delimiter=';', dialect='excel', lineterminator='\n')
            # Dodaj linię z tekstem "Załącznik do faktury {invoices}"
            response.write(f'Załącznik do faktury {invoice}\n')
            writer.writerow(['Rozdział', 'Powiat', 'Kwota'])
            for row in objectsForFile:
                strSum = str(row['sum'])
                rowSum = strSum.replace('.', ',')
                writer.writerow([row['section__section'] or '—', row['county'], rowSum])
            return response
        except Exception as e:
            return handle_exception(request, e, self.method)


class HandleRequestView(LoginRequiredMixin, PermissionRequiredMixin, View):
    permission_required = "invoices.view_invoice"

    def get(self, request, invoiceSlug):
        invoice = get_object_or_404(Invoice, slug=invoiceSlug)
        params = request.GET
        try:
            unit, contract, paragraph = (int(params[key]) for key in
                                         ("unit_id", "contractTypes_id", "paragraph_id"))
            exclude = int(params.get("exclude", 0))
        except (ValueError, KeyError):
            return JsonResponse({"error": "Niepoprawne parametry."}, status=400)

        history = InvoiceItems.objects.filter(
            unit_id=unit, contract_types_id=contract, paragraph_id=paragraph,
            invoice_id__date__lte=invoice.date,
        )
        if exclude:
            current = get_object_or_404(invoice.items, pk=exclude)
            history = history.exclude(pk=exclude).filter(period_to__lt=current.period_from)
        fields = ("period_from", "period_to", "counterReading", "consumption", "measurementSystemNumber")
        previous = history.order_by("-period_to", "-pk").values(*fields).first()
        return JsonResponse(previous or dict.fromkeys(fields))

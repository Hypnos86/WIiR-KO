from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth.models import Group as AuthGroup, Permission, User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.timezone import localdate

from invoices.models import (ContractTypes, DocumentTypes, Group, Invoice,
                             InvoiceItems, Paragraph, Section)
from main.models import CountyCard
from units.models import County, TypeUnit, Unit


ACCESS_GROUPS = {
    "Jednostki - podgląd": ("units.view_unit",),
    "Jednostki - edycja": ("units.view_unit", "units.add_unit", "units.change_unit"),
    "Faktury - podgląd": ("invoices.view_invoice", "invoices.view_invoiceitems"),
    "Faktury - edycja": (
        "invoices.view_invoice", "invoices.add_invoice", "invoices.change_invoice",
        "invoices.view_invoiceitems", "invoices.add_invoiceitems", "invoices.change_invoiceitems",
    ),
    "Faktury - usuwanie": (
        "invoices.view_invoice", "invoices.view_invoiceitems",
        "invoices.delete_invoice", "invoices.delete_invoiceitems",
    ),
    "Statystyki": ("main.can_see_statistics",),
    "Trezor": ("main.can_use_trezor",),
}


class Command(BaseCommand):
    help = "Uzupełnia puste słowniki i grupy dostępu. Opcjonalnie dodaje dane demonstracyjne."

    def add_arguments(self, parser):
        parser.add_argument("--demo", action="store_true", help="Dodaj dane demonstracyjne")

    @transaction.atomic
    def handle(self, *args, **options):
        for model, initialize in (
            (CountyCard, CountyCard.create_county_cards),
            (County, County.create_county),
            (TypeUnit, TypeUnit.create_type_unit),
            (Section, Section.create_section),
            (Group, Group.create_group),
            (Paragraph, Paragraph.create_paragraph),
            (DocumentTypes, DocumentTypes.create_type),
            (ContractTypes, ContractTypes.create_contract_types),
        ):
            if not model.objects.exists():
                initialize()
        self.seed_access_groups()
        if options["demo"]:
            self.seed_demo()
        self.stdout.write(self.style.SUCCESS("Inicjalizacja zakończona."))

    def seed_access_groups(self):
        for name, labels in ACCESS_GROUPS.items():
            group, created = AuthGroup.objects.get_or_create(name=name)
            if not created:
                continue
            permissions = []
            for label in labels:
                app_label, codename = label.split(".", 1)
                try:
                    permission = Permission.objects.get(
                        content_type__app_label=app_label, codename=codename,
                    )
                except Permission.DoesNotExist as exc:
                    raise CommandError(f"Brakuje uprawnienia {label}. Uruchom migracje.") from exc
                permissions.append(permission)
            group.permissions.set(permissions)

    def seed_demo(self):
        author, created = User.objects.get_or_create(
            username="wiir_demo", defaults={"is_active": False, "first_name": "DEMO"}
        )
        if created:
            author.set_unusable_password()
            author.save(update_fields=["password"])
        elif author.is_active or author.has_usable_password():
            raise CommandError("Nazwa wiir_demo jest już zajęta.")

        today = localdate()
        section = Section.objects.get(section="75405")
        for i, city in enumerate(("Chodzież", "Czarnków", "Gniezno", "Gostyń", "Jarocin"), 1):
            county = County.objects.get(name=city)
            if not county.section.exists():
                section.swop_id.add(county)
            unit, _ = Unit.objects.get_or_create(
                author=author, object_name=f"DEMO {i}", defaults={
                    "county_unit": CountyCard.objects.get(name=city), "county_swop": county,
                    "type": TypeUnit.objects.get(type_short="KPP"), "city": city,
                    "address": f"ul. Przykładowa {i}", "zip_code": "00-000",
                },
            )
            for year in (today.year - 1, today.year):
                for month in sorted({1, min(6, today.month), today.month}):
                    start = date(year, month, 1)
                    issued = start.replace(day=min(today.day, 15))
                    invoice, new = Invoice.objects.get_or_create(
                        author=author, no_invoice=f"DEMO/{year}/{month:02}/{i}",
                        defaults={"date": issued, "date_receipt": issued,
                                  "date_of_payment": issued + timedelta(days=14),
                                  "doc_types": DocumentTypes.objects.get(type="Faktura"),
                                  "information": "Dane demonstracyjne"},
                    )
                    if not new:
                        continue
                    for code, price in (("4260-01", "0.91"), ("4260-04", "5.12")):
                        usage = (i * 13 + month + year % 10) * (10 if code == "4260-01" else 1)
                        InvoiceItems.objects.create(
                            author=author, invoice_id=invoice, unit=unit,
                            contract_types=ContractTypes.objects.get(type="Kompleksowa"),
                            paragraph=Paragraph.objects.get(paragraph=code),
                            period_from=start, period_to=issued, consumption=usage,
                            sum=usage * Decimal(price),
                        )

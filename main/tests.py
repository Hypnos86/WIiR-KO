import csv
from copy import copy
from datetime import timedelta
from decimal import Decimal
from io import BytesIO, StringIO

from PIL import Image

from django.contrib.auth.models import Group as AuthGroup, Permission, User
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils.timezone import localdate, localtime, now

from invoices.models import Invoice, InvoiceItems
from main.management.commands.init_data import ACCESS_GROUPS
from units.models import Unit


class ApplicationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("init_data", demo=True, stdout=StringIO())
        cls.admin = User.objects.create_superuser("admin", password=None)
        cls.invoice = Invoice.objects.first()
        cls.item = cls.invoice.items.first()

    def test_seed_repeatable(self):
        counts = (Unit.objects.count(), Invoice.objects.count(), InvoiceItems.objects.count(), AuthGroup.objects.count())
        call_command("init_data", demo=True, stdout=StringIO())
        self.assertEqual(counts, (Unit.objects.count(), Invoice.objects.count(), InvoiceItems.objects.count(), AuthGroup.objects.count()))
        self.assertFalse(self.invoice.author.is_active)
        self.assertFalse(self.invoice.author.has_usable_password())

    def test_access_groups_have_expected_permissions(self):
        self.assertEqual(set(AuthGroup.objects.values_list("name", flat=True)), set(ACCESS_GROUPS))
        for name, labels in ACCESS_GROUPS.items():
            with self.subTest(name=name):
                actual = {
                    f"{app}.{code}" for app, code in AuthGroup.objects.get(name=name).permissions.values_list(
                        "content_type__app_label", "codename"
                    )
                }
                self.assertEqual(actual, set(labels))

    def test_access_groups_limit_views(self):
        reader = User.objects.create_user("group_reader")
        reader.groups.add(AuthGroup.objects.get(name="Statystyki"))
        self.client.force_login(reader)
        graph_url = reverse("main:createGraph", args=[localdate().year, self.item.paragraph.paragraph])
        self.assertContains(self.client.get(reverse("main:statisticsSite")), graph_url)
        self.assertEqual(self.client.get(graph_url).status_code, 200)
        self.assertEqual(self.client.get(reverse("main:invoiceSite")).status_code, 403)
        self.assertEqual(self.client.get(reverse("main:unitsSite")).status_code, 403)

        reader.groups.add(AuthGroup.objects.get(name="Faktury - podgląd"))
        reader = User.objects.get(pk=reader.pk)
        self.client.force_login(reader)
        self.assertEqual(self.client.get(reverse("main:invoiceSite")).status_code, 200)
        self.assertEqual(self.client.get(reverse("invoices:editInvoice", args=[self.invoice.slug])).status_code, 200)
        self.assertEqual(self.client.get(reverse("invoices:newInvoice")).status_code, 403)
        self.assertEqual(self.client.get(reverse("invoices:editInvoice", args=[self.invoice.slug]), {"edit": 1}).status_code, 403)

    def test_county_cost_view_uses_payment_year(self):
        unit = self.item.unit
        Invoice.objects.filter(pk=self.invoice.pk).update(date="2030-12-31", date_of_payment="2031-01-15")
        url = reverse("main:countyCostUnit", args=[unit.county_unit.slug, 2031])
        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)
        self.assertTemplateNotUsed(page, "main/error.html")
        self.assertEqual(page.context["report"]["total"], self.invoice.sum)
        self.assertEqual(page.context["report"]["booked_units"], 1)
        self.assertContains(page, reverse("main:csvForCountyUnit", args=[unit.county_unit.slug, 2031]))
        self.assertContains(page, reverse("main:unitDetailsInfo", args=[unit.slug]))
        archive = self.client.get(reverse("main:archiveYearsUnitCost", args=[unit.county_unit.slug]))
        self.assertTemplateNotUsed(archive, "main/error.html")
        self.assertContains(archive, url)
        media = self.client.get(reverse("main:mediaInfoCountyModal", args=[unit.county_unit.slug, 2031]))
        self.assertEqual(media.status_code, 200)
        self.assertTemplateNotUsed(media, "main/error.html")
        self.assertEqual(len(media.context["rows"]), 1)
        water = next(item for item in media.context["rows"][0]["media"] if item["paragraph"].paragraph == "4260-04")
        self.assertEqual(water["measure"], "m³")
        self.assertEqual(water["total"], self.invoice.items.get(paragraph__paragraph="4260-04").consumption)
        self.assertEqual(self.client.get(reverse("main:countyCostUnit", args=[unit.county_unit.slug, 2040])).context["report"]["total"], 0)
        self.assertEqual(self.client.get(reverse("main:countyCostUnit", args=["unknown", 2031])).status_code, 404)

    def test_total_after_edit_and_delete(self):
        self.item.sum += Decimal("3.55")
        self.item.save()
        total = self.invoice.sum + Decimal("3.55")
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.sum, total)
        self.invoice.items.all().delete()
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.sum, 0)

    def test_protected_deletion(self):
        url = reverse("invoices:deleteInvoiceItem", args=[self.invoice.slug, self.item.pk])
        self.client.force_login(User.objects.create_user("reader"))
        self.assertEqual(self.client.post(url).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(url).status_code, 405)
        other = Invoice.objects.exclude(pk=self.invoice.pk).first()
        mismatch = reverse("invoices:deleteInvoiceItem", args=[other.slug, self.item.pk])
        self.assertEqual(self.client.post(mismatch).status_code, 404)
        self.assertEqual(self.client.post(url).status_code, 302)
        self.assertFalse(InvoiceItems.objects.filter(pk=self.item.pk).exists())

    def test_invoice_form_and_search(self):
        self.client.force_login(self.admin)
        data = {"no_invoice": "TEST/1", "date": "2026-03-01", "date_receipt": "2026-03-02",
                "date_of_payment": "2026-03-12", "doc_types": self.invoice.doc_types_id}
        self.assertEqual(self.client.post(reverse("invoices:newInvoice"), data).status_code, 302)
        invoice = Invoice.objects.get(no_invoice="TEST/1")
        item = self.item
        fields = {"unit": item.unit_id, "paragraph": item.paragraph_id,
                  "contract_types": item.contract_types_id, "sum": "10.40",
                  "period_from": "2026-02-01", "period_to": "2026-02-28"}
        url = reverse("invoices:addItems", args=[invoice.slug])
        self.assertEqual(self.client.post(url, fields).status_code, 302)
        data["sum"] = "900.00"
        edit = reverse("invoices:editInvoice", args=[invoice.slug])
        self.assertEqual(self.client.post(edit, data).status_code, 302)
        invoice.refresh_from_db()
        self.assertEqual(invoice.sum, Decimal("10.40"))
        results = self.client.get(reverse("main:invoiceSite"), {"q": " TEST/1 "})
        self.assertEqual(results.context["invoices"][0].item_count, 1)

    def test_views(self):
        unit = self.item.unit
        year = localdate().year
        for name, args in [("main:welcome", []), ("main:showHelpModal", []),
                           ("main:unitCountyMain", [unit.county_unit.slug]),
                           ("main:unit_details", [unit.county_unit.slug, unit.slug, year]),
                           ("main:genreMain", [])]:
            with self.subTest(name=name):
                response = self.client.get(reverse(name, args=args))
                self.assertEqual(response.status_code, 200)
                self.assertTemplateNotUsed(response, "main/error.html")
        self.client.force_login(self.admin)
        for name, args in [
            ("main:welcome", []), ("main:statisticsSite", []), ("main:invoiceSite", []),
            ("main:unitsSite", []), ("main:trezorSite", []), ("units:newUnit", []),
            ("invoices:newInvoice", []), ("invoices:editInvoice", [self.invoice.slug]),
            ("invoices:addItems", [self.invoice.slug]),
            ("invoices:editItems", [self.invoice.slug, self.item.pk]),
            ("main:infoInvoice", [self.invoice.pk]),
            ("invoices:createFile", [self.invoice.pk]),
            ("main:createGraph", [year, "4260-01"]),
        ]:
            with self.subTest(name=name):
                response = self.client.get(reverse(name, args=args))
                self.assertEqual(response.status_code, 200)
                self.assertTemplateNotUsed(response, "main/error.html")
        self.assertEqual(self.client.post(reverse("logout")).status_code, 302)

    def test_login_feedback_inside_dialog(self):
        response = self.client.post(reverse("main:loginApp"), {
            "username": "absent", "password": "invalid",
        }, follow=True)
        self.assertContains(response, 'id="login-error"', count=1)
        self.assertNotContains(response, 'id="logOut"')
        self.assertContains(response, 'autocomplete="current-password"')
        self.assertNotContains(self.client.get(reverse("main:welcome")), 'id="login-error"')

    def test_unit_pages_and_filtered_export(self):
        self.client.force_login(self.admin)
        unit = self.item.unit
        Unit.objects.bulk_create([
            Unit(county_unit=unit.county_unit, county_swop=unit.county_swop, type=unit.type,
                 address=f"Test {n}", city=unit.city, object_name="Testowa seria",
                 slug=f"test-{n}", status=n != 0, author=self.admin)
            for n in range(52)
        ])
        filters = {"q": "Testowa seria", "county": unit.county_unit.slug,
                   "type": unit.type.type_short, "status": "active"}
        page = self.client.get(reverse("main:unitsSite"), {**filters, "page": 2})
        self.assertEqual(len(page.context["units"]), 1)
        self.assertEqual(page.context["counts"]["active"], 51)
        self.assertContains(page, "q=Testowa+seria")
        data = self.client.get(reverse("main:csvForUnit"), filters).content.decode()
        self.assertEqual(data.count("Testowa seria"), 51)
        self.assertNotIn("Test 0;", data)
        self.assertNotIn("DEMO", data)

    def test_payment_range_and_export(self):
        self.client.force_login(self.admin)
        day = "2021-02-28"
        for doc, amount in zip(Invoice.objects.all()[:3], ["12.57", "-13.57", None]):
            Invoice.objects.filter(pk=doc.pk).update(sum=amount, date_of_payment=day)
        params = {"from": day, "to": day}
        response = self.client.get(reverse("main:trezorSite"), params)
        self.assertContains(response, "Brak kwoty")
        report = response.context["report"]
        self.assertEqual(report["count"], 3)
        self.assertEqual(report["missing"], 1)
        self.assertEqual(report["total"], Decimal("-1.00"))
        self.assertEqual(report["days"][0]["total"], Decimal("-1.00"))
        daily = self.client.get(reverse("main:csvForTrezor"), params)
        lines = list(csv.reader(StringIO(daily.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(lines[1:], [["28.02.2021", "3", "1", "-1,00"]])
        details = self.client.get(reverse("main:csvForTrezor"), {**params, "mode": "documents"})
        docs = list(csv.DictReader(StringIO(details.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(len(docs), 3)
        self.assertCountEqual([row["Kwota brutto [zł]"] for row in docs], ["12,57", "-13,57", ""])
        self.assertEqual(sum(row["Uwagi"] == "Brak kwoty" for row in docs), 1)

    def test_export_distinguishes_zero_and_missing(self):
        self.client.force_login(self.admin)
        for doc, day, value in zip(Invoice.objects.all()[:2], ["2020-03-01", "2020-03-03"], [0, None]):
            Invoice.objects.filter(pk=doc.pk).update(sum=value, date_of_payment=day)
        params = {"from": "2020-03-01", "to": "2020-03-04"}
        data = self.client.get(reverse("main:csvForTrezor"), params).content.decode("utf-8-sig")
        rows = list(csv.reader(StringIO(data), delimiter=";"))
        self.assertEqual(rows[1:], [["01.03.2020", "1", "0", "0,00"], ["03.03.2020", "1", "1", ""]])

    def test_statistics_payment_year_and_totals(self):
        self.client.force_login(self.admin)
        Invoice.objects.filter(pk=self.invoice.pk).update(date_of_payment="2020-01-03", date="2019-12-30")
        params = {"paragraph": self.item.paragraph.paragraph, "posted": "1"}
        page = self.client.get(reverse("main:statisticYear", args=[2020]), params)
        self.assertIn(2020, page.context["years"])
        report = page.context["report"]
        self.assertEqual(report["total"], self.item.sum)
        self.assertEqual(len(report["rows"]), 1)
        self.assertEqual(len(report["paragraphs"]), 1)
        data = self.client.get(reverse("main:csvForCountyYearSum", args=[2020]), params)
        rows = list(csv.reader(StringIO(data.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual(rows[1][2:], rows[-1][2:])
        self.assertEqual(Decimal(rows[-1][2].replace(",", ".")), self.item.sum)
        media = self.client.get(reverse("main:mediaInfoAllCountyModal", args=[2020]))
        self.assertContains(media, self.item.unit.county_unit.name)
        self.assertContains(media, 'class="stats-media-summary"')
        self.assertEqual(len(media.context["rows"]), 1)
        electricity = next(entry for entry in media.context["summary"] if entry["paragraph"].paragraph == "4260-01")
        self.assertEqual(electricity["total"], self.invoice.items.get(paragraph__paragraph="4260-01").consumption)
        water = next(entry for entry in media.context["summary"] if entry["paragraph"].paragraph == "4260-04")
        self.assertEqual(water["measure"], "m³")
        self.assertContains(self.client.get(reverse("main:mediaInfoAllCountyModal", args=[2011])),
                            "Brak danych o zużyciu mediów")

    def test_invoice_filters_and_total(self):
        self.client.force_login(self.admin)
        Invoice.objects.filter(pk=self.invoice.pk).update(date_of_payment="2020-04-03")
        params = {"year": "2020", "kind": self.invoice.doc_types.type}
        url = reverse("main:invoiceSite")
        page = self.client.get(url, params)
        self.assertEqual(page.context["summary"]["total"], self.invoice.sum)
        self.assertEqual(page.context["invoices"].paginator.count, 1)
        self.assertContains(page, self.invoice.no_invoice)
        params["incomplete"] = "1"
        self.assertContains(self.client.get(url, params), "Nie znaleziono dokumentów")
        Invoice.objects.filter(pk=self.invoice.pk).update(sum=None)
        page = self.client.get(url, params)
        self.assertEqual(page.context["summary"]["missing"], 1)
        self.assertEqual(page.context["invoices"][0].item_count, 2)

    def test_invalid_or_empty_period(self):
        self.client.force_login(self.admin)
        for params in ({"from": "2023-02-29"}, {"from": "2026-02-05", "to": "2026-02-04"}):
            self.assertContains(self.client.get(reverse("main:trezorSite"), params), 'role="alert"')
            self.assertEqual(self.client.get(reverse("main:csvForTrezor"), params).status_code, 400)
        empty = self.client.get(reverse("main:trezorSite"), {"from": "2020-01-01", "to": "2020-01-01"})
        self.assertContains(empty, "W tym okresie nie ma dokumentów")

    def test_report_permissions(self):
        user = User.objects.create_user("reports")
        self.client.force_login(user)
        for name in ("unitsSite", "csvForUnit", "trezorSite", "csvForTrezor",
                     "invoiceSite", "statisticsSite", "csvForCountySumCurrentYear"):
            self.assertEqual(self.client.get(reverse("main:" + name)).status_code, 403)
        user.user_permissions.add(Permission.objects.get(codename="can_use_trezor"))
        self.assertContains(self.client.get(reverse("main:trezorSite")), "Weryfikacja zapotrzebowania")

    def test_unit_cost_card_includes_all_items_in_totals(self):
        unit = self.item.unit
        item = self.item
        year = self.invoice.date.year
        for _ in range(5):
            item.pk = None
            item.save()
        url = reverse("main:unit_details", args=[unit.county_unit.slug, unit.slug, year])
        response = self.client.get(url)
        costs = unit.items.filter(invoice_id__date__year=year)
        self.assertEqual(response.context["total"], sum(row.sum for row in costs))
        self.assertEqual(response.context["document_count"], len({row.invoice_id_id for row in costs}))
        section = next(s for s in response.context["sections"] if s["paragraph"] == item.paragraph)
        self.assertEqual(len(section["preview"]), 4)
        self.assertGreater(section["count"], 4)
        self.assertEqual(section["total"], sum(row.sum for row in costs if row.paragraph_id == item.paragraph_id))
        self.assertContains(response, "Widoczne najnowsze 4")
        self.assertContains(response, reverse("main:unitCostList", args=[
            unit.county_unit.slug, unit.slug, item.paragraph.slug, year,
        ]))
        empty = self.client.get(reverse("main:unit_details", args=[unit.county_unit.slug, unit.slug, 2010]))
        self.assertContains(empty, "Brak dokumentów wystawionych w 2010")
        self.assertContains(empty, url)

    def test_paragraph_summary_and_update_cover_all_pages(self):
        item = self.item
        unit = item.unit
        year = item.invoice_id.date.year
        url = reverse("main:unitCostList", args=[
            unit.county_unit.slug, unit.slug, item.paragraph.slug, year,
        ])
        copies = [copy(item) for _ in range(41)]
        for row in copies:
            row.pk = None
        InvoiceItems.objects.bulk_create(copies)
        rows = unit.items.filter(paragraph=item.paragraph, invoice_id__date__year=year)
        latest = now().replace(microsecond=0)
        rows.update(change_date=latest - timedelta(days=2))
        rows.filter(pk=item.pk).update(change_date=latest)
        for page in (1, 2):
            response = self.client.get(url, {"page": page})
            self.assertContains(response, "Ostatnia aktualizacja:")
            self.assertContains(response, localtime(latest).strftime("%d.%m.%Y r. · %H:%M"))
            self.assertEqual(response.context["summary"]["total"], sum(row.sum for row in rows))
            self.assertEqual(response.context["summary"]["documents"], rows.values("invoice_id").order_by().distinct().count())
            self.assertContains(response, reverse("main:infoInvoice", args=[item.invoice_id_id]))
        empty = self.client.get(reverse("main:unitCostList", args=[
            unit.county_unit.slug, unit.slug, item.paragraph.slug, 2010,
        ]))
        self.assertContains(empty, "Ostatnia aktualizacja:")
        self.assertContains(empty, "brak wpisów")

    def test_unit_history_uses_payment_year_and_preserves_return_year(self):
        unit = self.item.unit
        url = reverse("main:unitDetailsInfo", args=[unit.slug])
        Invoice.objects.filter(pk=self.invoice.pk).update(date="2019-12-27", date_of_payment="2020-01-03")
        page = self.client.get(url, {"year": 2019})
        history = page.context["history"]
        self.assertIn(2020, history["years"])
        self.assertNotIn(2019, history["years"])
        self.assertEqual(history["totals"][history["years"].index(2020)], self.invoice.sum)
        self.assertEqual(history["total"], sum(row.sum for row in unit.items.all()))
        self.assertContains(page, reverse("main:unit_details", args=[unit.county_unit.slug, unit.slug, 2019]))
        self.assertContains(page, "Ostatnia aktualizacja:")
        expanded = self.client.get(url, {"all": "1"}).context["history"]
        self.assertGreater(len(expanded["rows"]), len(history["rows"]))
        self.assertEqual(history["totals"], expanded["totals"])

    def test_unit_history_media_and_empty_data(self):
        unit = self.item.unit
        url = reverse("main:mediaInfoModal", args=[unit.pk])
        response = self.client.get(url)
        self.assertContains(response, "m³")
        self.assertContains(response, "kWh")
        self.assertNotContains(response, "Razem brutto")
        unit.items.all().delete()
        self.assertContains(self.client.get(url), "Brak danych o zużyciu mediów")
        page = self.client.get(reverse("main:unitDetailsInfo", args=[unit.slug]))
        self.assertContains(page, "Brak wydatków dla tego obiektu")

    def test_statistics_graph_download(self):
        self.client.force_login(self.admin)
        year = self.invoice.date_of_payment.year
        code = self.item.paragraph.paragraph
        page = self.client.get(reverse("main:statisticYear", args=[year]))
        url = reverse("main:createGraph", args=[year, code])
        self.assertContains(page, f'href="{url}" download')
        report = page.context["report"]
        index = report["paragraphs"].index(self.item.paragraph)
        expected = report["totals"][index]
        count = sum(row["amounts"][index] is not None for row in report["rows"])
        response = self.client.get(url)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertIn(f'attachment; filename="WIiR-KO_wydatki_{code}_{year}.png"', response["Content-Disposition"])
        with Image.open(BytesIO(b"".join(response.streaming_content))) as chart:
            self.assertEqual(chart.width, 1920)
            self.assertIn(code, chart.info["Title"])
            self.assertIn(f"{expected:,.2f}".replace(",", " ").replace(".", ","), chart.info["Description"])
            self.assertIn(f"Jednostki z pozycjami: {count}.", chart.info["Description"])
            chart.verify()
        self.assertEqual(self.client.get(reverse("main:createGraph", args=[year, "unknown"])).status_code, 404)

    def test_graph_empty_and_corrected_values(self):
        self.client.force_login(self.admin)
        code = self.item.paragraph.paragraph
        url = reverse("main:createGraph", args=[2011, code])
        for amount, expected in [(None, "0,00 zł. Jednostki z pozycjami: 0."),
                                 (0, "0,00 zł. Jednostki z pozycjami: 1."),
                                 (-1, "-1,00 zł. Jednostki z pozycjami: 1.")]:
            if amount is not None:
                Invoice.objects.filter(pk=self.invoice.pk).update(date_of_payment="2011-01-03")
                InvoiceItems.objects.filter(pk=self.item.pk).update(sum=amount)
            response = self.client.get(url)
            with Image.open(BytesIO(b"".join(response.streaming_content))) as chart:
                self.assertIn(expected, chart.info["Description"])
                chart.verify()

    def test_invoice_screen_permissions_and_navigation(self):
        reader = User.objects.create_user("invoice_reader")
        reader.user_permissions.add(Permission.objects.get(codename="view_invoice"))
        self.client.force_login(reader)
        doc_url = reverse("invoices:editInvoice", args=[self.invoice.slug])
        items_url = reverse("invoices:addItems", args=[self.invoice.slug])
        page = self.client.get(doc_url)
        self.assertContains(page, items_url)
        self.assertNotContains(page, "?edit=1")
        self.assertEqual(self.client.get(doc_url, {"edit": 1}).status_code, 403)
        lines = self.client.get(items_url)
        self.assertContains(lines, "Podział na rozdziały")
        self.assertContains(lines, "kWh")
        self.assertContains(lines, "m³")
        self.assertNotContains(lines, "Dodaj pozycję")
        self.assertNotContains(lines, "item_fields.js")
        self.assertEqual(self.client.post(items_url, {}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(doc_url, {"edit": 1}), 'name="date_of_payment"')
        self.assertContains(self.client.get(items_url), reverse("invoices:handleRequest", args=[self.invoice.slug]))

    def test_invoice_edit_period_error_and_save(self):
        self.client.force_login(self.admin)
        item = self.item
        url = reverse("invoices:editItems", args=[self.invoice.slug, item.pk])
        fields = {"unit": item.unit_id, "paragraph": item.paragraph_id,
                  "contract_types": item.contract_types_id, "sum": "123.45",
                  "period_from": "2026-03-04", "period_to": "2026-03-01", "information": "Odczyt testowy"}
        response = self.client.post(url, fields)
        self.assertContains(response, "Koniec okresu nie może poprzedzać jego początku.")
        self.assertContains(response, "Odczyt testowy")
        self.assertNotContains(response, "Zapisano zmiany pozycji.")
        self.assertNotEqual(InvoiceItems.objects.get(pk=item.pk).information, "Odczyt testowy")
        fields["period_to"] = "2026-03-31"
        saved = self.client.post(url, fields, follow=True)
        self.assertContains(saved, "Zapisano zmiany pozycji.")
        self.assertContains(saved, "Odczyt testowy")
        self.invoice.refresh_from_db()
        self.assertEqual(self.invoice.sum, sum(row.sum for row in self.invoice.items.all()))

    def test_item_history_excludes_edited_period(self):
        self.client.force_login(self.admin)
        item = self.item
        url = reverse("invoices:handleRequest", args=[self.invoice.slug])
        params = {"unit_id": item.unit_id, "contractTypes_id": item.contract_types_id,
                  "paragraph_id": item.paragraph_id, "exclude": item.pk}
        result = self.client.get(url, params).json()
        self.assertTrue(result["period_to"])
        self.assertLess(result["period_to"], item.period_from.isoformat())

    def test_users_register_permissions_and_filters(self):
        url = reverse("main:usersSite")
        self.assertEqual(self.client.get(url).status_code, 302)
        reader = User.objects.create_user("users_reader")
        self.client.force_login(reader)
        self.assertEqual(self.client.get(url).status_code, 403)

        User.objects.create_user("users_inactive", first_name="Maria", email="maria@example.com", is_active=False)
        self.client.force_login(self.admin)
        response = self.client.get(url, {"q": "maria@example.com", "status": "inactive", "role": "user"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual([account.username for account in response.context["users"]], ["users_inactive"])
        self.assertContains(response, reverse("admin:auth_user_change", args=[User.objects.get(username="users_inactive").pk]))
        self.assertEqual(self.client.get(url, {"q": "missing-account"}).context["users"].paginator.count, 0)

    def test_users_register_pagination_keeps_filters(self):
        User.objects.bulk_create([User(username=f"register_{index:02d}") for index in range(21)])
        self.client.force_login(self.admin)
        response = self.client.get(reverse("main:usersSite"), {"q": "register_", "page": "2"})
        self.assertEqual(response.context["users"].number, 2)
        self.assertEqual(response.context["users"].paginator.count, 21)
        self.assertEqual(len(response.context["users"]), 1)
        self.assertIn("q=register_", response.context["filter_query"])

    def test_unit_editor_with_change_permission_only(self):
        unit = self.item.unit
        editor = User.objects.create_user("unit_editor")
        editor.user_permissions.add(Permission.objects.get(content_type__app_label="units", codename="change_unit"))
        self.client.force_login(editor)
        url = reverse("units:editUnit", args=[unit.slug])
        page = self.client.get(url)
        self.assertContains(page, "Edycja obiektu")
        self.assertContains(page, "Ostatnia aktualizacja")
        self.assertContains(page, 'name="status"')
        self.assertEqual(self.client.get(reverse("units:newUnit")).status_code, 403)

        response = self.client.post(url, {
            "county_unit": unit.county_unit_id, "county_swop": unit.county_swop_id,
            "type": unit.type_id, "address": "UL. PRZYKŁADOWA 15", "zip_code": unit.zip_code,
            "city": "pOZNAŃ", "object_name": unit.object_name or "",
            "manager": "TESTOWY ADMINISTRATOR", "status": "on",
            "information": unit.information or "",
        })
        self.assertEqual(response.status_code, 302)
        unit.refresh_from_db()
        self.assertEqual(unit.address, "ul. Przykładowa 15")
        self.assertEqual(unit.city, "Poznań")
        self.assertEqual(unit.manager, "Testowy administrator")

    def test_new_unit_normalizes_address_city_object_name_and_manager(self):
        source = self.item.unit
        editor = User.objects.create_user("unit_creator")
        editor.user_permissions.add(Permission.objects.get(content_type__app_label="units", codename="add_unit"))
        self.client.force_login(editor)

        response = self.client.post(reverse("units:newUnit"), {
            "county_unit": source.county_unit_id,
            "county_swop": source.county_swop_id,
            "type": source.type_id,
            "address": "OS. PRZYJAŹNI 2",
            "zip_code": source.zip_code,
            "city": "gNIEZNO",
            "object_name": "  BUDYNEK   ADMINISTRACYJNY ",
            "manager": "TESTOWY ADMINISTRATOR",
            "status": "on",
        })

        self.assertEqual(response.status_code, 302)
        unit = Unit.objects.get(address="os. Przyjaźni 2")
        self.assertEqual(unit.city, "Gniezno")
        self.assertEqual(unit.object_name, "Budynek administracyjny")
        self.assertEqual(unit.manager, "Testowy administrator")
        self.assertEqual(unit.author, editor)

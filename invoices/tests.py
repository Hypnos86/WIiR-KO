from datetime import date
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from invoices.models import DocumentTypes, Invoice


class InvoiceReceiptDateTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_superuser(
            username="invoice_date_admin", password="test-password"
        )
        cls.document_type = DocumentTypes.objects.create(type="Faktura")

    def setUp(self):
        self.client.force_login(self.user)

    @patch("invoices.views.timezone.localdate", return_value=date(2026, 12, 29))
    def test_new_invoice_prefills_receipt_date_with_today(self, _localdate):
        response = self.client.get(reverse("invoices:newInvoice"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form"].initial["date_receipt"], date(2026, 12, 29))
        self.assertIn('value="2026-12-29"', str(response.context["form"]["date_receipt"]))

    @patch("invoices.views.timezone.localdate", return_value=date(2026, 12, 29))
    def test_edit_invoice_keeps_saved_receipt_date(self, _localdate):
        invoice = Invoice.objects.create(
            date_receipt=date(2026, 12, 1),
            date=date(2026, 11, 30),
            date_of_payment=date(2027, 1, 15),
            no_invoice="TEST/2026/1",
            doc_types=self.document_type,
            author=self.user,
        )

        response = self.client.get(reverse("invoices:editInvoice", args=[invoice.slug]) + "?edit=1")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form"]["date_receipt"].value(), date(2026, 12, 1))

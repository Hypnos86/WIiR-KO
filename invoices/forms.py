from django.forms import ModelForm, Textarea, DateInput
from invoices.models import Invoice, InvoiceItems


class InvoiceForm(ModelForm):
    class Meta:
        model = Invoice
        fields = (
            'date_receipt', 'date', 'no_invoice', 'doc_types', 'date_of_payment', 'information',
            'creation_date', 'change_date', 'author')
        labels = {'date_receipt': 'Data wpływu', 'date': 'Data wystawienia', 'no_invoice': 'Numer dokumentu',
                  'doc_types': 'Rodzaj dokumentu', 'sum': 'Kwota faktury', 'date_of_payment': 'Termin płatności',
                  'information': 'Informacje', 'creation_date': 'Data utworzenia', 'change_date': 'Data zmian',
                  'author': 'Autor'}
        exclude = ['creation_date', 'change_date', 'author']
        widgets = {'information': Textarea(attrs={'rows': 3}),
                   'date': DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}),
                   'date_receipt': DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}),
                   'date_of_payment': DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'})
                   }


class InvoiceItemsForm(ModelForm):
    class Meta:
        model = InvoiceItems
        fields = (
            'invoice_id', 'contract_types', 'period_from', 'period_to', 'measurementSystemNumber', 'counterReading',
            'consumption', 'unit', 'section', 'group', 'paragraph', 'sum', 'information')
        labels = {'invoice_id': 'Faktura', 'period_from': 'Okres od', 'period_to': 'Okres do',
                  'contract_types': 'Rodzaj umowy', 'measurementSystemNumber': 'Numer licznika',
                  'counterReading': 'Stan licznika', 'consumption': 'Zużycie', 'unit': 'Jednostka',
                  'section': 'Rozdział', 'group': 'Grupa', 'paragraph': 'Paragraf', 'sum': 'Kwota brutto (zł)',
                  'information': 'Uwagi'}
        exclude = ['creation_date', 'invoice_id', 'section', 'group']
        widgets = {'period_from': DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}),
                   'period_to': DateInput(format='%Y-%m-%d', attrs={'type': 'date', 'class': 'form-control'}),
                   'information': Textarea(attrs={'rows': 2})
                   }

    def clean(self):
        data = super().clean()
        start, end = data.get("period_from"), data.get("period_to")
        if start and end and end < start:
            self.add_error("period_to", "Koniec okresu nie może poprzedzać jego początku.")
        return data

import re

from django.forms import ModelForm, Textarea, widgets
from units.models import Unit


def normalize_unit_text(value):
    text = " ".join(value.split()).lower()
    return text[:1].upper() + text[1:]


def normalize_unit_address(value):
    text = " ".join(value.split())
    prefix = re.match(r"^(ul|os)\s*\.\s*(.*)$", text, flags=re.IGNORECASE)
    if prefix:
        address = normalize_unit_text(prefix.group(2))
        return f"{prefix.group(1).lower()}. {address}".rstrip()
    return normalize_unit_text(text)


class UnitForm(ModelForm):
    def clean_address(self):
        return normalize_unit_address(self.cleaned_data["address"])

    def clean_city(self):
        return normalize_unit_text(self.cleaned_data["city"])

    def clean_manager(self):
        return normalize_unit_text(self.cleaned_data["manager"])

    def clean_object_name(self):
        name = self.cleaned_data["object_name"]
        return normalize_unit_text(name) if name else name

    class Meta:
        model = Unit
        fields = ('county_unit', 'county_swop', 'type', 'address', 'zip_code', 'city', 'object_name', 'unit_full_name',
                  'manager', 'status', 'slug', 'information', 'change', 'author')
        exclude = ['unit_full_name', 'slug', 'change', 'author']
        labels = {'county_unit': 'Karta',
                  'county_swop': 'SWOP',
                  'type': 'Rodzaj jednostki',
                  'address': 'Adres',
                  'zip_code': 'Kod pocztowy',
                  'city': 'Miasto',
                  'object_name': 'Nazwa obiektu',
                  'manager': 'Administrator obiektu',
                  'status': 'Status jednostki',
                  'information': 'Informacje',
                  'change': 'Zmiany',
                  'author': 'Autor'
                  }
        widgets = {'information': Textarea(attrs={'rows': 3}),
                   'zip_code': widgets.TextInput(attrs={'pattern': '^[0-9]{2}-[0-9]{3}$', 'placeholder': '00-000'}),
                   }

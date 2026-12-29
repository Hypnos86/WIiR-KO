from django import template
from django.utils.html import format_html

register = template.Library()


@register.filter
def bootstrap(field):
    widget = field.field.widget
    css = "form-select" if getattr(widget, "input_type", None) == "select" else "form-control"
    if field.errors:
        css += " is-invalid"
    return format_html(
        '<div class="form-group">{}{}{}</div>',
        field.label_tag(attrs={"class": "form-label"}),
        field.as_widget(attrs={"class": css}),
        field.errors,
    )

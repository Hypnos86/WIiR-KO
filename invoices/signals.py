from django.utils.text import slugify
from django.db.models.signals import pre_save, post_save, post_delete
from django.dispatch import receiver
from invoices.models import Invoice, InvoiceItems, Paragraph, Group
from django.db.models import Sum
from django.utils import timezone


@receiver(pre_save, sender=Invoice)
def create_slug_invoice(sender, instance, **kwargs):
    if not instance.slug:
        instance.slug = slugify(f'{instance.no_invoice}-{instance.id}')


@receiver(post_save, sender=Invoice)
def update_slug_invoice(sender, instance, **kwargs):
    if instance.slug != slugify(f'{instance.no_invoice}-{instance.id}'):
        instance.slug = slugify(f'{instance.no_invoice}-{instance.id}')
        instance.save()


@receiver(pre_save, sender=Paragraph)
def createSlugParagraph(sender, instance, **kwargs):
    if not instance.slug:
        instance.slug = slugify(instance.paragraph, )


@receiver(post_save, sender=InvoiceItems)
@receiver(post_delete, sender=InvoiceItems)
def update_invoice_total(sender, instance, using, **kwargs):
    invoice_pk = instance.invoice_id_id
    items = sender.objects.using(using).filter(invoice_id=invoice_pk)
    total = items.aggregate(total=Sum("sum", default=0))["total"]
    Invoice.objects.using(using).filter(pk=invoice_pk).update(sum=total, change_date=timezone.now())


@receiver(pre_save, sender=InvoiceItems)
def assign_accounting_fields(sender, instance, **kwargs):
    if not instance.group_id:
        instance.group = Group.objects.get(group="6")
    instance.section = instance.unit.county_swop.section.first()

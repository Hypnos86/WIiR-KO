import datetime
import logging
from django.core.paginator import Paginator
from django.db.models import Case, When, Value, IntegerField, Q
from django.db.models.functions import Substr, Cast
from django.shortcuts import render
from django.views import View
from cpvdict.models import Genre, OrderLimit, Typecpv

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

class GenreMainView( View):
    template = "cpvdict/site_genre.html"
    method = "GenreMainView"

    def get(self, request):
        try:
            limits = OrderLimit.objects.order_by("-id").first()
            year = CurrentDate().current_year()
            genres = (Genre.objects.annotate(prefix_order=Case(
                    When(name_id__startswith="D", then=Value(1)),
                    When(name_id__startswith="U", then=Value(2)),
                    default=Value(99),
                    output_field=IntegerField(),),
                number_part=Cast(Substr("name_id", 3), IntegerField()),).order_by(
                    "prefix_order", "number_part"
                ).prefetch_related("cpv"))

            context = {'year': year, 'genres':genres, "limits":limits, "site_genre":True}
            return render(request, self.template, context)
        except Exception as e:
            return handle_exception(request, e,self.method)


class CpvDictionaryView(View):
    def get(self, request):
        query = request.GET.get("q", "").strip()
        codes = Typecpv.objects.order_by("no_cpv", "pk")
        if query:
            codes = codes.filter(Q(no_cpv__startswith=query) | Q(name__icontains=query))
        page = Paginator(codes, 50).get_page(request.GET.get("page"))
        return render(request, "cpvdict/dictionary.html", {
            "cpvs": page, "q": query,
            "total": Typecpv.objects.count() if query else page.paginator.count,
        })

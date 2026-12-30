from django.test import TestCase
from django.urls import reverse

from cpvdict.models import Genre, Typecpv


class GenrePageTests(TestCase):
    def setUp(self):
        self.url = reverse("main:genreMain")

    def test_empty_classification_uses_report_layout(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Brak pozycji klasyfikacji")
        self.assertContains(response, 'class="report-panel genre-panel"')
        self.assertNotContains(response, "<table")

    def test_cpv_description_stays_available_below_code(self):
        genre = Genre.objects.create(name_id="D-1", name="Materiały biurowe")
        cpv = Typecpv.objects.create(no_cpv="30192000-1", name="Artykuły biurowe")
        genre.cpv.add(cpv)

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Materiały biurowe")
        self.assertContains(response, 'class="tag-cpv" tabindex="0" data-toggle="info"')
        self.assertContains(response, 'data-bs-placement="bottom"')
        self.assertContains(response, 'title="Artykuły biurowe"')


class DictionaryTests(TestCase):
    def setUp(self):
        self.url = reverse("cpvdict:cpvDictionary")

    def check_layout(self, response, tables):
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertEqual(html.count("<table"), tables)
        self.assertEqual(html.count("</table>"), tables)
        self.assertEqual(html.count("<footer"), 1)
        self.assertLess(html.rfind("</table>"), html.index("</main>"))
        self.assertLess(html.index("</main>"), html.index("<footer"))

    def test_empty_dictionary(self):
        for query in ("", "45"):
            page = self.client.get(self.url, {"q": query})
            self.check_layout(page, 0)
            self.assertContains(page, "Słownik CPV jest pusty")

    def test_no_match(self):
        Typecpv.objects.create(no_cpv="45000000-7", name="Roboty budowlane")
        page = self.client.get(self.url, {"q": "  energia  "})
        self.check_layout(page, 0)
        self.assertContains(page, "Nie znaleziono kodów CPV")
        self.assertContains(page, 'value="energia"')
        self.assertContains(page, "Pokaż wszystkie kody")

    def test_results_and_pagination(self):
        Typecpv.objects.bulk_create([
            Typecpv(no_cpv=f"45{i:06d}", name=f"Test {i}") for i in range(51)
        ])
        for query in ("", "45", "test"):
            first = self.client.get(self.url, {"q": query})
            self.check_layout(first, 1)
            self.assertContains(first, 'class="cpv-45"', count=50)
            self.assertContains(first, "page=2")
            second = self.client.get(self.url, {"q": query, "page": 2})
            self.check_layout(second, 1)
            self.assertContains(second, "<td>51</td>")
            self.assertContains(second, "Test 50")

"""Eksport porównania wydatków SWOP w formacie PNG."""
from io import BytesIO
from textwrap import wrap
from threading import Lock

from django.utils.timezone import localdate

# Matplotlib współdzieli m.in. pamięć podręczną czcionek między żądaniami.
_render_lock = Lock()


def pln(value):
    return f"{value:,.2f}".replace(",", " ").replace(".", ",") + " zł"


def paragraph_chart(paragraph, year, report):
    from matplotlib.figure import Figure
    from matplotlib.patches import Rectangle

    # Wykres dotyczy jednego paragrafu. Zachowujemy faktyczne zera po korektach.
    rows = [(row["name"], row["amounts"][0]) for row in report["rows"]
            if row["amounts"][0] is not None]
    rows.sort(key=lambda row: -row[1])
    title = wrap(paragraph.name, width=47)
    navy, blue, muted = "#08335c", "#205f9b", "#486681"
    width = 12
    banner = 1.25 + .35 * (len(title) - 1)
    start = banner + 1.45
    step = min(.66, max(.37, 4.2 / max(1, len(rows))))
    height = start + max(2.4, len(rows) * step) + .8
    figure = Figure(figsize=(width, height), dpi=160, facecolor="white")

    # Wymiary w calach od lewego górnego rogu, niezależne od liczby jednostek.
    def box(x, y, w, h, color):
        figure.add_artist(Rectangle((x / width, 1 - (y + h) / height), w / width, h / height,
                                    transform=figure.transFigure, color=color, linewidth=0))

    def label(x, y, text, size=11, color=navy, bold=False, right=False):
        figure.text(x / width, 1 - y / height, text, va="center", ha="right" if right else "left",
                    fontsize=size, color=color, weight="bold" if bold else "normal",
                    family="DejaVu Sans", parse_math=False)

    box(0, 0, width, banner, navy)
    label(.42, .32, f"WIiR-KO     /     WYDATKI JEDNOSTEK     /     § {paragraph.paragraph}",
          10, "#bad9f7", True)
    for index, line in enumerate(title):
        label(.4, .81 + index * .35, line, 19, "white", True)
    label(11.57, .33, "ROK PŁATNOŚCI", 9, "#bad9f7", True, True)
    label(11.57, .82, str(year), 24, "white", True, True)

    box(0, banner, width, .96, "#edf4fb")
    label(.42, banner + .27, "RAZEM BRUTTO", 9, muted, True)
    label(.4, banner + .64, pln(report["total"]), 18, navy, True)
    label(11.57, banner + .27, "JEDNOSTKI Z POZYCJAMI", 9, muted, True, True)
    label(11.57, banner + .64, f"{len(rows)} z {len(report['rows'])}", 16, navy, True, True)

    if rows:
        label(.42, start - .21, "JEDNOSTKA SWOP", 9, muted, True)
        label(11.57, start - .21, "KWOTA BRUTTO", 9, muted, True, True)
        values = [float(value) for _, value in rows]
        low, high = min(0, min(values)), max(0, max(values))
        left, span = 2.42, 6.62
        scale = span / (high - low or 1)
        origin = left - low * scale
        for index, (name, amount) in enumerate(rows):
            y = start + (index + .5) * step
            if index % 2:
                box(.25, y - step / 2, 11.5, step, "#f7f9fc")
            color = "#aa423b" if amount < 0 else blue
            label(.42, y, name, 10.5)
            box(left, y - step * .22, span, step * .44, "#e6eef6")
            length = float(amount) * scale
            if length:
                box(min(origin, origin + length), y - step * .22, abs(length), step * .44, color)
            label(11.57, y, pln(amount), 10.5, color if amount < 0 else navy, True, True)
        if low < 0:
            box(origin - .006, start, .012, len(rows) * step, muted)
    else:
        label(.42, start + .9, "Brak pozycji dla tego paragrafu w wybranym roku.", 14, muted)

    box(.4, height - .64, 11.2, .012, "#d5e0ec")
    label(.42, height - .33, "Wydział Inwestycji i Remontów KWP w Poznaniu   ·   według terminów płatności", 9, muted)
    label(11.57, height - .33, f"Wygenerowano {localdate():%d.%m.%Y}", 9, muted, right=True)
    output = BytesIO()
    with _render_lock:
        figure.savefig(output, format="png", metadata={
            "Title": f"§ {paragraph.paragraph} · {paragraph.name} · {year}",
            "Description": f"Razem brutto: {pln(report['total'])}. Jednostki z pozycjami: {len(rows)}.",
        })
    output.seek(0)
    return output

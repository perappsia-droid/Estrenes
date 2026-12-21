import json
from pathlib import Path

data = json.loads(Path("data/estrenos.json").read_text(encoding="utf-8"))

def fmt_item(item):
    media = f" — **{item['media']:.1f}**" if item.get("media") is not None else " — `s/d`"
    return f"{item['titulo']} ({item['plataforma']}){media}"

series_html = "<br>".join(fmt_item(x) for x in data["series"]) or "—"
cine_html = "<br>".join(fmt_item(x) for x in data["cine"]) or "—"

ranked = sorted(
    [x for x in (data["series"] + data["cine"]) if x.get("media") is not None],
    key=lambda x: x["media"],
    reverse=True,
)
top_html = " · ".join(f"{i+1}. {x['titulo']} **{x['media']:.1f}**" for i, x in enumerate(ranked)) or "Sin notas verificadas"

bloque = f"""<!-- AUTO:START -->
<h3>Estrenos ({data['semana']})</h3>
<table>
  <thead><tr><th>Series</th><th>Cine</th></tr></thead>
  <tbody><tr><td>{series_html}</td><td>{cine_html}</td></tr></tbody>
</table>
<p><strong>Top:</strong> {top_html}</p>
<!-- AUTO:END -->"""

index_path = Path("index.html")
html = index_path.read_text(encoding="utf-8")
start, end = html.index("<!-- AUTO:START -->"), html.index("<!-- AUTO:END -->") + len("<!-- AUTO:END -->")
index_path.write_text(html[:start] + bloque + html[end:], encoding="utf-8")

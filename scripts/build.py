"""Validate the weekly catalogue and retain earlier weekly snapshots."""
import datetime
import json
import subprocess
from pathlib import Path

path = Path("data/estrenos.json")
platforms = {"Netflix", "Movistar Plus+", "Disney+", "Prime Video"}

def validate(catalogue):
    start, end = catalogue["semana"].split(" a ")
    start = datetime.date.fromisoformat(start)
    end = datetime.date.fromisoformat(end)
    if start.weekday() != 0 or end - start != datetime.timedelta(days=6):
        raise ValueError("Invalid week")
    for key in ("series", "cine"):
        if not isinstance(catalogue[key], list):
            raise ValueError("Invalid catalogue")
        for item in catalogue[key]:
            if not isinstance(item["titulo"], str) or not item["titulo"].strip() or item["plataforma"] not in platforms:
                raise ValueError("Invalid title or platform")
    return {key: catalogue[key] for key in ("semana", "series", "cine")}

current = validate(json.loads(path.read_text(encoding="utf-8")))
previous = subprocess.run(["git", "show", "HEAD:data/estrenos.json"], capture_output=True, text=True, encoding="utf-8")
history = {}
if previous.returncode == 0:
    old = json.loads(previous.stdout)
    for snapshot in [*old.get("historico", []), old]:
        snapshot = validate(snapshot)
        if snapshot["semana"] < current["semana"]:
            history[snapshot["semana"]] = snapshot
current["historico"] = [history[week] for week in sorted(history)]
path.write_text(json.dumps(current, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print("Catalogue validated:", current["semana"], len(current["series"]), "series,", len(current["cine"]), "movies")

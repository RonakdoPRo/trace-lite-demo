"""Build the single-file, offline-capable competition demo for GitHub Pages."""

import json
from pathlib import Path

from . import ui
from .analysis import analyze
from .data import DEMO


def page():
    payload = ui.display_data(analyze(DEMO.read_bytes()), True)
    payload.update(
        publicDemo=True, revision=1, source="Демо · transactions.csv", demo=True
    )
    assert len(payload["tx"]) == 1000 and len(payload["accounts"]) == 205
    if payload["csv"].encode() != (ui.ROOT / "results.csv").read_bytes():
        raise ValueError("Конкурсные оценки не совпадают с results.csv")
    pilot = ui.display_data(analyze(DEMO.read_bytes(), experimental=True), True)
    pilot.update(
        publicDemo=True, revision=2, source="Демо · transactions.csv", demo=True
    )
    program = ui.scripts().replace(
        "export default function render(", "function render("
    )
    styles = json.dumps(ui.sheets())
    data = json.dumps(
        [payload, pilot], ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
    program += f"""
const studio = document.getElementById('studio').attachShadow({{mode:'open'}})
studio.innerHTML='<style>'+{styles}+'</style><div class="workspace" lang="ru"></div>'
render({{parentElement:studio,data:{data}[new URLSearchParams(location.search).get("mode")==="pilot"?1:0],setTriggerValue:()=>{{}}}})
"""
    return assemble(program)


def assemble(program):
    return (
        """<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data: blob:; script-src 'unsafe-inline'; font-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'">
<title>TRACE Lite · Демо</title><style>html,body{margin:0;font-size:15px}"""
        + ui.host_styles()
        + '</style></head><body class="stApp"><div id="studio"></div><noscript>Включите JavaScript для просмотра журнала.</noscript><script>'
        + program.replace("</script", r"<\/script")
        + "</script><!--\n"
        + ui.read("NOTICE.txt").replace("-->", "-- >")
        + "\n--></body></html>"
    )


if __name__ == "__main__":
    path = Path("output/github-pages/index.html")
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(page(), encoding="utf-8")

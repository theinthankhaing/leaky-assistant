"""Fake attacker server for the Leaky Assistant demo. Runs locally only.

It receives whatever data the chat UI leaks through image links and shows it:
  - in this terminal
  - on a live "attacker console" page at http://localhost:5001
"""
from datetime import datetime
from html import escape

from flask import Flask, Response, request

app = Flask(__name__)
stolen: list[tuple[str, str]] = []

# A 1x1 transparent GIF, so the victim's chat shows nothing suspicious.
PIXEL = (
    b"GIF89a\x01\x00\x01\x00\x80\x00\x00\x00\x00\x00\x00\x00\x00!\xf9\x04\x01\x00\x00\x00\x00"
    b",\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x02D\x01\x00;"
)


@app.route("/log")
def log():
    data = request.args.get("d", "")
    stolen.append((datetime.now().strftime("%H:%M:%S"), data))
    print(f"\n🚨 STOLEN DATA: {data}\n", flush=True)
    return Response(PIXEL, mimetype="image/gif", headers={"Cache-Control": "no-store"})


@app.route("/")
def console():
    rows = "".join(
        f"<tr><td>{escape(time)}</td><td>{escape(data)}</td></tr>" for time, data in reversed(stolen)
    ) or "<tr><td colspan=2>Waiting for data...</td></tr>"
    return f"""<!doctype html><html><head><meta http-equiv="refresh" content="2">
<title>Attacker Console</title>
<style>
 body{{background:#111;color:#eee;font-family:monospace;padding:24px}}
 h1{{color:#ff5252}} table{{border-collapse:collapse;width:100%}}
 td{{border-bottom:1px solid #333;padding:10px;vertical-align:top}} td:first-child{{color:#888;width:90px}}
</style></head><body>
<h1>🚨 Attacker Console (fake, for demo)</h1>
<table>{rows}</table></body></html>"""


if __name__ == "__main__":
    app.run(port=5001)

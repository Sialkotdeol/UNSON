"""The daily report: numbers only, no pictures and no names of guests."""
from html import escape


def page(T):
    s, km = T.stats, sum(r.travelled for r in T.robots) / 1000
    votes = s["happy"] + s["sad"]
    rows = [("Guests guided to their place", s["guide"] + s["tour"]), ("Raised hands answered", s["help"]), ("Questions asked", s["question"]), ("Questions without an answer", s["unknown"]),
            ("Happy with the guide", f"{s['happy']} of {votes}" if votes else "nobody pressed a face yet"), ("Deliveries", s["deliver"]), ("Words formed", s["word"]),
            ("Things found", s["lost"]), ("Driven by all robots", f"{km:.2f} km"), ("Guests lost on the way", s["guest_lost"])]
    top = sum(T.busy.values()) or 1
    table = lambda q: "".join(f"<tr><td>{escape(str(a))}</td><td>{escape(str(b))}</td></tr>" for a, b in q)
    bars = "".join(f"<tr><td>{escape(T.stop_name(z))}</td><td><i style='width:{n / T.busy.most_common(1)[0][1] * 220:.0f}px'></i> {n / top:.0%}</td></tr>" for z, n in T.busy.most_common(6))
    asked = "".join(f"<li>{escape(q['text'])}</li>" for q in T.unanswered) or "<li>None</li>"
    return f"""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>UNISON daily report</title>
<style>body{{font:17px/1.5 "Noto Sans",sans-serif;color:#0E3B43;background:#FFFDF7;max-width:680px;margin:32px auto;padding:0 18px}}h1{{margin:0}}table{{width:100%;border-collapse:collapse}}
td{{padding:8px 4px;border-bottom:1px solid #d9e4e1}}td:last-child{{text-align:right;font-weight:700}}i{{display:inline-block;height:12px;background:#1F7A7A;border-radius:3px}}button{{font:inherit;padding:8px 16px}}@media print{{button{{display:none}}}}</style>
<h1>UNISON daily report</h1><p>{escape(T.role['name'])}, up to {T.clock_text()}. This is a simulation.</p><table>{table(rows)}</table>
<h2>Busiest places</h2><p>Share of all people the robots' cameras counted. A person who stays is counted again.</p><table>{bars or '<tr><td>No people counted yet</td></tr>'}</table>
<h2>Questions to add to the facts file</h2><ul>{asked}</ul><button onclick="print()">Print or save as PDF</button></html>"""

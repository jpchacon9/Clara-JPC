"""Render the one-page memo to print-ready HTML (then print to PDF with any browser).

    python3 tools/memo_html.py docs/memo.md > memo.html
    python3 tools/memo_html.py memo_es.md --lang es > memo_es.html

Markdown subset: the title (#), a meta line right below it ("**From:** a · **For:** b ·
**Date:** c"), the bottom-line paragraph after it (shown as a callout), numbered sections
(##), paragraphs, one level of bullets with sub-bullets, and pipe tables. The fonts are the
app's own vendored files, embedded so the HTML prints the same anywhere, offline.
"""
import base64
import html
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = os.path.join(ROOT, "billpay", "web", "static", "vendor", "fonts")
FOOTER = {
    "en": "BillPay Mexico · Product Lead case study · every figure is recomputed from the case packet by "
          "<code>python3 -m billpay analysis</code>",
    "es": "BillPay México · Caso Product Lead · cada cifra se recalcula del paquete del caso con "
          "<code>python3 -m billpay analysis</code>",
}


def inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    return t


def font(name):
    with open(os.path.join(FONTS, name), "rb") as f:
        return "data:font/woff2;base64," + base64.b64encode(f.read()).decode()


def render(lines):
    out, i, after_meta = [], 0, False
    while i < len(lines):
        l = lines[i]
        if l.startswith("# "):
            out.append("<header><div class='kicker'>Memo</div><h1>%s</h1>" % inline(l[2:]))
            i += 1
            continue
        m = re.match(r"^(\*\*[^*]+:\*\* .+?)$", l)
        if m and " · " in l and not after_meta:
            cells = []
            for part in l.split(" · "):
                k, v = re.match(r"\*\*(.+?):\*\*\s*(.*)", part).groups()
                cells.append("<div><span>%s</span>%s</div>" % (html.escape(k), inline(v)))
            out.append("<div class='meta'>%s</div></header>" % "".join(cells))
            after_meta = True
            i += 1
            continue
        if l.startswith("## "):
            num, _, text = l[3:].partition(". ")
            if text and num.isdigit():
                out.append("<h2><b>%s</b>%s</h2>" % (num, inline(text)))
            else:
                out.append("<h2>%s</h2>" % inline(l[3:]))
            i += 1
            continue
        if l.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-+:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            head = "".join("<th>%s</th>" % inline(c) for c in rows[0])
            body = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % inline(c) for c in r) for r in rows[1:])
            out.append("<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (head, body))
            continue
        if re.match(r"\s*- ", l):
            out.append("<ul>")
            while i < len(lines) and (re.match(r"\s*- ", lines[i]) or (lines[i].startswith("  ") and lines[i].strip())):
                s = lines[i]
                if re.match(r"\s{2,}- ", s):
                    out.append("<li class='sub'>%s</li>" % inline(s.strip()[2:]))
                elif re.match(r"- ", s):
                    out.append("<li>%s</li>" % inline(s[2:]))
                else:
                    out[-1] = out[-1][:-5] + " " + inline(s.strip()) + "</li>"
                i += 1
            out.append("</ul>")
            continue
        if l.strip():
            if after_meta and not any("class='lead'" in o for o in out):
                out.append("<p class='lead'>%s</p>" % inline(l))
            else:
                out.append("<p>%s</p>" % inline(l))
        i += 1
    return out


CSS = """
@font-face{font-family:Geist;src:url(%(geist)s) format('woff2');font-weight:100 900}
@font-face{font-family:'Source Serif 4';src:url(%(serif)s) format('woff2');font-weight:200 900}
@page{size:Letter;margin:9mm 13mm 11mm}
:root{--navy:#011131;--ink:#1b2330;--muted:#5d6878;--rule:#d9dee7;--tint:#f2f5fa;--green:#2e7d46}
*{box-sizing:border-box}
body{margin:0;font:7.9pt/1.3 Geist,-apple-system,Helvetica,Arial,sans-serif;color:var(--ink)}
header{border-top:3.5pt solid var(--navy);padding-top:5pt}
.kicker{font-size:6.6pt;letter-spacing:.16em;text-transform:uppercase;color:var(--green);font-weight:600}
h1{font:600 12.9pt/1.15 'Source Serif 4',Georgia,serif;color:var(--navy);margin:1.5pt 0 4.5pt;letter-spacing:-.005em}
.meta{display:flex;gap:16pt;padding:3.5pt 0 4.5pt;border-top:.6pt solid var(--rule);border-bottom:.6pt solid var(--rule)}
.meta div{font-size:7.8pt;color:var(--ink)}
.meta span{display:block;font-size:6pt;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin-bottom:.6pt}
.lead{margin:5.5pt 0 3pt;padding:5pt 7pt;background:var(--tint);border-left:2.4pt solid var(--navy);font-size:8.3pt;line-height:1.33}
h2{font:600 8.6pt/1.2 Geist,sans-serif;color:var(--navy);margin:6.5pt 0 2pt;padding-bottom:1.6pt;border-bottom:.6pt solid var(--rule);text-transform:uppercase;letter-spacing:.06em}
h2 b{display:inline-block;min-width:11pt;color:var(--green);font-weight:700}
p{margin:2pt 0}
ul{margin:1pt 0 2pt;padding-left:11pt}
li{margin:.7pt 0}
li.sub{margin-left:11pt;list-style:circle}
strong{color:var(--navy);font-weight:650}
table{border-collapse:collapse;margin:3pt 0 3pt;width:100%%;font-variant-numeric:tabular-nums}
th{background:var(--navy);color:#fff;font-weight:600;font-size:7.4pt;text-align:left;padding:2.4pt 5pt}
td{border-bottom:.6pt solid var(--rule);padding:2.2pt 5pt;font-size:7.8pt}
tbody tr:nth-child(odd) td{background:#f8f9fc}
th:not(:first-child),td:not(:first-child){text-align:right}
code{font-size:7pt}
footer{position:fixed;bottom:0;left:0;right:0;font-size:6.2pt;color:var(--muted);border-top:.6pt solid var(--rule);padding-top:2pt;display:flex;justify-content:space-between}
"""


def main(argv):
    lang = "es" if "--lang" in argv and argv[argv.index("--lang") + 1] == "es" else "en"
    src = open(argv[0], encoding="utf-8").read().splitlines()
    author = ""
    m = re.search(r"\*\*(?:From|De):\*\*\s*([^·]+)", "\n".join(src))
    if m:
        author = html.escape(m.group(1).strip())
    css = CSS % {"geist": font("geist.woff2"), "serif": font("source-serif-4.woff2")}
    body = "\n".join(render(src))
    foot = "<footer><span>%s</span><span>%s</span></footer>" % (FOOTER[lang], author)
    print("<!DOCTYPE html><html lang='%s'><head><meta charset='utf-8'><title>BillPay memo</title>"
          "<style>%s</style></head><body>%s%s</body></html>" % (lang, css, body, foot))


if __name__ == "__main__":
    main(sys.argv[1:])

"""Render docs/memo.md to HTML for printing: python3 tools/memo_html.py docs/memo.md > memo.html (then print to PDF)."""
import re, sys, html
src = open(sys.argv[1], encoding="utf-8").read().splitlines()
def inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"`(.+?)`", r"<code>\1</code>", t)
    return t
out, i = [], 0
while i < len(src):
    l = src[i]
    if l.startswith("# "): out.append("<h1>%s</h1>" % inline(l[2:])); i += 1; continue
    if l.startswith("## "): out.append("<h2>%s</h2>" % inline(l[3:])); i += 1; continue
    if l.startswith("|"):
        rows = []
        while i < len(src) and src[i].startswith("|"):
            cells = [c.strip() for c in src[i].strip().strip("|").split("|")]
            if not all(re.fullmatch(r":?-+:?", c) for c in cells): rows.append(cells)
            i += 1
        h = "".join("<th>%s</th>" % inline(c) for c in rows[0])
        b = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % inline(c) for c in r) for r in rows[1:])
        out.append("<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (h, b)); continue
    if re.match(r"\s*- ", l):
        out.append("<ul>")
        while i < len(src) and (re.match(r"\s*- ", src[i]) or (src[i].startswith("  ") and src[i].strip())):
            s = src[i]
            if re.match(r"\s{2,}- ", s): out.append("<li class='sub'>%s</li>" % inline(s.strip()[2:]))
            elif re.match(r"- ", s): out.append("<li>%s</li>" % inline(s[2:]))
            else: out[-1] = out[-1][:-5] + " " + inline(s.strip()) + "</li>"
            i += 1
        out.append("</ul>"); continue
    if l.strip(): out.append("<p>%s</p>" % inline(l))
    i += 1
css = """@page{size:Letter;margin:11mm 12mm}body{font:8.4pt/1.3 -apple-system,Helvetica,Arial,sans-serif;color:#111}
h1{font-size:12.5pt;margin:0 0 4pt}h2{font-size:9.6pt;margin:7pt 0 2pt;border-bottom:1px solid #ccc;padding-bottom:1pt}
p{margin:2pt 0}ul{margin:1pt 0 2pt;padding-left:13pt}li{margin:0.6pt 0}li.sub{margin-left:12pt;list-style:circle}
table{border-collapse:collapse;margin:3pt 0;width:100%}th,td{border:1px solid #ccc;padding:1.5pt 4pt;text-align:left;font-size:8pt}th{background:#f2f2f2}code{font-size:8pt}"""
print("<!DOCTYPE html><html><head><meta charset='utf-8'><style>%s</style></head><body>%s</body></html>" % (css, "\n".join(out)))

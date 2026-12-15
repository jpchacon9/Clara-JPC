"""Build the README's animated figures from the case data.

    python3 tools/readme_assets.py            # writes docs/readme/*.svg

Every number in the figures is computed here with the app's own code (analysis metrics,
retention curves, the simulator), so the README cannot drift from the data. The SVGs carry
their own navy background (they read the same in GitHub's light and dark themes) and
animate with CSS keyframes only: no script, nothing external.
"""
import os
import sys
import unittest
from html import escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from billpay.analysis import _build, retention_curves  # noqa: E402
from billpay.io import load_folder  # noqa: E402
from billpay.simulator import simulate  # noqa: E402

OUT = os.path.join(ROOT, "docs", "readme")
SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
SERIF = "Georgia, 'Times New Roman', serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
NAVY, DEEP, GREEN, BLUE, CORAL, MUTED_BAR = "#011131", "#00081c", "#86ea63", "#6a8fe0", "#f28b82", "#3a5488"

BASE_CSS = """
  .t{font-family:%(sans)s;fill:#fff}
  .serif{font-family:%(serif)s}
  .mono{font-family:%(mono)s}
  .soft{fill:rgba(255,255,255,.72)} .mute{fill:rgba(255,255,255,.48)} .green{fill:%(green)s}
  .fade{opacity:0;animation:fade .8s cubic-bezier(.22,.75,.22,1) forwards}
  @keyframes fade{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
  .grow{transform-box:fill-box;transform-origin:left center;transform:scaleX(0);animation:growx 1.1s cubic-bezier(.22,.75,.22,1) forwards}
  @keyframes growx{to{transform:scaleX(1)}}
  .rise{transform-box:fill-box;transform-origin:center bottom;transform:scaleY(0);animation:growy 1s cubic-bezier(.22,.75,.22,1) forwards}
  @keyframes growy{to{transform:scaleY(1)}}
  .draw{stroke-dasharray:var(--len);stroke-dashoffset:var(--len);animation:draw 2.2s cubic-bezier(.4,0,.2,1) forwards}
  @keyframes draw{to{stroke-dashoffset:0}}
  .pulse{animation:pulse 2.4s ease-in-out infinite}
  @keyframes pulse{0%%,100%%{opacity:1}50%%{opacity:.35}}
  @media (prefers-reduced-motion:reduce){.fade,.grow,.rise,.draw,.pulse,.flow,.orb{animation:none!important;opacity:1!important;transform:none!important;stroke-dashoffset:0!important}}
""" % {"sans": SANS, "serif": SERIF, "mono": MONO, "green": GREEN}


def frame(w, h, body, extra_css="", title=""):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="%s">'
            '<title>%s</title><style>%s%s</style>'
            '<defs><linearGradient id="bg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="%s"/><stop offset="1" stop-color="%s"/></linearGradient>'
            '<radialGradient id="glow" cx=".82" cy=".1" r=".7"><stop offset="0" stop-color="#2a55a8" stop-opacity=".55"/><stop offset="1" stop-color="#2a55a8" stop-opacity="0"/></radialGradient>'
            '<radialGradient id="glow2" cx=".05" cy="1" r=".6"><stop offset="0" stop-color="%s" stop-opacity=".16"/><stop offset="1" stop-color="%s" stop-opacity="0"/></radialGradient>'
            '<pattern id="dots" width="22" height="22" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="#fff" fill-opacity=".07"/></pattern></defs>'
            '<rect width="%d" height="%d" rx="22" fill="url(#bg)"/><rect width="%d" height="%d" rx="22" fill="url(#glow)"/>'
            '<rect width="%d" height="%d" rx="22" fill="url(#glow2)"/><rect width="%d" height="%d" rx="22" fill="url(#dots)"/>%s</svg>\n') % (
        w, h, w, h, escape(title), escape(title), BASE_CSS, extra_css, NAVY, DEEP, GREEN, GREEN, w, h, w, h, w, h, w, h, body)


def text(x, y, s, size=14, cls="t", weight=400, anchor="start", delay=None, extra="", fill=None):
    rules = []
    if delay is not None:
        rules.append("animation-delay:%.2fs" % delay)
    if fill:
        rules.append("fill:%s" % fill)
    style = ' style="%s"' % ";".join(rules) if rules else ""
    c = cls + (" fade" if delay is not None else "")
    return '<text x="%s" y="%s" class="%s" font-size="%s" font-weight="%s" text-anchor="%s"%s%s>%s</text>' % (
        x, y, c, size, weight, anchor, style, extra, escape(str(s)))


def pct(v, d=0):
    return ("%." + str(d) + "f%%") % (v * 100)


def mxn(v):
    s = "−" if v < 0 else "+"
    return "%sMXN %.2fM" % (s, abs(v) / 1e6)


def kicker(x, y, s, delay=0.0):
    w = 14 + len(s) * 7.1
    return ('<g class="fade" style="animation-delay:%.2fs"><rect x="%s" y="%s" width="%.0f" height="24" rx="12" fill="%s" fill-opacity=".14"/>'
            '%s</g>') % (delay, x, y - 17, w, GREEN, text(x + w / 2, y, s, 12, "t green", 650, "middle"))


# ------------------------------------------------------------------ figures
def hero(V, n_tests):
    w, h = 1200, 400
    b = []
    b.append('<defs><radialGradient id="orbg"><stop offset="0" stop-color="#3b6fd0" stop-opacity=".55"/><stop offset="1" stop-color="#3b6fd0" stop-opacity="0"/></radialGradient></defs>'
             '<circle class="orb" cx="1020" cy="70" r="260" fill="url(#orbg)"/>')
    b.append(text(64, 78, "BILLPAY MEXICO · RETENTION RADAR · CASE STUDY FOR CLARA", 13, "t green", 650, delay=0.0, extra=' letter-spacing="2.2"'))
    b.append(text(64, 150, "BillPay is not losing customers to price.", 46, "t serif", 500, delay=0.15))
    b.append(text(64, 206, "It loses them at month-end close.", 46, "t serif green", 500, delay=0.35, extra=' font-style="italic"'))
    b.append(text(64, 252, "One offline command for the graded review · a decision app that explains every number.", 18, "t soft", 400, delay=0.55))
    pills = [("%s real loss, not 50%%" % pct(V("states.lapse_rate_matured"), 1)), "Python 3.9+ · stdlib only",
             "%d tests" % n_tests, "runs offline", "deterministic, no AI in the 5 columns"]
    x = 64
    for i, p in enumerate(pills):
        wid = 22 + len(p) * 7.6
        hi = i == 0
        b.append('<g class="fade" style="animation-delay:%.2fs"><rect x="%d" y="296" width="%.0f" height="34" rx="17" fill="%s" fill-opacity="%s" stroke="%s" stroke-opacity="%s"/>%s</g>' % (
            0.75 + i * 0.12, x, wid, GREEN if hi else "#fff", ".95" if hi else ".04", GREEN if hi else "#fff", "1" if hi else ".22",
            text(x + wid / 2, 318, p, 13.5, "t" if not hi else "t", 650 if hi else 500, "middle",
                 fill=(DEEP if hi else "#fff"))))
        x += wid + 10
    b.append('<circle class="pulse" cx="70" cy="366" r="4" fill="%s"/>' % GREEN)
    b.append(text(84, 371, "Dashboard said half the base was inactive. The rules say %d of %d matured companies left." % (
        V("dashboard.inactive_by_state.LAPSED"), V("dashboard.matured_companies")), 13, "t mute", 400, delay=1.4))
    css = ".orb{animation:orb 9s ease-in-out infinite alternate}@keyframes orb{to{transform:translate(-40px,30px)}}"
    return frame(w, h, "".join(b), css, "BillPay Mexico retention radar")


def funnel(V):
    w, h = 1200, 430
    total = V("dashboard.inactive_30d")
    parts = [("Still active (pay every other month)", V("dashboard.inactive_by_state.ACTIVE"), BLUE),
             ("Nothing due in the window", V("dashboard.inactive_by_state.NOT_DUE"), "#2aa8bd"),
             ("Clara can't see them (SAT link lost)", V("dashboard.inactive_by_state.INSUFFICIENT_DATA"), "#9878e0"),
             ("Real loss", V("dashboard.inactive_by_state.LAPSED"), GREEN)]
    b = [kicker(48, 58, "01 · THE ALARM"),
         text(48, 104, "%d companies look lost. Only %d are." % (total, parts[-1][1]), 32, "t serif", 500, delay=0.1),
         text(48, 136, "“No payment in 30 days” mixes four different situations. Only one of them is churn.", 15, "t soft", delay=0.2)]
    x0, y0, W, H = 48, 178, 1104, 54
    b.append(text(x0, y0 - 12, "%d of %d matured companies with no payment in the last 30 days (%s)" % (
        total, V("dashboard.matured_companies"), pct(V("dashboard.inactive_share"), 1)), 13, "t mute", delay=0.3))
    x = x0
    for i, (label, v, col) in enumerate(parts):
        wid = W * v / total
        b.append('<rect class="grow" style="animation-delay:%.2fs" x="%.1f" y="%d" width="%.1f" height="%d" rx="6" fill="%s"/>' % (
            0.45 + i * 0.25, x + 1, y0, max(wid - 2, 2), H, col))
        x += wid
    for i, (label, v, col) in enumerate(parts):
        yy = 278 + i * 34
        b.append('<g class="fade" style="animation-delay:%.2fs"><rect x="48" y="%d" width="12" height="12" rx="3" fill="%s"/>%s%s%s</g>' % (
            1.4 + i * 0.15, yy - 11, col, text(70, yy, label, 15, "t" if i == 3 else "t soft", 600 if i == 3 else 400),
            text(520, yy, str(v), 15, "t mono", 600, "end"), text(586, yy, pct(v / total, 1), 13, "t mute", 400, "end")))
    b.append('<g class="fade" style="animation-delay:2.1s"><rect x="660" y="258" width="492" height="128" rx="16" fill="#fff" fill-opacity=".05" stroke="#fff" stroke-opacity=".12"/>%s%s%s</g>' % (
        text(684, 300, pct(V("states.lapse_rate_matured"), 1), 44, "t green", 650),
        text(684, 330, "real loss of matured companies, by the case's 5 rules", 14, "t soft"),
        text(684, 360, "the dashboard reads %s" % pct(V("dashboard.inactive_share"), 1), 14, "t mute")))
    return frame(w, h, "".join(b), title="From 454 inactive to 240 lost")


def curves(rc, V):
    w, h = 1200, 490
    want = [("offer_60d", "FIN0_120 offer cohorts", GREEN, 3), ("no_offer_mid_60d", "No offer · finance team 3+", BLUE, 2),
            ("no_offer_small_60d", "No offer · team 1–2", "#2aa8bd", 2)]
    pooled = rc["pooled"]
    series = [(name, col, wdt, sorted((int(k), v) for k, v in pooled[key].items())) for key, name, col, wdt in want if key in pooled]
    x0, y0, W, H = 90, 130, 700, 260
    xmax = 12
    ymin, ymax = 40, 100
    X = lambda p: x0 + (p - 1) / (xmax - 1) * W
    Y = lambda v: y0 + (ymax - v) / (ymax - ymin) * H
    b = [kicker(48, 58, "02 · THE MONTH-5 DROP"),
         text(48, 100, "The month-5 drop lines up with the offer ending.", 30, "t serif", 500, delay=0.1)]
    for v in range(40, 101, 20):
        b.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#fff" stroke-opacity=".08"/>' % (x0, x0 + W, Y(v), Y(v)))
        b.append(text(x0 - 12, Y(v) + 4, "%d%%" % v, 12, "t mute", 400, "end"))
    for p in range(1, xmax + 1):
        b.append(text(X(p), y0 + H + 22, str(p), 12, "t mute", 400, "middle"))
    b.append(text(x0 + W / 2, y0 + H + 46, "Months since activation (period) · paid in the last 60 days", 12.5, "t mute", 400, "middle"))
    xm = X(5)
    b.append('<g class="fade" style="animation-delay:1.6s"><line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="%s" stroke-dasharray="4 4" stroke-opacity=".8"/>%s</g>' % (
        xm, xm, y0 - 6, y0 + H, CORAL, text(xm + 8, y0 + 8, "free financing ends · day %d" % V("offer.days_activation_to_offer_end"), 12.5, "t", 600, fill=CORAL)))
    for i, (name, col, wdt, pts) in enumerate(series):
        pts = [(p, v) for p, v in pts if p <= xmax]
        d = "M" + " L".join("%.1f %.1f" % (X(p), Y(v)) for p, v in pts)
        length = sum(((X(a[0]) - X(b_[0])) ** 2 + (Y(a[1]) - Y(b_[1])) ** 2) ** .5 for a, b_ in zip(pts, pts[1:])) + 10
        b.append('<path class="draw" style="--len:%.0f;animation-delay:%.2fs" d="%s" fill="none" stroke="%s" stroke-width="%d" stroke-linecap="round" stroke-linejoin="round"/>' % (
            length, 0.3 + i * 0.25, d, col, wdt))
        p, v = pts[-1]
        b.append('<g class="fade" style="animation-delay:%.2fs"><circle cx="%.1f" cy="%.1f" r="4.5" fill="%s"/>%s</g>' % (
            2.2 + i * 0.2, X(p), Y(v), col, text(X(p) + 10, Y(v) + 4, "%.0f%%" % v, 12.5, "t", 600)))
    lx = 900
    b.append(text(lx, 150, "Loss rate of matured companies", 13, "t mute", delay=0.4))
    for i, (lab, val, col) in enumerate([("With the offer", V("offer.lapse_rate"), GREEN),
                                         ("Accountant referrals, same months, no offer", V("offer.sep_dec_accountant.lapse_rate"), "#c3cfe3"),
                                         ("No offer", V("no_offer.lapse_rate"), BLUE)]):
        yy = 196 + i * 70
        b.append('<g class="fade" style="animation-delay:%.2fs">%s%s</g>' % (0.6 + i * 0.2, text(lx, yy, pct(val, 1), 34, "t", 650, fill=col), text(lx, yy + 22, lab, 12.5, "t soft")))
    for i, (name, col, wdt, _) in enumerate(series):
        b.append('<g class="fade" style="animation-delay:.5s"><rect x="%d" y="463" width="16" height="3" rx="1.5" fill="%s"/>%s</g>' % (90 + i * 250, col, text(112 + i * 250, 469, name, 12.5, "t soft")))
    return frame(w, h, "".join(b), title="Retention curves: offer vs no offer")


def friction(V):
    w, h = 1200, 420
    b = [kicker(48, 58, "03 · WHERE THE EXPENSIVE LOSS STARTS"),
         text(48, 100, "Unlinked payments come before the exit.", 30, "t serif", 500, delay=0.1)]
    # left: mid-size lapse by first-90-day unlinked share
    bars = [("< 10%", V("mid.first90.not_auto_lt10.lapse_rate"), V("mid.first90.not_auto_lt10.n")),
            ("10–20%", V("mid.first90.not_auto_10_20.lapse_rate"), V("mid.first90.not_auto_10_20.n")),
            ("> 20%", V("mid.first90.not_auto_gt20.lapse_rate"), V("mid.first90.not_auto_gt20.n"))]
    x0, base, H = 70, 350, 190
    b.append(text(48, 140, "Mid-size companies: loss rate by share of payments not linked on their own (first 90 days)", 13, "t mute", delay=0.2))
    for i, (lab, v, n) in enumerate(bars):
        x = x0 + i * 165
        hh = H * v / 0.8
        col = GREEN if i == 2 else MUTED_BAR
        b.append('<rect class="rise" style="animation-delay:%.2fs" x="%d" y="%.1f" width="90" height="%.1f" rx="8" fill="%s"/>' % (0.4 + i * 0.2, x, base - hh, hh, col))
        b.append(text(x + 45, base - hh - 12, pct(v), 20, "t", 650, "middle", delay=1.0 + i * 0.2))
        b.append(text(x + 45, base + 22, lab, 13, "t soft", 400, "middle"))
        b.append(text(x + 45, base + 40, "n = %d" % n, 11.5, "t mute", 400, "middle"))
    # right: channel not-auto share
    rows = [("Bulk file · Provider A", V("link.BULK_FILE.PROV_A.not_auto_share"), True),
            ("Bulk file · Provider B", V("link.BULK_FILE.PROV_B.not_auto_share"), False),
            ("Single payment · Provider A", V("link.SINGLE.PROV_A.not_auto_share"), False),
            ("Bulk template with UUID", V("link.bulk_file_v2.not_auto_share"), False),
            ("Invoice inbox / scheduled", V("link.INVOICES_MODULE.PROV_A.not_auto_share"), False)]
    rx, rw = 640, 300
    b.append(text(rx, 140, "Payments not linked on their own, by channel", 13, "t mute", delay=0.2))
    for i, (lab, v, hi) in enumerate(rows):
        yy = 170 + i * 40
        b.append(text(rx, yy + 15, lab, 13.5, "t" if hi else "t soft", 600 if hi else 400))
        b.append('<rect x="%d" y="%d" width="%d" height="16" rx="5" fill="#fff" fill-opacity=".07"/>' % (rx + 190, yy + 3, rw - 30))
        b.append('<rect class="grow" style="animation-delay:%.2fs" x="%d" y="%d" width="%.1f" height="16" rx="5" fill="%s"/>' % (
            0.5 + i * 0.15, rx + 190, yy + 3, max((rw - 30) * v / 0.3, 3), GREEN if hi else MUTED_BAR))
        b.append(text(rx + 190 + rw - 14, yy + 16, pct(v, 1), 13.5, "t mono", 600, delay=1.2 + i * 0.1))
    b.append(text(rx, 392, "Provider A sends each transfer's detail a day later; the matcher tries once, before it arrives.", 12.5, "t mute", delay=2.0))
    return frame(w, h, "".join(b), title="Friction before the exit")


def bet(sim, V):
    w, h = 1200, 450
    af, c = sim["options"]["A+F"], sim["options"]["C"]
    allv = [p["net"] for p in af["trajectory"] + c["trajectory"]] + [0]
    import math
    step = 500000
    lo = math.floor(min(allv) / step) * step
    hi = math.ceil(max(allv) / step) * step
    x0, y0, W, H = 110, 130, 640, 240
    X = lambda m: x0 + (m - 12) / 24 * W
    Y = lambda v: y0 + (hi - v) / (hi - lo) * H
    b = [kicker(48, 58, "04 · THE BET, SAME MEASURE FOR BOTH"),
         text(48, 100, "Link every payment and measure it. Don't give credit away.", 30, "t serif", 500, delay=0.1)]
    for m in range(12, 37, 6):
        b.append(text(X(m), y0 + H + 24, "month %d" % m, 12, "t mute", 400, "middle"))
    v = lo
    while v <= hi + 1:
        b.append(text(x0 - 12, Y(v) + 4, ("%+.1fM" % (v / 1e6)).replace("+0.0M", "0").replace("-", "−"), 11.5, "t mute", 400, "end"))
        b.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#fff" stroke-opacity=".06"/>' % (x0, x0 + W, Y(v), Y(v)))
        v += step
    b.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" stroke="#fff" stroke-opacity=".35"/>' % (x0, x0 + W, Y(0), Y(0)))
    x24 = X(24)
    b.append('<g class="fade" style="animation-delay:1.2s"><line x1="%.1f" x2="%.1f" y1="%d" y2="%d" stroke="#fff" stroke-opacity=".3" stroke-dasharray="3 5"/>%s</g>' % (
        x24, x24, y0 - 4, y0 + H, text(x24 + 6, y0 + 8, "memo horizon · 24 months", 11.5, "t mute")))
    b.append(text(x0 + 6, Y(0) - 8, "break-even", 11.5, "t mute"))
    for i, (op, col, name) in enumerate([(af, GREEN, "A + F · retention"), (c, CORAL, "C · collections pilot")]):
        pts = [(p["month"], p["net"]) for p in op["trajectory"]]
        d = "M" + " L".join("%.1f %.1f" % (X(m), Y(v)) for m, v in pts)
        length = sum(((X(a[0]) - X(b_[0])) ** 2 + (Y(a[1]) - Y(b_[1])) ** 2) ** .5 for a, b_ in zip(pts, pts[1:])) + 10
        b.append('<path class="draw" style="--len:%.0f;animation-delay:%.2fs" d="%s" fill="none" stroke="%s" stroke-width="3" stroke-linecap="round"/>' % (length, 0.3 + i * 0.3, d, col))
        m, v = pts[-1]
        b.append(text(X(m) + 10, Y(v) + 4, mxn(v), 13, "t", 650, delay=2.4, fill=col))
        b.append(text(X(m) + 10, Y(v) + 20, "at month 36", 11, "t mute", delay=2.4))
        b.append('<g class="fade" style="animation-delay:.4s"><rect x="%d" y="416" width="16" height="3" rx="1.5" fill="%s"/>%s</g>' % (110 + i * 230, col, text(132 + i * 230, 422, name, 12.5, "t soft")))
    if af["payback_month"]:
        pm = af["payback_month"]
        b.append('<g class="fade" style="animation-delay:2.2s"><circle cx="%.1f" cy="%.1f" r="7" fill="%s" stroke="%s" stroke-width="3"/>%s</g>' % (
            X(pm), Y(0), GREEN, NAVY, text(X(pm), Y(0) - 16, "pays back · month %d" % pm, 13, "t green", 650, "middle")))
    rx = 930
    cards = [(mxn(af["net_24m"]), "A + F at 24 months", GREEN), (mxn(c["net_24m"]), "Collections at 24 months", CORAL),
             ("%d / 72" % af["eng_weeks"], "engineering weeks used", "#fff")]
    for i, (big, lab, col) in enumerate(cards):
        yy = 150 + i * 78
        b.append('<g class="fade" style="animation-delay:%.2fs">%s%s</g>' % (0.8 + i * 0.2, text(rx, yy, big, 28, "t", 650, fill=col), text(rx, yy + 22, lab, 12.5, "t soft")))
    return frame(w, h, "".join(b), title="A+F vs collections, cumulative net")


def architecture():
    w, h = 1200, 600
    css = """
      .node rect{fill:#0b1a3a;stroke:rgba(255,255,255,.16)}
      .node.key rect{stroke:%(g)s;stroke-opacity:.7}
      .edge{fill:none;stroke:rgba(255,255,255,.16);stroke-width:2}
      .flow{fill:none;stroke:%(g)s;stroke-width:2.5;stroke-linecap:round;stroke-dasharray:6 18;animation:flow 1.6s linear infinite}
      @keyframes flow{to{stroke-dashoffset:-24}}
      .zone{fill:rgba(255,255,255,.025);stroke:rgba(255,255,255,.1);stroke-dasharray:5 6}
    """ % {"g": GREEN}

    def node(x, y, wd, ht, title, sub, key=False, delay=0.0):
        return ('<g class="node%s fade" style="animation-delay:%.2fs"><rect x="%d" y="%d" width="%d" height="%d" rx="14"/>%s%s</g>' % (
            " key" if key else "", delay, x, y, wd, ht, text(x + 16, y + 27, title, 14.5, "t", 650),
            "".join(text(x + 16, y + 48 + 17 * i, s, 12, "t mute") for i, s in enumerate(sub))))

    b = [kicker(48, 52, "ARCHITECTURE · ONE PYTHON PACKAGE, TWO DOORS"),
         text(48, 92, "From eight CSVs to a decision, with the graded path kept apart.", 26, "t serif", 500, delay=0.1)]
    # zones
    b.append('<rect class="zone" x="36" y="120" width="1128" height="200" rx="18"/>')
    b.append(text(52, 142, "OFFLINE · DETERMINISTIC · STANDARD LIBRARY ONLY", 11.5, "t mute", 600, extra=' letter-spacing="1.6"'))
    b.append('<rect class="zone" x="36" y="338" width="1128" height="222" rx="18"/>')
    b.append(text(1148, 360, "THE DECISION APP · SAME CODE, SAME NUMBERS", 11.5, "t mute", 600, "end", extra=' letter-spacing="1.6"'))
    nodes = [
        (56, 160, 180, 140, "8 CSV files", ["companies · payments", "allocations · obligations", "coverage · economics", "sessions · support"], False),
        (272, 160, 196, 140, "io.py · data contract", ["required files, columns", "BOM, CRLF, any order", "fails loudly, never half"], False),
        (504, 160, 214, 140, "review.py · 5 columns", ["5 ordered state rules", "shares and contribution", "Decimal, ROUND_HALF_UP", "a reason per row"], True),
        (754, 160, 190, 140, "company_review.csv", ["the graded output", "one row per company"], True),
        (980, 160, 170, 140, "tests", ["a second, independent", "implementation agrees", "on all 1,200 rows"], False),
        (56, 380, 250, 160, "analysis.py · the memo", ["every memo number", "retention curves", "offer economics", "segments, friction", "investment model"], False),
        (340, 380, 250, 160, "decision modules", ["highlights · simulator", "risk model (logistic)", "alerts · tripwires", "matching · at-risk", "incident · what-if · synth"], False),
        (624, 380, 250, 160, "server.py · stdlib HTTP", ["sign-in, cookie sessions", "fail-closed in prod", "gzip, warm cache", "CSP, no external calls"], True),
        (908, 380, 242, 160, "browser · 12 views", ["Panorama slicer + slides", "ECharts (vendored)", "ES / EN · light / dark", "optional copilots"], False),
    ]
    for i, (x, y, wd, ht, t, sub, key) in enumerate(nodes):
        b.append(node(x, y, wd, ht, t, sub, key, 0.2 + i * 0.12))
    edges = ["M236 230 L272 230", "M468 230 L504 230", "M718 230 L754 230", "M944 230 L980 230",
             "M146 300 L146 380", "M611 300 C611 344 465 336 465 380", "M306 460 L340 460", "M590 460 L624 460", "M874 460 L908 460"]
    for i, d in enumerate(edges):
        b.append('<path class="edge" d="%s"/><path class="flow" style="animation-delay:%.2fs" d="%s"/>' % (d, i * 0.18, d))
    b.append(text(600, 586, "python3 -m billpay review --data <folder> --out company_review.csv   ·   python3 -m billpay serve", 13, "t mono green", 500, "middle", delay=1.6))
    return frame(w, h, "".join(b), css, "Architecture")


def count_tests():
    suite = unittest.defaultTestLoader.discover(os.path.join(ROOT, "tests"), top_level_dir=ROOT)

    def n(s):
        return sum(n(t) for t in s) if isinstance(s, unittest.TestSuite) else 1
    return n(suite)


def main():
    os.makedirs(OUT, exist_ok=True)
    ds = load_folder(os.path.join(ROOT, "data"))
    V = _build(ds)[0].v
    figs = {
        "hero.svg": hero(V, count_tests()),
        "alarm.svg": funnel(V),
        "curves.svg": curves(retention_curves(ds), V),
        "friction.svg": friction(V),
        "bet.svg": bet(simulate(ds), V),
        "architecture.svg": architecture(),
    }
    for name, svg in figs.items():
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            f.write(svg)
        print("wrote docs/readme/%s (%d KB)" % (name, len(svg) // 1024 + 1))


if __name__ == "__main__":
    main()

"""Command line entry point.

    python3 -m billpay review   --data data --out company_review.csv
    python3 -m billpay company  CMP-10749 --data data
    python3 -m billpay suggest  --data data --out out/suggestions.csv
    python3 -m billpay atrisk   --data data --out out/at_risk.csv
    python3 -m billpay eval     --data data
    python3 -m billpay analysis --data data --out out
    python3 -m billpay serve    --data data --port 8000
"""
import argparse
import sys
import time

from .io import DataError, load_folder


def _load(folder):
    started = time.time()
    ds = load_folder(folder)
    for w in ds.warnings:
        print("warning: " + w, file=sys.stderr)
    return ds, time.time() - started


def cmd_review(args):
    from .review import STATES, review, write_csv
    ds, secs = _load(args.data)
    rows = review(ds)
    write_csv(rows, args.out)
    counts = {s: sum(1 for r in rows if r.retention_state == s) for s in STATES}
    print("wrote %s: %d companies (%s) in %.1fs" % (
        args.out, len(rows), ", ".join("%s %d" % kv for kv in counts.items()), secs),
        file=sys.stderr)
    return 0


def cmd_company(args):
    from .company import render_company
    ds, _ = _load(args.data)
    print(render_company(ds, args.company_id))
    return 0


def cmd_suggest(args):
    from .matching import suggest_all, write_suggestions
    ds, _ = _load(args.data)
    suggestions = suggest_all(ds, company_id=args.company)
    write_suggestions(suggestions, args.out)
    print("wrote %s: %d suggestion row(s)" % (args.out, len(suggestions)), file=sys.stderr)
    return 0


def cmd_atrisk(args):
    from .atrisk import at_risk, write_at_risk
    ds, _ = _load(args.data)
    rows = at_risk(ds)
    write_at_risk(rows, args.out)
    print("wrote %s: %d company(ies) at risk" % (args.out, len(rows)), file=sys.stderr)
    return 0


def cmd_risk(args):
    from .risk import build
    ds, _ = _load(args.data)
    r = build(ds)
    m = r["model"]
    print("Early-warning model: %s, first %d days" % (m["kind"], m["window_days"]))
    print("held-out companies: %d (trained on %d)" % (m["n_test"], m["n_train"]))
    print("AUC %.3f (segment-only baseline %.3f) · Brier %.3f (base rate %.3f)"
          % (m["auc_test"], m["auc_segment_baseline"], m["brier_test"], m["brier_base_rate"]))
    for b in m["calibration_test"]:
        print("  predicted %.0f%%  observed %.0f%%  (n=%d)" % (b["predicted"] * 100, b["observed"] * 100, b["n"]))
    print("strongest weights:")
    for c in m["coefficients"][:6]:
        print("  %+.2f  %s" % (c["weight"], c["label"]["en"]))
    if args.out:
        import csv, os
        os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
        with open(args.out, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["company_id", "probability", "level", "state", "segment", "drivers"])
            for s in sorted(r["scores"].values(), key=lambda s: -s["probability"]):
                w.writerow([s["company_id"], s["probability"], s["level"], s["state"], s["segment"],
                            "; ".join(d["label"]["en"] for d in s["drivers"])])
        print("wrote %s" % args.out, file=sys.stderr)
    return 0


def cmd_alerts(args):
    from .alerts import build, digest
    ds, _ = _load(args.data)
    print(digest(build(ds), args.lang, args.top))
    return 0


def cmd_simulate(args):
    from .simulator import simulate
    ds, _ = _load(args.data)
    levers = {}
    for item in args.set or []:
        k, _, v = item.partition("=")
        levers[k.strip()] = v
    r = simulate(ds, levers)
    for name, o in r["options"].items():
        print("%-4s net 12m MXN %12s   net 24m MXN %12s   payback month %s"
              % (name, "{:,}".format(o["net_12m"]), "{:,}".format(o["net_24m"]), o["payback_month"] or "-"))
    print("better at 12m: %s · at 24m: %s" % (r["better_12m"], r["better_24m"]))
    return 0


def cmd_incident(args):
    from .incident import examples, lookup
    ds, _ = _load(args.data)
    if not args.query:
        print("examples: " + " | ".join(examples(ds)))
        return 0
    r = lookup(ds, " ".join(args.query), args.lang)
    if not r["ok"]:
        print(r["error"], file=sys.stderr)
        return 1
    b = r["blast"]
    print("%s (%s)" % (r["title"], r["kind"]))
    for t in r["timeline"]:
        print("  %-19s %s" % (t["at"], t["what"]))
    print("payments %d · companies %d · MXN %s · rejected %d · never linked %d · linked by hand %d"
          % (b["payments"], b["companies"], "{:,.2f}".format(b["amount_mxn"]), b["rejected"],
             b["never_linked"], b["linked_by_hand"]))
    for i, line in enumerate(r["checklist"], 1):
        print("%d. %s" % (i, line))
    return 0


def cmd_whatif(args):
    from .whatif import WhatIfError, run
    ds, _ = _load(args.data)
    changes = dict(item.partition("=")[::2] for item in args.set or [])
    try:
        r = run(ds, changes, sample=args.sample)
    except WhatIfError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    for c in r["changes"]:
        print("%s: %s -> %s" % (c["cut"], c["default"], c["new"]))
    print("%d companies change state" % r["n_moved"])
    for t in r["transitions"]:
        print("  %-18s -> %-18s %d" % (t["from"], t["to"], t["n"]))
    for k, n in r["column_changes"].items():
        print("  %s changes for %d companies" % (k, n))
    for m in r["moved"]:
        print("  %s %s -> %s: %s" % (m["company_id"], m["from"], m["to"], m["why_after"]))
    print("tests that exercise this cut:\n  " + ("\n  ".join(r["tests"]) or "(none)"))
    return 0


def cmd_synth(args):
    from . import synth
    from .io import load_folder
    ds, _ = _load(args.data)
    info = synth.build(args.data, args.out, seed=args.seed)
    check = synth.check(ds, load_folder(args.out), info["company_map"])
    print("wrote %d of %d companies to %s (seed %d, ids renamed, columns shuffled, BOM + CRLF)"
          % (info["companies"], info["of"], args.out, args.seed))
    print("five columns identical for every kept company: %s" % ("yes" if check["identical"] else
          "NO (%d differences)" % check["n_differences"]))
    return 0 if check["identical"] else 1


def cmd_tripwires(args):
    from .tripwires import build
    ds, _ = _load(args.data)
    r = build(ds)
    key = "es" if args.lang == "es" else "en"
    for s in r["signals"]:
        print("[%-8s] %s" % (s["status"].upper(), s[key]))
        print("           %s" % s["note_" + key])
        print("           -> %s" % s["triggers_" + key])
    return 0


def cmd_eval(args):
    from .matching import backtest, format_backtest
    ds, _ = _load(args.data)
    result = backtest(ds)
    print(format_backtest(result))
    if args.min_precision is not None and result["precision_at_1"] < args.min_precision:
        print("FAIL: precision@1 %.3f below %.3f" % (result["precision_at_1"], args.min_precision),
              file=sys.stderr)
        return 1
    return 0


def cmd_analysis(args):
    from .analysis import run_analysis
    ds, _ = _load(args.data)
    paths = run_analysis(ds, args.out)
    for p in paths:
        print("wrote " + p, file=sys.stderr)
    return 0


def cmd_serve(args):
    from .web.server import serve
    serve(args.data, host=args.host, port=args.port)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python3 -m billpay",
                                     description="BillPay Mexico company review")
    sub = parser.add_subparsers(dest="command")

    def add(name, func, help_text):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--data", default="data", help="folder with the eight CSV files")
        p.set_defaults(func=func)
        return p

    p = add("review", cmd_review, "write company_review.csv (the five columns)")
    p.add_argument("--out", default="company_review.csv")
    p = add("company", cmd_company, "explain what happened to one company")
    p.add_argument("company_id")
    p = add("suggest", cmd_suggest, "suggest invoices for unlinked payments")
    p.add_argument("--out", default="out/suggestions.csv")
    p.add_argument("--company", default=None, help="only this company")
    p = add("atrisk", cmd_atrisk, "worklist of active companies drowning in unlinked payments")
    p.add_argument("--out", default="out/at_risk.csv")
    p = add("risk", cmd_risk, "early-warning churn score: validation report and scores")
    p.add_argument("--out", default="out/risk_scores.csv")
    p = add("alerts", cmd_alerts, "alerts before the next month-end close (text digest)")
    p.add_argument("--lang", default="es", choices=("es", "en"))
    p.add_argument("--top", type=int, default=10)
    p = add("simulate", cmd_simulate, "A+F vs C with the memo's model; --set lever=value")
    p.add_argument("--set", action="append", help="e.g. --set a_lapse_cut=0.04 --set c_cannibal=0")
    p = add("incident", cmd_incident, "payment incident: PAY-, BAT-, SUP-, CMP- or 'PROV_A 2026-06-15'")
    p.add_argument("query", nargs="*")
    p.add_argument("--lang", default="es", choices=("es", "en"))
    p = add("whatif", cmd_whatif, "move one cut of config.py and see who changes state")
    p.add_argument("--set", action="append", help="e.g. --set active_from=2026-06-01")
    p.add_argument("--sample", type=int, default=10)
    p = add("synth", cmd_synth, "write an unseen packet (renamed ids, shuffled) and check the columns")
    p.add_argument("--out", default="out/synthetic")
    p.add_argument("--seed", type=int, default=7)
    p = add("tripwires", cmd_tripwires, "the bet's traffic light: what would change course")
    p.add_argument("--lang", default="es", choices=("es", "en"))
    p = add("eval", cmd_eval, "backtest the suggester against MANUAL links")
    p.add_argument("--min-precision", type=float, default=None)
    p = add("analysis", cmd_analysis, "compute the numbers behind the memo")
    p.add_argument("--out", default="out")
    p = add("serve", cmd_serve, "run the web app")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8000)

    argv = list(sys.argv[1:] if argv is None else argv)
    commands = set(sub.choices)
    if not argv or (argv[0] not in commands and argv[0] not in ("-h", "--help")):
        # `python3 -m billpay [--data X --out Y]` means `review`
        argv = ["review"] + argv
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except DataError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

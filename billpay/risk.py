"""Early-warning risk score: how likely a company is to stop paying through BillPay.

A plain logistic regression, fitted here with Newton's method (standard library only, no
network, no AI). It is an *aid for Customer Success*, never an input to the five review
columns, which stay rule-based (Annex 1).

Design choices, each one defendable in the session:
* **Only the first 30 days after activation** are used, plus the profile known at signup.
  That is when CS can still act (the UUID template at day 30, the same moment as the
  experiment), and it keeps out the leak of "stopped paying" itself: the median mid
  lapser's last payment is around day 85.
* **Trained on matured companies whose outcome is known:** LAPSED (1) vs ACTIVE (0).
  NOT_DUE and INSUFFICIENT_DATA are left out: for them "did not pay" is not a churn label.
* **Validated on companies the model never saw:** a fixed 70/30 split by a hash of the id.
  The report gives AUC, Brier score, calibration by bucket, and the AUC of a simple
  segment-only baseline, so the model has to earn its place.
* **Explained per company:** each score comes with the three factors that push it most,
  measured as coefficient x standardised value (the log-odds contribution).
* It shows association, not cause. A high score says "look here first", not "this feature
  makes them leave".
"""
import hashlib
import math
from typing import Dict, List, Optional

from .analysis import Ctx, _ctx
from .config import DEFAULT as CFG

WINDOW_DAYS = 30
L2 = 1.0            # ridge penalty on standardised coefficients (not on the intercept)
TRAIN_SHARE = 0.70
SPLIT_SALT = "clara-risk-v1"

BANDS = {"1-10": 0, "11-50": 1, "51-250": 2, "251+": 3}

# name -> (label_es, label_en). Order is the model's feature order. The first-30-day workflow
# is one category with bulk-led as the reference: shares of SINGLE / inbox / bulk add up to
# one, and as separate shares their coefficients are not readable on their own.
FEATURES = [  # name, (high es, high en), (low es, low en)
    ("no_payments_30d", ("Sin pagos en sus primeros 30 días", "No payments in its first 30 days"),
     ("Pagó en sus primeros 30 días", "Paid in its first 30 days")),
    ("log_payments_30d", ("Muchos pagos en sus primeros 30 días", "Many payments in its first 30 days"),
     ("Pocos pagos en sus primeros 30 días", "Few payments in its first 30 days")),
    ("workflow_single", ("Paga uno por uno (no con archivo masivo)", "Pays one by one (not by bulk file)"),
     ("No paga uno por uno", "Does not pay one by one")),
    ("workflow_inbox", ("Paga desde la bandeja (no con archivo masivo)", "Pays from the inbox (not by bulk file)"),
     ("No paga desde la bandeja", "Does not pay from the inbox")),
    ("workflow_mixed", ("Flujo mixto (no con archivo masivo)", "Mixed workflow (not by bulk file)"),
     ("Flujo no mixto", "Not a mixed workflow")),
    ("not_auto_share_30d", ("Muchos pagos no se ligaron solos", "Many payments did not link by themselves"),
     ("Sus pagos se ligaron solos", "Its payments linked by themselves")),
    ("bulk_unref_share_30d", ("Archivos masivos sin UUID", "Bulk files without UUID"),
     ("Archivos masivos con UUID", "Bulk files with UUID")),
    ("own_funds_share_30d", ("Paga mucho con fondos propios", "Pays a lot with its own funds"),
     ("Paga poco con fondos propios", "Pays little with its own funds")),
    ("log_team", ("Equipo de finanzas grande", "Large finance team"),
     ("Equipo de finanzas chico", "Small finance team")),
    ("employee_band", ("Empresa grande", "Large company"), ("Empresa chica", "Small company")),
    ("offer_fin0_120", ("Entró con la oferta FIN0_120", "Joined with the FIN0_120 offer"),
     ("Entró sin la oferta FIN0_120", "Joined without the FIN0_120 offer")),
    ("erp_desktop", ("ERP de escritorio", "Desktop ERP"), ("Sin ERP de escritorio", "No desktop ERP")),
    ("erp_cloud", ("ERP en la nube", "Cloud ERP"), ("Sin ERP en la nube", "No cloud ERP")),
    ("erp_none", ("Sin ERP", "No ERP"), ("Tiene ERP", "Has an ERP")),
    ("channel_accountant", ("Llegó por un contador", "Came through an accountant"),
     ("No llegó por un contador", "Did not come through an accountant")),
    ("channel_self_serve", ("Se dio de alta sola", "Self-serve signup"),
     ("No se dio de alta sola", "Not a self-serve signup")),
    ("has_own_funds_account", ("Tiene cuenta de fondos propios", "Has an own-funds account"),
     ("Sin cuenta de fondos propios", "No own-funds account")),
    ("log_credit_line", ("Línea de crédito alta", "High credit line"),
     ("Línea de crédito baja", "Low credit line")),
]
NAMES = [f[0] for f in FEATURES]
LABELS = {f[0]: {"es": f[1][0], "en": f[1][1]} for f in FEATURES}          # the feature itself
LABELS_LOW = {f[0]: {"es": f[2][0], "en": f[2][1]} for f in FEATURES}      # its low side


# ---------------------------------------------------------------- features

def features(ctx: Ctx, cid: str) -> List[float]:
    c = ctx.C[cid]
    f = ctx.first(cid, WINDOW_DAYS)
    n = f["n"] if f else 0
    wf = Ctx.workflow(f)
    erp = c.get("erp_type") or ""
    ch = c.get("acquisition_channel") or ""
    credit = float(c.get("credit_line_mxn") or 0)
    return [
        1.0 if n == 0 else 0.0,
        math.log1p(n),
        1.0 if wf == "single-led" else 0.0,
        1.0 if wf == "inbox-led" else 0.0,
        1.0 if wf == "mixed" else 0.0,
        f["not_auto"] if f else 0.0,
        (f["bulk_unref"] or 0.0) * f["bulk"] if f and f["bulk_unref"] is not None else 0.0,
        f["own_funds"] if f else 0.0,
        math.log1p(ctx.team(cid)),
        float(BANDS.get(c.get("employee_band"), 1)),
        1.0 if ctx.is_offer(cid) else 0.0,
        1.0 if erp == "DESKTOP_ERP" else 0.0,
        1.0 if erp == "CLOUD_ERP" else 0.0,
        1.0 if erp == "NONE" else 0.0,
        1.0 if ch == "ACCOUNTANT" else 0.0,
        1.0 if ch == "SELF_SERVE" else 0.0,
        1.0 if (c.get("has_own_funds_account") or "") == "Y" else 0.0,
        math.log1p(credit / 1000.0),
    ]


def _in_train(cid: str) -> bool:
    h = int(hashlib.sha256((SPLIT_SALT + ":" + cid).encode("utf-8")).hexdigest()[:8], 16)
    return (h % 1000) / 1000.0 < TRAIN_SHARE


def labelled(ctx: Ctx) -> List[str]:
    """Companies with a known outcome: matured and ACTIVE or LAPSED. A company LAPSED only
    because rule 2 asks for more than one payment (it did pay since 1 May, e.g. the bimonthly
    RCV/INFONAVIT payers) has no known outcome yet and stays out of training and testing."""
    return [c for c in ctx.ids if ctx.state(c) == "ACTIVE"
            or (ctx.state(c) == "LAPSED" and not ctx.lapsed_by_threshold(c))]


def scoreable(ctx: Ctx) -> List[str]:
    """Companies with at least WINDOW_DAYS of history at the data cut."""
    return [c for c in ctx.ids if ctx.act(c) is not None
            and (CFG.data_end - ctx.act(c)).days >= WINDOW_DAYS]


# ---------------------------------------------------------------- the model

def _sigmoid(z: float) -> float:
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def _solve(A: List[List[float]], b: List[float]) -> List[float]:
    """Gaussian elimination with partial pivoting (A is small and well conditioned by L2)."""
    n = len(b)
    M = [row[:] + [b[i]] for i, row in enumerate(A)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(M[r][col]))
        M[col], M[piv] = M[piv], M[col]
        p = M[col][col]
        if abs(p) < 1e-12:
            continue
        for r in range(col + 1, n):
            k = M[r][col] / p
            if k:
                for j in range(col, n + 1):
                    M[r][j] -= k * M[col][j]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        s = M[r][n] - sum(M[r][j] * x[j] for j in range(r + 1, n))
        x[r] = s / M[r][r] if abs(M[r][r]) > 1e-12 else 0.0
    return x


class Model:
    def __init__(self, means, sds, weights):
        self.means, self.sds, self.w = means, sds, weights   # w[0] is the intercept

    def z(self, x):
        return [(v - m) / s for v, m, s in zip(x, self.means, self.sds)]

    def prob(self, x) -> float:
        zx = self.z(x)
        return _sigmoid(self.w[0] + sum(wi * xi for wi, xi in zip(self.w[1:], zx)))

    def contributions(self, x) -> Dict[str, tuple]:
        """name -> (log-odds push vs the average company, True if the value is above average)."""
        zx = self.z(x)
        return {n: (wi * xi, xi > 0) for n, wi, xi in zip(NAMES, self.w[1:], zx)}


def fit(X: List[List[float]], y: List[int], l2: float = L2, iters: int = 25) -> Model:
    d = len(X[0])
    means = [sum(r[j] for r in X) / len(X) for j in range(d)]
    sds = []
    for j in range(d):
        v = sum((r[j] - means[j]) ** 2 for r in X) / len(X)
        sds.append(math.sqrt(v) if v > 1e-12 else 1.0)
    Z = [[1.0] + [(r[j] - means[j]) / sds[j] for j in range(d)] for r in X]
    w = [0.0] * (d + 1)
    for _ in range(iters):
        grad = [0.0] * (d + 1)
        H = [[0.0] * (d + 1) for _ in range(d + 1)]
        for zi, yi in zip(Z, y):
            p = _sigmoid(sum(a * b for a, b in zip(w, zi)))
            g, h = p - yi, p * (1 - p)
            for a in range(d + 1):
                grad[a] += g * zi[a]
                ha = h * zi[a]
                Ha = H[a]
                for b in range(a, d + 1):
                    Ha[b] += ha * zi[b]
        for a in range(d + 1):
            for b in range(a):
                H[a][b] = H[b][a]
        for a in range(1, d + 1):            # ridge, intercept free
            grad[a] += l2 * w[a]
            H[a][a] += l2
        step = _solve(H, grad)
        w = [wi - si for wi, si in zip(w, step)]
        if max(abs(s) for s in step) < 1e-8:
            break
    return Model(means, sds, w)


# ---------------------------------------------------------------- evaluation

def auc(scores: List[float], y: List[int]) -> Optional[float]:
    """Probability that a random lapsed company scores above a random active one (ties = 1/2)."""
    pairs = sorted(zip(scores, y))
    pos = sum(y)
    neg = len(y) - pos
    if not pos or not neg:
        return None
    rank_sum, i = 0.0, 0
    while i < len(pairs):
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0
        rank_sum += avg_rank * sum(lbl for _, lbl in pairs[i:j])
        i = j
    return (rank_sum - pos * (pos + 1) / 2.0) / (pos * neg)


def calibration(probs: List[float], y: List[int], bins=(0.1, 0.3, 0.5, 0.7, 1.01)) -> List[dict]:
    out, lo = [], 0.0
    for hi in bins:
        idx = [i for i, p in enumerate(probs) if lo <= p < hi]
        if idx:
            out.append({"from": lo, "to": min(hi, 1.0), "n": len(idx),
                        "predicted": round(sum(probs[i] for i in idx) / len(idx), 3),
                        "observed": round(sum(y[i] for i in idx) / len(idx), 3)})
        lo = hi
    return out


def _segment_baseline(ctx, train, test):
    rates = {}
    for s in ("offer", "mid", "small"):
        grp = [c for c in train if ctx.seg(c) == s]
        rates[s] = sum(ctx.lapsed(c) for c in grp) / len(grp) if grp else 0.0
    return auc([rates[ctx.seg(c)] for c in test], [int(ctx.lapsed(c)) for c in test])


# ---------------------------------------------------------------- public API

def _level(p: float) -> str:
    return "HIGH" if p >= 0.5 else ("MEDIUM" if p >= 0.2 else "LOW")


def build(ds) -> dict:
    """Fit, validate on held-out companies, refit on all, and score every company."""
    ctx = _ctx(ds)
    cached = getattr(ctx, "_risk", None)
    if cached is not None:
        return cached
    known = labelled(ctx)
    train = [c for c in known if _in_train(c)]
    test = [c for c in known if not _in_train(c)]
    feats = {c: features(ctx, c) for c in ctx.ids}
    y_of = {c: int(ctx.lapsed(c)) for c in known}

    held = fit([feats[c] for c in train], [y_of[c] for c in train])
    p_test = [held.prob(feats[c]) for c in test]
    y_test = [y_of[c] for c in test]
    brier = sum((p - t) ** 2 for p, t in zip(p_test, y_test)) / len(test) if test else None
    base_rate = sum(y_of[c] for c in train) / len(train) if train else 0.0

    model = fit([feats[c] for c in known], [y_of[c] for c in known])
    coefs = sorted(({"feature": n, "label": LABELS[n], "weight": round(w, 3)}
                    for n, w in zip(NAMES, model.w[1:])), key=lambda r: -abs(r["weight"]))

    scores = {}
    for c in scoreable(ctx):
        x = feats[c]
        p = model.prob(x)
        contrib = model.contributions(x)
        top = sorted(contrib.items(), key=lambda kv: -kv[1][0])[:3]
        scores[c] = {
            "company_id": c,
            "probability": round(p, 3),
            "level": _level(p),
            "state": ctx.state(c),
            "segment": ctx.seg(c),
            "days_since_activation": (CFG.data_end - ctx.act(c)).days,
            # Only what pushes risk up, described on the side it is on (high or low value).
            "drivers": [{"feature": n, "label": LABELS[n] if high else LABELS_LOW[n],
                         "push": round(v, 2)} for n, (v, high) in top if v > 0.05],
        }
    result = {
        "model": {
            "kind": "logistic regression (Newton, L2 = %.1f on standardised features)" % L2,
            "window_days": WINDOW_DAYS,
            "label": "LAPSED (1) vs ACTIVE (0) among matured companies",
            "n_train": len(train), "n_test": len(test), "n_all": len(known),
            "lapse_rate_train": round(base_rate, 3),
            "auc_test": round(auc(p_test, y_test), 3) if test else None,
            "auc_segment_baseline": round(_segment_baseline(ctx, train, test), 3) if test else None,
            "brier_test": round(brier, 3) if brier is not None else None,
            "brier_base_rate": round(sum((base_rate - t) ** 2 for t in y_test) / len(test), 3)
            if test else None,
            "calibration_test": calibration(p_test, y_test),
            "coefficients": coefs,
            "caveat": ("Association, not cause. Built only from the first 30 days and the "
                       "signup profile; it never changes the five review columns."),
        },
        "scores": scores,
    }
    ctx._risk = result
    return result


def score(ds, cid: str) -> Optional[dict]:
    return build(ds)["scores"].get(cid)

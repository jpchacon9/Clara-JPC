"""English UI dictionary (billpay/web/static/en.js) covers the Spanish UI chrome.

The web UI hard-codes Spanish in index.html and in app.js string/template literals; en.js
translates the rendered DOM. This test extracts every candidate Spanish UI string of two or
more words from both files and checks that en.js covers it, mirroring the lookup order of
en.js: exact match, then a trailing colon, then patterns (with their quick keyword test),
then a split on " · " where every Spanish part must be covered. Stdlib only, no browser.
"""
import html
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "billpay" / "web" / "static"
SENTINEL = "\x00"  # stands for a ${...} placeholder or a concatenated expression

SPANISH_CHARS = re.compile(r"[áéíóúñüÁÉÍÓÚÑÜ¿¡]")
SPANISH_WORDS = {
    "de", "la", "el", "los", "las", "que", "por", "con", "para", "sin", "del", "al", "una",
    "un", "es", "se", "su", "sus", "lo", "en", "y", "o", "hay", "solo", "esta", "este", "esto",
    "cada", "cuando", "como", "pero", "si", "hasta", "desde", "entre", "sobre", "todos", "todas",
    "mayor", "menos", "pagos", "pago", "datos", "oferta", "cobertura", "ficha", "cartera",
    "estado", "estados", "factura", "facturas", "proveedor", "canal", "equipo", "motivo",
    "fecha", "monto", "origen", "tipo", "grupo", "archivo", "filas", "pendiente", "otro",
    "aceptar", "rechazar", "siguiente", "anterior", "exportar", "descargar", "enviar", "modo",
    "oscuro", "claro", "pregunta", "respuesta", "liquidados", "rechazados", "mes", "meses",
    "semanas", "fuente", "completa", "parcial", "desconectada", "contacto", "propuesta", "ver",
    "cargar", "abrir", "buscar", "ligar", "ligado", "ligados", "cierre", "retenida", "contactada",
}
WORD = re.compile(r"[^\W\d_]+")
TAG = re.compile(r"<[^>]*>")
I18N_ATTRS = re.compile(r"""\b(?:placeholder|title|aria-label|alt)\s*=\s*(?:"([^"]*)"|'([^']*)')""")


# ---------------------------------------------------------------- en.js parsing
def _js_string(body):
    return json.loads('"' + body + '"')


def _block(src, start_marker, end_marker):
    start = src.index(start_marker) + len(start_marker)
    return src[start:src.index(end_marker, start)]


def load_dictionary():
    src = (STATIC / "en.js").read_text(encoding="utf-8")
    exact, dupes = {}, []
    pair = re.compile(r'^\s*"((?:[^"\\]|\\.)*)"\s*:\s*"((?:[^"\\]|\\.)*)",?\s*$')
    for line in _block(src, "window.EN_EXACT = {", "\n};").splitlines():
        m = pair.match(line)
        if m:
            key, val = _js_string(m.group(1)), _js_string(m.group(2))
            if key in exact:
                dupes.append(key)
            exact[key] = val
    patterns = []
    pat = re.compile(r'^\s*\[/(.+?)/([a-z]*),\s*"((?:[^"\\]|\\.)*)"\],?\s*$')
    for line in _block(src, "window.EN_PATTERNS = [", "\n];").splitlines():
        m = pat.match(line)
        if m:
            source, flags, repl = m.group(1), m.group(2), _js_string(m.group(3))
            rx = re.compile(source, re.I if "i" in flags else 0)
            patterns.append((rx, quick_key(source, flags), repl, source))
    skip = set()
    item = re.compile(r'^\s*"((?:[^"\\]|\\.)*)",?\s*$')
    for line in _block(src, "window.EN_SKIP = [", "\n];").splitlines():
        m = item.match(line)
        if m:
            skip.add(_js_string(m.group(1)))
    return exact, patterns, skip, dupes


def quick_key(source, flags):
    """Same derivation as patternKey() in en.js: the longest literal letter run (3+)."""
    s = re.sub(r"\\.", " ", source)
    s = re.sub(r"\[[^\]]*\]", " ", s)
    s = re.sub(r"\([^()]*\|[^()]*\)", " ", s)
    s = re.sub(r"\([^()]*\)[?*]", " ", s)
    s = re.sub(r"[A-Za-zÀ-ÿ][?*{]", " ", s)
    runs = re.findall(r"[A-Za-zÀ-ÿ]{3,}", s)
    if not runs:
        return None
    key = max(runs, key=len)
    return key.lower() if "i" in flags else key


# ---------------------------------------------------------------- candidate extraction
def is_spanish(text):
    if SPANISH_CHARS.search(text):
        return True
    return any(w.lower() in SPANISH_WORDS for w in WORD.findall(text))


def norm(text):
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def pieces(value):
    """Text pieces of a literal: text between tags plus i18n attribute values."""
    out = [p for p in TAG.split(value)]
    for tag in re.findall(r"<[^>]*>", value):
        out.extend(a or b for a, b in I18N_ATTRS.findall(tag))
    return out


def scan_js(src):
    """Tokenize JS just enough to collect string and template literals.

    Returns [(start, end, value)] where template placeholders are SENTINEL. Literals nested in
    ${...} are returned too. Comments and regex literals are skipped."""
    out = []
    n = len(src)
    regex_prev = set("(,=:[!&|?{};+-*%<>~^")
    keywords_before_regex = {"return", "typeof", "case", "in", "of", "else", "void"}

    def read_string(i):
        quote, j, buf = src[i], i + 1, []
        while j < n and src[j] != quote:
            if src[j] == "\\":
                nxt = src[j + 1]
                buf.append({"n": "\n", "t": "\t", "r": "\r"}.get(nxt, nxt))
                j += 2
                continue
            buf.append(src[j])
            j += 1
        return j + 1, "".join(buf)

    def read_regex(i):
        j, in_class = i + 1, False
        while j < n:
            c = src[j]
            if c == "\\":
                j += 2
                continue
            if c == "[":
                in_class = True
            elif c == "]":
                in_class = False
            elif c == "/" and not in_class:
                j += 1
                while j < n and src[j].isalpha():
                    j += 1
                return j
            j += 1
        return j

    def read_template(i):
        j, buf = i + 1, []
        while j < n:
            c = src[j]
            if c == "\\":
                buf.append(src[j + 1])
                j += 2
            elif c == "`":
                out.append((i, j + 1, "".join(buf)))
                return j + 1
            elif c == "$" and src.startswith("${", j):
                j = scan(j + 2, True)
                buf.append(SENTINEL)
            else:
                buf.append(c)
                j += 1
        return j

    def scan(i, stop_at_brace):
        depth, prev, word = 0, "", ""
        while i < n:
            c = src[i]
            if c in " \t\r\n":
                i += 1
                continue
            if src.startswith("//", i):
                i = src.find("\n", i)
                i = n if i == -1 else i
                continue
            if src.startswith("/*", i):
                i = src.index("*/", i) + 2
                continue
            if c in "\"'":
                i, value = read_string(i)
                out.append((i - len(value) - 2, i, value))
                prev, word = "a", ""
                continue
            if c == "`":
                i = read_template(i)
                prev, word = "a", ""
                continue
            if c == "/":
                if prev == "" or prev in regex_prev or word in keywords_before_regex:
                    i = read_regex(i)
                    prev, word = "a", ""
                else:
                    i += 1
                    prev, word = "/", ""
                continue
            if c.isalnum() or c in "_$":
                j = i
                while j < n and (src[j].isalnum() or src[j] in "_$"):
                    j += 1
                word, prev = src[i:j], "a"
                i = j
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                if stop_at_brace and depth == 0:
                    return i + 1
                depth -= 1
            prev, word = c, ""
            i += 1
        return i

    scan(0, False)
    return out


CONCAT_BETWEEN = re.compile(r"\s*\+\s*[\w.$]+(?:\[[^\]]*\])?(?:\([^()]*\))?\s*\+\s*")


def js_literals(src):
    """Literal values with string concatenation folded in as SENTINEL."""
    tokens = sorted(scan_js(src))
    values, i = [], 0
    while i < len(tokens):
        start, end, value = tokens[i]
        while i + 1 < len(tokens) and CONCAT_BETWEEN.fullmatch(src[end:tokens[i + 1][0]]):
            i += 1
            value += SENTINEL + tokens[i][2]
            end = tokens[i][1]
        if re.match(r"\s*\+", src[end:end + 20]):
            value += SENTINEL
        if re.search(r"\+\s*$", src[max(0, start - 20):start]):
            value = SENTINEL + value
        values.append(value)
        i += 1
    return values


def html_texts(src):
    src = re.sub(r"<!--.*?-->", " ", src, flags=re.S)
    src = re.sub(r"<(script|style)\b.*?</\1>", " ", src, flags=re.S | re.I)
    return pieces(src)


def candidates():
    found = {}
    sources = [("index.html", html_texts((STATIC / "index.html").read_text(encoding="utf-8")))]
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    sources.append(("app.js", [p for v in js_literals(app) for p in pieces(v)]))
    for origin, texts in sources:
        for raw in texts:
            with_value = norm(raw.replace(SENTINEL, "12"))
            without = norm(raw.replace(SENTINEL, ""))
            if len(WORD.findall(without)) < 2 or not (is_spanish(without) or is_spanish(with_value)):
                continue
            display = norm(raw.replace(SENTINEL, "{…}"))
            found.setdefault(display, (origin, {with_value, without}))
    return found


# ---------------------------------------------------------------- coverage (mirrors en.js)
class Coverage:
    def __init__(self, exact, patterns):
        self.exact, self.patterns = exact, patterns

    def covered(self, text, depth=0):
        text = norm(text)
        if text in self.exact:
            return True
        if text.endswith(":") and self.covered(text[:-1].rstrip(), depth + 1):
            return True
        for rx, key, _repl, _src in self.patterns:
            if key is not None and key not in (text.lower() if rx.flags & re.I else text):
                continue
            if rx.search(text):
                return True
        if depth < 2 and " · " in text:
            parts = text.split(" · ")
            return all(self.covered(p, depth + 1) or not is_spanish(p) for p in parts)
        return False


class EnglishDictionaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.exact, cls.patterns, cls.skip, cls.dupes = load_dictionary()
        cls.coverage = Coverage(cls.exact, cls.patterns)

    def test_dictionary_parses(self):
        self.assertGreater(len(self.exact), 200)
        self.assertGreater(len(self.patterns), 10)
        self.assertEqual(self.dupes, [], "duplicate EN_EXACT keys")

    def test_every_spanish_ui_string_is_covered(self):
        missing = []
        for display, (origin, variants) in sorted(candidates().items()):
            if display in self.skip or variants & self.skip:
                continue
            if not any(self.coverage.covered(v) for v in variants):
                missing.append(f"{origin}: {display}")
        self.assertEqual(missing, [], "Spanish UI strings without English:\n  " + "\n  ".join(missing))

    def test_patterns_are_anchored_and_not_global(self):
        for rx, _key, _repl, source in self.patterns:
            self.assertTrue(source.startswith("^") and source.endswith("$"), source)

    def test_translations_are_idempotent(self):
        """An English value must never be re-translated into something else."""
        for es, en in self.exact.items():
            if en in self.exact:
                self.assertEqual(self.exact[en], en, f"{es!r} -> {en!r} -> {self.exact[en]!r}")
            for rx, key, _repl, source in self.patterns:
                if key is not None and key not in en:
                    continue
                self.assertIsNone(rx.search(en), f"pattern {source} matches English {en!r}")

    def test_skip_list_is_small_and_real(self):
        self.assertLess(len(self.skip), 25)

    def test_extractor_sees_known_strings(self):
        found = candidates()
        for probe in ("Pagos y conciliación", "Motivo de decisión", "Prioridad de Customer Success"):
            self.assertIn(probe, found)


if __name__ == "__main__":
    unittest.main()

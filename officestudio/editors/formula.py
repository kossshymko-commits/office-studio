"""Мини-движок формул Excel: =СУММ(A1:A10), =ЕСЛИ(B2>100;"да";"нет"), ВПР и др.

Понимает английские и русские имена функций, разделители аргументов ; и , ."""
from __future__ import annotations

import datetime as _dt
import math
import re
from typing import Any, Callable

ERR = "#ОШИБКА"
DIV0 = "#ДЕЛ/0!"
REF = "#ССЫЛКА!"
NA = "#Н/Д"
NAME = "#ИМЯ?"


class FormulaError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def col_to_idx(col: str) -> int:
    n = 0
    for ch in col.upper():
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def idx_to_col(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def parse_ref(ref: str) -> tuple[int, int]:
    m = re.fullmatch(r"\$?([A-Za-z]{1,3})\$?(\d+)", ref.strip())
    if not m:
        raise FormulaError(REF)
    return int(m.group(2)) - 1, col_to_idx(m.group(1))


def cell_name(r: int, c: int) -> str:
    return f"{idx_to_col(c)}{r + 1}"


TOKEN = re.compile(r"""
 (?P<ws>\s+)
|(?P<str>"(?:[^"]|"")*")
|(?P<ref>(?:(?:'[^']+'|[A-Za-zА-Яа-яЁё_][\wЁё ]*?)!)?\$?[A-Za-z]{1,3}\$?\d+(?::\$?[A-Za-z]{1,3}\$?\d+)?)(?![\w(])
|(?P<num>\d+(?:[.,]\d+)?(?:[eE][+-]?\d+)?)
|(?P<func>[A-Za-zА-Яа-яЁё_][\wЁё.]*)(?=\s*\()
|(?P<bool>(?:TRUE|FALSE|ИСТИНА|ЛОЖЬ)\b)
|(?P<op><>|<=|>=|[-+*/^&=<>%(),;:])
""", re.X | re.I)


def tokenize(src: str) -> list[tuple[str, str]]:
    pos, out = 0, []
    while pos < len(src):
        m = TOKEN.match(src, pos)
        if not m:
            raise FormulaError(ERR)
        kind = m.lastgroup
        if kind != "ws":
            out.append((kind, m.group(kind)))
        pos = m.end()
    return out


class Range:
    def __init__(self, sheet, r1, c1, r2, c2, getter):
        self.sheet, self.r1, self.c1, self.r2, self.c2 = sheet, min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2)
        self.get = getter

    def rows(self) -> list[list[Any]]:
        return [[self.get(self.sheet, r, c) for c in range(self.c1, self.c2 + 1)] for r in range(self.r1, self.r2 + 1)]

    def values(self) -> list[Any]:
        return [v for row in self.rows() for v in row]


def _flat(args) -> list[Any]:
    out = []
    for a in args:
        if isinstance(a, Range):
            out.extend(a.values())
        elif isinstance(a, list):
            out.extend(_flat(a))
        else:
            out.append(a)
    return out


def _nums(args, include_text_numbers=False) -> list[float]:
    out = []
    for a in args:
        from_range = isinstance(a, Range)
        for v in (_flat([a]) if from_range else [a]):
            if isinstance(v, bool):
                if not from_range:
                    out.append(float(v))
            elif isinstance(v, (int, float)):
                out.append(float(v))
            elif isinstance(v, str) and v.startswith("#"):
                raise FormulaError(v)
            elif isinstance(v, str) and (not from_range or include_text_numbers):
                try:
                    out.append(float(v.replace(",", ".").replace(" ", "")))
                except ValueError:
                    if not from_range:
                        raise FormulaError("#ЗНАЧ!")
    return out


def to_num(v) -> float:
    if isinstance(v, Range):
        vals = v.values()
        v = vals[0] if vals else 0
    if v is None or v == "":
        return 0.0
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, str) and v.startswith("#"):
        raise FormulaError(v)
    try:
        return float(str(v).replace(",", ".").replace(" ", "").replace("\u00a0", ""))
    except ValueError:
        raise FormulaError("#ЗНАЧ!")


def to_str(v) -> str:
    if isinstance(v, Range):
        vals = v.values()
        v = vals[0] if vals else ""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "ИСТИНА" if v else "ЛОЖЬ"
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v)


def to_bool(v) -> bool:
    if isinstance(v, str):
        return v.strip().upper() in ("TRUE", "ИСТИНА", "1") or (v.strip() != "" and v.strip() not in ("0", "FALSE", "ЛОЖЬ"))
    return bool(to_num(v)) if not isinstance(v, bool) else v


def _crit(c) -> Callable[[Any], bool]:
    c = to_str(c) if not isinstance(c, (int, float)) else c
    if isinstance(c, (int, float)):
        return lambda v: isinstance(v, (int, float)) and float(v) == float(c)
    m = re.match(r"^(<=|>=|<>|<|>|=)?(.*)$", c)
    op, val = m.group(1) or "=", m.group(2)
    try:
        num = float(val.replace(",", "."))
        isnum = True
    except ValueError:
        isnum = False

    def f(v):
        if isnum and isinstance(v, (int, float)) and not isinstance(v, bool):
            a, b = float(v), num
        else:
            a, b = to_str(v).lower(), val.lower()
            if op == "=" and ("*" in b or "?" in b):
                return re.fullmatch(re.escape(b).replace(r"\*", ".*").replace(r"\?", "."), a) is not None
        return {"=": a == b, "<>": a != b, "<": a < b, ">": a > b, "<=": a <= b, ">=": a >= b}[op]
    return f


def _round(x, n, mode):
    x, n = to_num(x), int(to_num(n))
    k = 10 ** n
    if mode == "up":
        return math.copysign(math.ceil(abs(x) * k) / k, x)
    if mode == "down":
        return math.copysign(math.floor(abs(x) * k) / k, x)
    return math.copysign(math.floor(abs(x) * k + 0.5) / k, x)


def _vlookup(key, rng, col, exact=False):
    if not isinstance(rng, Range):
        raise FormulaError(REF)
    col = int(to_num(col))
    exact = not to_bool(exact) if exact is not None else False
    rows = rng.rows()
    for row in rows:
        v = row[0]
        if (isinstance(key, (int, float)) and isinstance(v, (int, float)) and float(v) == float(key)) or \
                to_str(v).lower() == to_str(key).lower():
            return row[col - 1] if 0 < col <= len(row) else REF
    if not exact:
        best = None
        for row in rows:
            try:
                if to_num(row[0]) <= to_num(key):
                    best = row
            except FormulaError:
                pass
        if best:
            return best[col - 1]
    raise FormulaError(NA)


def _sumif(rng, crit, srng=None):
    f = _crit(crit)
    vals = rng.values()
    svals = srng.values() if isinstance(srng, Range) else vals
    return sum(to_num(s) for v, s in zip(vals, svals) if f(v) and isinstance(s, (int, float)))


def _text(v, fmt):
    x = to_num(v)
    fmt = to_str(fmt)
    dec = len(fmt.split(".")[1].rstrip("%")) if "." in fmt else 0
    s = f"{x * (100 if '%' in fmt else 1):,.{dec}f}".replace(",", " ")
    return s + ("%" if "%" in fmt else "")


FUNCS: dict[str, Callable] = {
    "SUM": lambda *a: sum(_nums(a)),
    "AVERAGE": lambda *a: (lambda n: sum(n) / len(n) if n else (_ for _ in ()).throw(FormulaError(DIV0)))(_nums(a)),
    "MIN": lambda *a: min(_nums(a) or [0]),
    "MAX": lambda *a: max(_nums(a) or [0]),
    "COUNT": lambda *a: len([v for v in _flat(a) if isinstance(v, (int, float)) and not isinstance(v, bool)]),
    "COUNTA": lambda *a: len([v for v in _flat(a) if v not in (None, "")]),
    "COUNTBLANK": lambda *a: len([v for v in _flat(a) if v in (None, "")]),
    "PRODUCT": lambda *a: math.prod(_nums(a)),
    "MEDIAN": lambda *a: (lambda n: (n[len(n) // 2] if len(n) % 2 else (n[len(n) // 2 - 1] + n[len(n) // 2]) / 2) if n else 0)(sorted(_nums(a))),
    "ABS": lambda x: abs(to_num(x)),
    "SQRT": lambda x: math.sqrt(to_num(x)),
    "POWER": lambda x, y: to_num(x) ** to_num(y),
    "MOD": lambda x, y: to_num(x) % to_num(y),
    "INT": lambda x: math.floor(to_num(x)),
    "ROUND": lambda x, n=0: _round(x, n, "half"),
    "ROUNDUP": lambda x, n=0: _round(x, n, "up"),
    "ROUNDDOWN": lambda x, n=0: _round(x, n, "down"),
    "AND": lambda *a: all(to_bool(v) for v in _flat(a)),
    "OR": lambda *a: any(to_bool(v) for v in _flat(a)),
    "NOT": lambda x: not to_bool(x),
    "CONCATENATE": lambda *a: "".join(to_str(v) for v in _flat(a)),
    "CONCAT": lambda *a: "".join(to_str(v) for v in _flat(a)),
    "TEXTJOIN": lambda sep, skip, *a: to_str(sep).join(to_str(v) for v in _flat(a) if not (to_bool(skip) and v in (None, ""))),
    "LEN": lambda s: len(to_str(s)),
    "UPPER": lambda s: to_str(s).upper(),
    "LOWER": lambda s: to_str(s).lower(),
    "PROPER": lambda s: to_str(s).title(),
    "TRIM": lambda s: " ".join(to_str(s).split()),
    "LEFT": lambda s, n=1: to_str(s)[: int(to_num(n))],
    "RIGHT": lambda s, n=1: to_str(s)[-int(to_num(n)):] if int(to_num(n)) else "",
    "MID": lambda s, start, n: to_str(s)[int(to_num(start)) - 1: int(to_num(start)) - 1 + int(to_num(n))],
    "SUBSTITUTE": lambda s, a, b: to_str(s).replace(to_str(a), to_str(b)),
    "TODAY": lambda: _dt.date.today().strftime("%d.%m.%Y"),
    "NOW": lambda: _dt.datetime.now().strftime("%d.%m.%Y %H:%M"),
    "SUMIF": _sumif,
    "COUNTIF": lambda rng, crit: len([v for v in rng.values() if _crit(crit)(v)]),
    "AVERAGEIF": lambda rng, crit, s=None: (lambda f, vals, sv: (lambda n: sum(n) / len(n) if n else 0)(
        [to_num(b) for a, b in zip(vals, sv) if f(a)]))(_crit(crit), rng.values(), (s or rng).values()),
    "VLOOKUP": _vlookup,
    "TEXT": _text,
    "VALUE": lambda s: to_num(s),
    "PI": lambda: math.pi,
}

RU = {
    "СУММ": "SUM", "СРЗНАЧ": "AVERAGE", "МИН": "MIN", "МАКС": "MAX", "СЧЁТ": "COUNT", "СЧЕТ": "COUNT",
    "СЧЁТЗ": "COUNTA", "СЧЕТЗ": "COUNTA", "СЧИТАТЬПУСТОТЫ": "COUNTBLANK", "ПРОИЗВЕД": "PRODUCT", "МЕДИАНА": "MEDIAN",
    "ABS": "ABS", "КОРЕНЬ": "SQRT", "СТЕПЕНЬ": "POWER", "ОСТАТ": "MOD", "ЦЕЛОЕ": "INT", "ОКРУГЛ": "ROUND",
    "ОКРУГЛВВЕРХ": "ROUNDUP", "ОКРУГЛВНИЗ": "ROUNDDOWN", "И": "AND", "ИЛИ": "OR", "НЕ": "NOT", "ЕСЛИ": "IF",
    "ЕСЛИОШИБКА": "IFERROR", "СЦЕПИТЬ": "CONCATENATE", "СЦЕП": "CONCAT", "ОБЪЕДИНИТЬ": "TEXTJOIN", "ДЛСТР": "LEN",
    "ПРОПИСН": "UPPER", "СТРОЧН": "LOWER", "ПРОПНАЧ": "PROPER", "СЖПРОБЕЛЫ": "TRIM", "ЛЕВСИМВ": "LEFT",
    "ПРАВСИМВ": "RIGHT", "ПСТР": "MID", "ПОДСТАВИТЬ": "SUBSTITUTE", "СЕГОДНЯ": "TODAY", "ТДАТА": "NOW",
    "СУММЕСЛИ": "SUMIF", "СЧЁТЕСЛИ": "COUNTIF", "СЧЕТЕСЛИ": "COUNTIF", "СРЗНАЧЕСЛИ": "AVERAGEIF", "ВПР": "VLOOKUP",
    "ТЕКСТ": "TEXT", "ЗНАЧЕН": "VALUE", "ПИ": "PI",
}


class Evaluator:
    """getter(sheet, r, c) -> значение ячейки (уже вычисленное)."""

    def __init__(self, getter: Callable[[str | None, int, int], Any], sheet: str | None):
        self.get, self.sheet = getter, sheet

    def evaluate(self, formula: str) -> Any:
        try:
            self.toks = tokenize(formula.lstrip("="))
            self.i = 0
            if not self.toks:
                return ""
            v = self.expr()
            if self.i < len(self.toks):
                raise FormulaError(ERR)
            if isinstance(v, Range):
                vals = v.values()
                v = vals[0] if vals else ""
            if isinstance(v, float) and (math.isinf(v) or math.isnan(v)):
                return ERR
            return v
        except FormulaError as e:
            return e.code
        except ZeroDivisionError:
            return DIV0
        except RecursionError:
            return "#ЦИКЛ!"
        except (TypeError, ValueError, IndexError):
            return "#ЗНАЧ!"

    # ---- разбор
    def peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else (None, None)

    def take(self, val=None):
        t = self.peek()
        if val is not None and t[1] != val:
            raise FormulaError(ERR)
        self.i += 1
        return t

    def expr(self):
        left = self.concat()
        while self.peek()[1] in ("=", "<>", "<", ">", "<=", ">="):
            op = self.take()[1]
            right = self.concat()
            left = self.compare(left, right, op)
        return left

    @staticmethod
    def compare(a, b, op):
        if isinstance(a, Range):
            a = (a.values() or [""])[0]
        if isinstance(b, Range):
            b = (b.values() or [""])[0]
        if isinstance(a, (int, float)) and isinstance(b, (int, float)):
            x, y = float(a), float(b)
        else:
            x, y = to_str(a).lower(), to_str(b).lower()
        return {"=": x == y, "<>": x != y, "<": x < y, ">": x > y, "<=": x <= y, ">=": x >= y}[op]

    def concat(self):
        left = self.additive()
        while self.peek()[1] == "&":
            self.take()
            left = to_str(left) + to_str(self.additive())
        return left

    def additive(self):
        left = self.term()
        while self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            r = self.term()
            left = to_num(left) + to_num(r) if op == "+" else to_num(left) - to_num(r)
        return left

    def term(self):
        left = self.power()
        while self.peek()[1] in ("*", "/"):
            op = self.take()[1]
            r = self.power()
            if op == "*":
                left = to_num(left) * to_num(r)
            else:
                d = to_num(r)
                if d == 0:
                    raise FormulaError(DIV0)
                left = to_num(left) / d
        return left

    def power(self):
        left = self.unary()
        while self.peek()[1] == "^":
            self.take()
            left = to_num(left) ** to_num(self.unary())
        return left

    def unary(self):
        if self.peek()[1] == "-":
            self.take()
            return -to_num(self.unary())
        if self.peek()[1] == "+":
            self.take()
            return to_num(self.unary())
        v = self.primary()
        while self.peek()[1] == "%":
            self.take()
            v = to_num(v) / 100
        return v

    def primary(self):
        kind, val = self.peek()
        if kind is None:
            raise FormulaError(ERR)
        if kind == "num":
            self.take()
            f = float(val.replace(",", "."))
            return int(f) if f.is_integer() and "." not in val and "," not in val and "e" not in val.lower() else f
        if kind == "str":
            self.take()
            return val[1:-1].replace('""', '"')
        if kind == "bool":
            self.take()
            return val.upper() in ("TRUE", "ИСТИНА")
        if kind == "ref":
            self.take()
            return self.ref(val)
        if kind == "func":
            self.take()
            return self.call(val)
        if val == "(":
            self.take()
            v = self.expr()
            self.take(")")
            return v
        raise FormulaError(ERR)

    def ref(self, text: str):
        sheet = self.sheet
        if "!" in text:
            sheet, text = text.rsplit("!", 1)
            sheet = sheet.strip("'")
        if ":" in text:
            a, b = text.split(":")
            r1, c1 = parse_ref(a)
            r2, c2 = parse_ref(b)
            return Range(sheet, r1, c1, r2, c2, self.get)
        r, c = parse_ref(text)
        v = self.get(sheet, r, c)
        return "" if v is None else v

    def call(self, name: str):
        fname = RU.get(name.upper(), name.upper())
        self.take("(")
        # ленивые функции
        if fname in ("IF", "IFERROR"):
            args_src = self._arg_spans()
            if fname == "IF":
                cond = self._eval_span(args_src[0])
                if isinstance(cond, str) and cond.startswith("#"):
                    return cond
                branch = 1 if to_bool(cond) else 2
                if branch < len(args_src):
                    return self._eval_span(args_src[branch])
                return False
            v = self._eval_span(args_src[0])
            if isinstance(v, str) and v.startswith("#"):
                return self._eval_span(args_src[1]) if len(args_src) > 1 else ""
            return v
        args = []
        if self.peek()[1] != ")":
            while True:
                if self.peek()[1] in (";", ","):
                    args.append(None)
                else:
                    args.append(self.expr())
                if self.peek()[1] in (";", ","):
                    self.take()
                    continue
                break
        self.take(")")
        fn = FUNCS.get(fname)
        if not fn:
            raise FormulaError(NAME)
        return fn(*args)

    def _arg_spans(self) -> list[tuple[int, int]]:
        spans, depth, start = [], 0, self.i
        while self.i < len(self.toks):
            k, v = self.toks[self.i]
            if v == "(":
                depth += 1
            elif v == ")":
                if depth == 0:
                    spans.append((start, self.i))
                    self.i += 1
                    return spans
                depth -= 1
            elif v in (";", ",") and depth == 0:
                spans.append((start, self.i))
                start = self.i + 1
            self.i += 1
        raise FormulaError(ERR)

    def _eval_span(self, span):
        sub = Evaluator(self.get, self.sheet)
        sub.toks = self.toks[span[0]:span[1]]
        sub.i = 0
        if not sub.toks:
            return ""
        try:
            v = sub.expr()
        except FormulaError as e:
            return e.code
        except ZeroDivisionError:
            return DIV0
        if isinstance(v, Range):
            vals = v.values()
            v = vals[0] if vals else ""
        return v


def shift_formula(formula: str, drow: int, dcol: int) -> str:
    """Сдвигает относительные ссылки (как при протягивании)."""
    def rep(m):
        cabs, col, rabs, row = m.group(1), m.group(2), m.group(3), m.group(4)
        if not cabs:
            col = idx_to_col(max(0, col_to_idx(col) + dcol))
        if not rabs:
            row = str(max(1, int(row) + drow))
        return f"{cabs}{col}{rabs}{row}"
    out, last = [], 0
    for m in re.finditer(r'"(?:[^"]|"")*"', formula):
        out.append(re.sub(r"(\$?)([A-Za-z]{1,3})(\$?)(\d+)(?![\w(])", rep, formula[last:m.start()]))
        out.append(m.group(0))
        last = m.end()
    out.append(re.sub(r"(\$?)([A-Za-z]{1,3})(\$?)(\d+)(?![\w(])", rep, formula[last:]))
    return "".join(out)

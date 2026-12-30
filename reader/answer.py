"""Turn a model reply into a number, and decide whether that number may be released."""
import ast
import math
import operator
import re

FORMULA_PROMPT = """You answer questions about company annual reports using only the pages given.
Write the calculation, do not do the arithmetic yourself.
Reply with exactly one line:
FORMULA: <arithmetic using + - * / ( ) and numbers copied from the pages>
Copy each number exactly as printed, without $ or commas. If the question asks for a percentage, a growth \
rate or a share, give it as a fraction, for example (120 - 100) / 100.
If the pages do not contain the numbers needed, reply: FORMULA: NONE"""

DIRECT_PROMPT = """You answer questions about company annual reports.
Reply with exactly one line:
ANSWER: <one number>
Use no units or commas. If the question asks for a percentage, a growth rate or a share, give it as a \
fraction, for example 0.2 for 20%."""

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
       ast.USub: operator.neg, ast.UAdd: operator.pos}
NUMBER = re.compile(r"\d[\d,]*\.?\d*|\.\d+")
FREE_CONSTANTS = {1.0, 2.0, 3.0, 4.0, 5.0, 12.0, 100.0, 1000.0, 1000000.0}  # averages, months, unit changes


def calculate(formula: str) -> float | None:
    """Work out plain arithmetic. Anything else (names, calls, powers) is refused."""
    def walk(n):
        if isinstance(n, ast.Expression):
            return walk(n.body)
        if isinstance(n, ast.Constant) and type(n.value) in (int, float):
            return float(n.value)
        if isinstance(n, ast.BinOp) and type(n.op) in OPS:
            return OPS[type(n.op)](walk(n.left), walk(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in OPS:
            return OPS[type(n.op)](walk(n.operand))
        raise ValueError("not plain arithmetic")
    try:
        value = walk(ast.parse(clean(formula), mode="eval"))
        return value if math.isfinite(value) else None
    except (ValueError, SyntaxError, ZeroDivisionError, OverflowError, RecursionError, MemoryError):
        return None


def clean(text: str) -> str:
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.replace("$", "").replace("`", ""))
    text = re.sub(r"(\d+(?:\.\d+)?)\s*%", r"(\1/100)", text)
    text = re.sub(r"(?<![\d.])0+(?=\d)", "", text)  # Python refuses 007
    return text.split("=")[0].strip()


def parse(reply: str, label: str) -> str | None:
    found = re.findall(rf"{label}:\s*(.+)", reply or "")
    if not found or found[-1].strip().upper().startswith("NONE"):
        return None
    return found[-1].strip().strip("<>").strip()


def read_number(reply: str) -> float | None:
    """The one number in a direct answer. Lenient about the wording, so a reply is not failed for its format."""
    labelled = parse(reply, "ANSWER")
    if labelled and (value := calculate(labelled)) is not None:
        return value
    if labelled is None and re.search(r"ANSWER:\W*NONE", reply or "", re.I):
        return None
    found = re.findall(r"[-+]?\$?\d[\d,]*(?:\.\d+)?\s*%?", labelled or reply or "")
    return calculate(found[0 if labelled else -1]) if found else None


def numbers_in(text: str) -> set[float]:
    out = set()
    for m in NUMBER.findall(text):
        try:
            out.add(float(m.replace(",", "")))
        except ValueError:
            pass
    return out


def untraced(formula: str, pages: list[str]) -> list[float]:
    """Numbers the formula uses that are not printed on any page it was given."""
    printed = set().union(*(numbers_in(p) for p in pages)) if pages else set()
    return sorted(n for n in numbers_in(clean(formula)) if n not in printed and n not in FREE_CONSTANTS)


def decide(reply: str, pages: list[str]) -> dict:
    """The release rule: a formula that parses, and whose every number can be pointed at on a page."""
    formula = parse(reply, "FORMULA")
    if formula is None:
        return dict(formula=None, value=None, released=False, reason="model found no answer")
    value = calculate(formula)
    if value is None:
        return dict(formula=formula, value=None, released=False, reason="formula could not be calculated")
    if not numbers_in(formula) - FREE_CONSTANTS:
        return dict(formula=formula, value=value, released=False, reason="no figure from the page was used")
    missing = untraced(formula, pages)
    if missing:
        return dict(formula=formula, value=value, released=False,
                    reason="not on the page: " + ", ".join(f"{m:g}" for m in missing))
    return dict(formula=formula, value=value, released=True, reason="every number traced")


def is_correct(value: float | None, gold: float, tolerance: float = 0.01) -> bool:
    """Within 1% of the reference. 12.5 and 0.125 count as the same percentage; a sign error is wrong."""
    if value is None:
        return False
    if gold == 0:
        return abs(value) < 1e-6
    return any(abs(value * s - gold) <= tolerance * abs(gold) for s in (1, 100, 0.01))

"""Indian currency / weight formatting helpers."""
from decimal import Decimal


def indian_group(int_str: str) -> str:
    """1254000 -> 12,54,000"""
    if len(int_str) <= 3:
        return int_str
    head, tail = int_str[:-3], int_str[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts) + "," + tail


def inr(value, decimals=0, symbol=True) -> str:
    """Format a number the Indian way: ₹ 1,25,40,000"""
    try:
        v = Decimal(str(value or 0))
    except Exception:
        v = Decimal(0)
    neg = v < 0
    v = abs(v)
    s = f"{v:.{decimals}f}"
    whole, _, frac = s.partition(".")
    out = indian_group(whole) + (("." + frac) if decimals else "")
    out = ("-" if neg else "") + out
    return f"₹ {out}" if symbol else out


def wt(value) -> str:
    """Weights are shown to 3 decimals."""
    try:
        return f"{float(value or 0):,.3f}"
    except Exception:
        return "0.000"


_ONES = ("Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen "
         "Fourteen Fifteen Sixteen Seventeen Eighteen Nineteen").split()
_TENS = "Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()


def _two(n):
    if n < 20:
        return _ONES[n]
    return _TENS[n // 10 - 2] + ("" if n % 10 == 0 else " " + _ONES[n % 10])


def _three(n):
    s = ""
    if n >= 100:
        s += _ONES[n // 100] + " Hundred"
        n %= 100
        if n:
            s += " "
    if n:
        s += _two(n)
    return s


def amount_in_words(n) -> str:
    """Rupees in words using the lakh/crore system (for invoices)."""
    n = int(round(float(n or 0)))
    if n == 0:
        return "Zero Rupees Only"
    parts = []
    for div, name in ((10**7, "Crore"), (10**5, "Lakh"), (10**3, "Thousand")):
        if n >= div:
            parts.append(_three(n // div) + " " + name)
            n %= div
    if n:
        parts.append(_three(n))
    return " ".join(parts) + " Rupees Only"

"""Find figures (money, percentages, durations, dates, counts) and compare them.

A figure in a draft is supported only when a source holds the same value with
the same unit. This stops invented prices and results, but it cannot judge
claims that contain no figures.
"""

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

CURRENCIES = {
    "$": "USD",
    "us$": "USD",
    "usd": "USD",
    "dollar": "USD",
    "₦": "NGN",
    "n": "NGN",
    "ngn": "NGN",
    "naira": "NGN",
    "£": "GBP",
    "gbp": "GBP",
    "pound": "GBP",
    "€": "EUR",
    "eur": "EUR",
    "euro": "EUR",
}
SCALES = {
    "k": 10**3,
    "thousand": 10**3,
    "m": 10**6,
    "million": 10**6,
    "bn": 10**9,
    "billion": 10**9,
}
WORDS = {
    word: number
    for number, word in enumerate(
        "one two three four five six seven eight nine ten eleven twelve thirteen "
        "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split(),
        start=1,
    )
} | {"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "ninety": 90}
DURATIONS = {"hr": "hour", "wk": "week", "yr": "year"}
MONTHS = {
    name: number
    for number, name in enumerate(
        "jan feb mar apr may jun jul aug sep oct nov dec".split(), start=1
    )
}
# A leap year, so 29 February without a year is still a valid date.
NO_YEAR = 4

MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|"
    r"aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
)
DATE_PATTERNS = [
    re.compile(r"\b(?P<y>\d{4})-(?P<m>\d{1,2})-(?P<d>\d{1,2})\b"),
    re.compile(r"\b(?P<d>\d{1,2})/(?P<m>\d{1,2})/(?P<y>\d{4})\b"),
    re.compile(
        rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m>{MONTH})\b"
        r"(?:,?\s+(?P<y>\d{4})\b)?",
        re.I,
    ),
    re.compile(
        rf"\b(?P<m>{MONTH})\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\b"
        r"(?:,?\s+(?P<y>\d{4})\b)?",
        re.I,
    ),
]
IGNORED = re.compile(
    r"^[ \t]*(?:#+[ \t]*)?\d+[.)](?=\s)"  # list numbers
    r"|\b(?:phase|step|stage|part|section|option)\s+\d+\b"
    r"|\b24/7\b",
    re.I | re.M,
)

_NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|(?:" + "|".join(WORDS) + r")\b"
_SCALE = r"(?:k|m|bn)\b|\s?(?:thousand|million|billion)\b"
_PREFIX = r"(?:us\$|[$£€₦]|(?:usd|ngn|gbp|eur)\b|(?-i:N)(?=\d))\s?"
_UNIT = (
    r"\s?(?:%|per\s?cent\b)"
    r"|[\s-]?(?:(?:business|working|calendar)\s)?"
    r"(?:hours?|hrs?|days?|weeks?|wks?|months?|years?|yrs?)\b"
    r"|\s?(?:usd|ngn|gbp|eur|dollars?|naira|pounds?|euros?)\b"
)
BETWEEN = re.compile(r"\bbetween\s+(\S+)\s+and\s+", re.I)
QUANTITY = re.compile(
    rf"(?<![\w.])(?P<pre>{_PREFIX})?(?P<n1>{_NUMBER})(?P<s1>{_SCALE})?"
    rf"(?:\s?(?:-|–|—|\bto\b)\s?(?:{_PREFIX})?(?P<n2>{_NUMBER})(?P<s2>{_SCALE})?)?"
    rf"(?P<unit>{_UNIT})?(?![\w])",
    re.I,
)


@dataclass(frozen=True)
class Figure:
    value: Decimal | date
    unit: str
    text: str


def _unit(prefix: str | None, unit: str | None) -> str:
    if prefix:
        return f"money:{CURRENCIES[prefix.strip().lower()]}"
    if not unit:
        return "plain"
    unit = unit.strip(" -\n\t").lower()
    if unit == "%" or unit.startswith("per"):
        return "percent"
    word = unit.split()[-1]
    if word in CURRENCIES or word.rstrip("s") in CURRENCIES:
        return f"money:{CURRENCIES.get(word) or CURRENCIES[word.rstrip('s')]}"
    word = word.rstrip("s")
    return DURATIONS.get(word, word)


def _number(raw: str, scale: str | None) -> Decimal:
    word = WORDS.get(raw.lower())
    value = Decimal(word) if word else Decimal(raw.replace(",", ""))
    return value * SCALES[scale.strip().lower()] if scale else value


def _dates(text: str) -> tuple[list[Figure], str]:
    figures = []

    def take(match: re.Match) -> str:
        month = match["m"]
        month = int(month) if month.isdigit() else MONTHS[month[:3].lower()]
        try:
            value = date(int(match["y"] or NO_YEAR), month, int(match["d"]))
        except ValueError:
            return match[0]
        figures.append(Figure(value, "date", match[0]))
        return " | "

    for pattern in DATE_PATTERNS:
        text = pattern.sub(take, text)
    return figures, text


def extract_figures(text: str) -> list[Figure]:
    figures, text = _dates(IGNORED.sub(" | ", text or ""))
    text = BETWEEN.sub(r"\1 to ", text)
    for match in QUANTITY.finditer(text):
        unit = _unit(match["pre"], match["unit"])
        first, second = match["n1"], match["n2"]
        scale = match["s1"] or match["s2"]
        # "one clear process" is prose, "one week" is a figure.
        is_prose = unit == "plain" and not scale
        for raw, raw_scale in ((first, scale), (second, match["s2"])):
            if raw and not (is_prose and raw.lower() in WORDS):
                figures.append(Figure(_number(raw, raw_scale), unit, match[0].strip()))
    return figures


def unsupported_figures(
    draft: str, sources: list[str], confirmed: list[str]
) -> list[str]:
    known = set()
    for text in [*sources, *confirmed]:
        for figure in extract_figures(text):
            known.add((figure.value, figure.unit))
            if figure.unit == "date":
                known.add((figure.value.replace(year=NO_YEAR), "date"))
                known.add((Decimal(figure.value.year), "plain"))

    missing = [
        figure.text
        for figure in extract_figures(draft)
        if (figure.value, figure.unit) not in known
    ]
    return list(dict.fromkeys(missing))

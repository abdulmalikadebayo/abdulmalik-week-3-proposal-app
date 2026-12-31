"""Find figures (money, percentages, durations, dates, counts) and compare them.

A figure in a draft is supported only when a source holds the same value with the
same unit. This stops invented prices and results, but it has limits:
- It cannot judge claims without a figure, or vague ones such as "hundreds of".
- Counts are compared by number only, so "200 clients" matches "200 invoices".
- Counts of ten or less written as words, such as "two depots", are not checked.
"""

import re
from collections.abc import Callable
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
    "dozen": 12,
    "hundred": 100,
    "k": 10**3,
    "thousand": 10**3,
    "m": 10**6,
    "million": 10**6,
    "bn": 10**9,
    "billion": 10**9,
}
ONES = {
    word: number
    for number, word in enumerate(
        "one two three four five six seven eight nine ten eleven twelve thirteen "
        "fourteen fifteen sixteen seventeen eighteen nineteen".split(),
        start=1,
    )
}
TENS = {
    word: number * 10
    for number, word in enumerate(
        "twenty thirty forty fifty sixty seventy eighty ninety".split(), start=2
    )
}
WORDS = ONES | TENS
SMALL_COUNT = 10
UNIT_NAMES = {"hr": "hour", "wk": "week", "yr": "year", "min": "minute", "x": "times"}
MONTHS = {
    name: number
    for number, name in enumerate(
        "jan feb mar apr may jun jul aug sep oct nov dec".split(), start=1
    )
}
# A leap year, so 29 February without a year is still a valid date.
NO_YEAR = 4

_ANY_WORD = "|".join(WORDS)
# "may" and "march" are also verbs, so those two need their capital letter.
_MONTH = (
    r"(?:jan(?:uary)?|feb(?:ruary)?|(?-i:Mar(?:ch)?|MAR(?:CH)?|May|MAY)|apr(?:il)?|"
    r"june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|"
    r"dec(?:ember)?)"
)
_DURATION = (
    r"(?:minutes?|mins?|hours?|hrs?|days?|weeks?|wks?|months?|quarters?|years?|yrs?)"
)

IGNORED = re.compile(
    r"^[ \t]*(?:#+[ \t]*)?\d+[.)](?=\s)"  # list numbers
    rf"|\b(?:phase|step|stage|part|section|option)\s+\d{{1,2}}\b"
    rf"(?!\s*(?:[-–]\s*\d|%|per\s?cent\b|{_DURATION}\b)|[.,]\d)"
    r"|\b\d{1,2}\s+(?:phases?|steps?|stages?|parts?|sections?)\b"
    r"|\b(?:office|microsoft)\s365\b"
    r"|\b24/7\b",
    re.I | re.M,
)

# Rewrites that let one pattern read the many ways people write a figure.
REWRITES: list[tuple[re.Pattern, str | Callable[[re.Match], str]]] = [
    (re.compile(r"[\u00a0\u2009\u202f]"), " "),
    (re.compile(r"[\u2010\u2011]"), "-"),
    (re.compile(r"\bbetween\s+(\S+)\s+and\s+", re.I), r"\1 to "),
    # twenty-five -> 25
    (
        re.compile(rf"\b({'|'.join(TENS)})[\s-]({'|'.join(list(ONES)[:9])})\b", re.I),
        lambda m: str(TENS[m[1].lower()] + ONES[m[2].lower()]),
    ),
    # two and a half -> 2.5
    (
        re.compile(rf"\b(\d+|{_ANY_WORD})\s+and\s+a\s+half\b", re.I),
        lambda m: f"{WORDS.get(m[1].lower(), m[1])}.5",
    ),
    (re.compile(r"\b(?:a|one)\s+fortnight\b", re.I), "2 weeks"),
    (
        re.compile(rf"\b(within|in|under)\s+an?\s+({_DURATION})\b", re.I),
        r"\1 1 \2",
    ),
    # ₦2.5 m -> ₦2.5m
    (re.compile(r"([$£€₦]\s?\d[\d.,]*)\s(k|m|bn)\b", re.I), r"\1\2"),
    # 15-20 December -> 15 December to 20 December
    (
        re.compile(
            rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s?(?:-|–|to|and)\s?"
            rf"(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH})\b((?:,?\s+\d{{4}}\b)?)",
            re.I,
        ),
        r"\1 \3\4 to \2 \3\4",
    ),
]

DATE_PATTERNS = [
    re.compile(r"\b(?P<y>\d{4})-(?P<m>\d{1,2})-(?P<d>\d{1,2})\b"),
    re.compile(r"\b(?P<d>\d{1,2})/(?P<m>\d{1,2})/(?P<y>\d{4})\b"),
    re.compile(
        rf"\b(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m>{_MONTH})\b"
        r"(?:,?\s+(?P<y>\d{4})\b)?",
        re.I,
    ),
    re.compile(
        rf"\b(?P<m>{_MONTH})\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\b"
        r"(?:,?\s+(?P<y>\d{4})\b)?",
        re.I,
    ),
]
MONTH_ALONE = re.compile(
    rf"\b(?:by|in|of|before|until|from|since|during|early|mid|late)[\s-]({_MONTH})\b",
    re.I,
)
# Figures with their own shape: pattern, unit, and how to read the value.
SHAPES: list[tuple[re.Pattern, str, Callable[[re.Match], Decimal]]] = [
    (re.compile(r"\bQ([1-4])\b"), "quarter name", lambda m: Decimal(m[1])),
    (
        re.compile(r"\b(\d{1,2})(?:[:.](\d{2}))?\s?([ap])\.?m\b", re.I),
        "clock",
        lambda m: Decimal(
            (int(m[1]) % 12 + (12 if m[3].lower() == "p" else 0)) * 60 + int(m[2] or 0)
        ),
    ),
    (
        re.compile(r"\b(\d{1,3})(?:st|nd|rd|th)\b", re.I),
        "ordinal",
        lambda m: Decimal(m[1]),
    ),
    (
        re.compile(r"\b(?:by|in)\s+half\b|\bhalv(?:e|es|ed|ing)\b", re.I),
        "times",
        lambda m: Decimal("0.5"),
    ),
    (
        re.compile(
            r"\bdoubl(?:e|es|ed|ing)\b"
            r"(?![\s-](?:check|entry|entries|handling|booking|data)|-)",
            re.I,
        ),
        "times",
        lambda m: Decimal(2),
    ),
    (
        re.compile(r"\btripl(?:e|es|ed|ing)\b", re.I),
        "times",
        lambda m: Decimal(3),
    ),
]

_SCALE = r"(?:k|m|bn)\b|(?:\s?(?:dozen|hundred|thousand|million|billion)\b)+"
_NUMBER = (
    rf"\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?|\d+(?:\.\d+)?|(?:{_ANY_WORD})\b"
    r"|a(?=\s(?:dozen|hundred|thousand|million|billion)\b)"
)
_PREFIX = r"(?:us\$|[$£€₦]|(?:usd|ngn|gbp|eur)(?=[\s\d])|(?-i:N)(?=\d))\s?"
_UNIT = (
    r"\s?(?:%|per\s?cent\b)"
    rf"|[\s-]?(?:(?:business|working|calendar)\s)?{_DURATION}\b"
    r"|\s?(?:usd|ngn|gbp|eur|dollars?|naira|pounds?|euros?)\b"
    r"|(?:x|\stimes)\b"
)
QUANTITY = re.compile(
    rf"(?<![\w.])(?P<pre>{_PREFIX})?(?P<n1>{_NUMBER})(?P<s1>{_SCALE})?"
    rf"(?:\s?(?:-|–|—|\bto\b)\s?(?P<pre2>{_PREFIX})?"
    rf"(?P<n2>{_NUMBER})(?P<s2>{_SCALE})?)?"
    rf"(?P<unit>{_UNIT})?(?![\w])",
    re.I,
)


@dataclass(frozen=True)
class Figure:
    value: Decimal | date
    unit: str
    text: str
    # "two depots": too common in plain prose to question, but still good evidence.
    is_small_word: bool = False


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
    if word in ("x", "times"):
        return "times"
    word = word.rstrip("s")
    return UNIT_NAMES.get(word, word)


def _number(raw: str, scale: str | None) -> Decimal:
    raw = raw.lower()
    word = 1 if raw == "a" else WORDS.get(raw)
    value = Decimal(word) if word else Decimal(raw.replace(",", ""))
    for name in (scale or "").lower().split():
        value *= SCALES[name]
    return value


def _take_dates(text: str) -> tuple[list[Figure], str]:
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

    def take_month(match: re.Match) -> str:
        month = Decimal(MONTHS[match[1][:3].lower()])
        figures.append(Figure(month, "month name", match[0]))
        return " | "

    for pattern in DATE_PATTERNS:
        text = pattern.sub(take, text)
    return figures, MONTH_ALONE.sub(take_month, text)


def _take_shapes(text: str) -> tuple[list[Figure], str]:
    figures = []
    for pattern, unit, read in SHAPES:

        def take(match: re.Match, unit=unit, read=read) -> str:
            figures.append(Figure(read(match), unit, match[0]))
            return " | "

        text = pattern.sub(take, text)
    return figures, text


def extract_figures(text: str) -> list[Figure]:
    text = text or ""
    for pattern, replacement in REWRITES:
        text = pattern.sub(replacement, text)
    text = IGNORED.sub(" | ", text)
    dates, text = _take_dates(text)
    shapes, text = _take_shapes(text)
    figures = dates + shapes

    for match in QUANTITY.finditer(text):
        unit = _unit(match["pre"] or match["pre2"], match["unit"])
        first_scale = match["s1"]
        # "$5-8k" means 5k to 8k, but "$500 to $2k" does not mean 500k.
        if not first_scale and match["n2"] and not match["pre2"]:
            first_scale = match["s2"]
        for raw, scale in ((match["n1"], first_scale), (match["n2"], match["s2"])):
            if not raw:
                continue
            value = _number(raw, scale)
            is_small = unit == "plain" and raw.lower() in WORDS and value <= SMALL_COUNT
            figures.append(Figure(value, unit, match[0].strip(), is_small))
    return figures


def _known_figures(texts: list[str]) -> set[tuple]:
    known = set()
    for text in texts:
        for figure in extract_figures(text):
            known.add((figure.value, figure.unit))
            if figure.unit == "date":
                # A full date also supports "5 January", "January", "2027", "the 5th".
                known.add((figure.value.replace(year=NO_YEAR), "date"))
                known.add((Decimal(figure.value.month), "month name"))
                known.add((Decimal(figure.value.day), "ordinal"))
                known.add((Decimal(figure.value.year), "plain"))
    return known


def unsupported_figures(
    draft: str, sources: list[str], confirmed: list[str]
) -> list[str]:
    known = _known_figures([*sources, *confirmed])
    missing = [
        figure.text
        for figure in extract_figures(draft)
        if not figure.is_small_word and (figure.value, figure.unit) not in known
    ]
    return list(dict.fromkeys(missing))

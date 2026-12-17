"""TriNet two-panel Earnings Statement. All horizontal bands are page fractions."""

import re
from dataclasses import replace
from datetime import datetime

from app.core.models import ControlTotal, PayItem, Paystub
from app.ingestors.base import AbstractIngestor, Line, Statement, StatementError

_DATE = r"\d{1,2}/\d{1,2}/\d{4}"
_AMOUNT = re.compile(r"(-?)(?:\$)?(\d{1,12}|\d{1,3}(?:,\d{3}){1,3})\.(\d\d)")
_SECTIONS = {
    "current hours and earnings": "Earnings",
    "ytd hours and earnings": "YTD earnings",
    "taxes and deductions": "Taxes",
    "company-paid benefits": "Employer",
    "direct deposit": "Direct deposit",
    "time off": "",
    "tax withholding": "",
}
_HEADERS = {
    "taxes": "Taxes",
    "before-tax": "Before tax",
    "after-tax": "After tax",
    "taxable benefits": "Taxable benefits",
    "non-taxable benefits": "Non-taxable benefits",
}
_TOTALS = {
    "total taxes": "Taxes",
    "total before tax": "Before tax",
    "total after tax": "After tax",
    "total deductions": "Deductions",
    "net pay": "Net pay",
    "total taxable": "Taxable benefits",
    "total non-taxable": "Non-taxable benefits",
    "total benefits": "Employer",
}


def _date(text: str, label: str) -> str:
    matches = set(re.findall(label, text, re.I))
    if len(matches) == 1:
        try:
            return datetime.strptime(matches.pop(), "%m/%d/%Y").date().isoformat()
        except ValueError:
            pass
    raise StatementError(
        "Check the check date and pay period. Select one complete paycheck."
    )


def _money(word: str, line: Line) -> int:
    match = _AMOUNT.fullmatch(word.replace("−", "-"))
    if not match:
        raise StatementError(
            f"{line.locator}: Check the amount and column alignment. Use the original text PDF."
        )
    sign, dollars, cents = match.groups()
    return int(sign + dollars.replace(",", "") + cents)


def _value(
    line: Line, target: float, column: str, tolerance: float = 0.034
) -> int | None:
    words = [
        w
        for w, x in line.words
        if abs(x / line.width - target) <= tolerance and w != "$"
    ]
    if not words:
        return None
    # Some PDFs emit separate text runs at punctuation. Never concatenate
    # independent numbers, or pick the closest of two competing amounts.
    if len(words) > 1:
        joined = "".join(words)
        if not _AMOUNT.fullmatch(joined) or not all(
            a.endswith((".", ",")) or b.startswith((".", ",")) or a == "-"
            for a, b in zip(words, words[1:])
        ):
            count = sum(bool(_AMOUNT.fullmatch(w)) for w in words)
            raise StatementError(
                f"{line.locator}: Ambiguous amount column in {column} "
                f"({len(words)} words, {count} complete amounts). "
                "Check for overlapping rows or split amounts in the original PDF."
            )
        return _money(joined, line)
    return _money(words[0], line)


def _key(text: str) -> str:
    return " ".join(text.casefold().replace("–", "-").replace("‑", "-").split())


# Phone numbers in the contact block are sometimes dotted or split across
# text runs. Remove only the matched phone, never the rest of the line.
_PHONE = re.compile(
    r"(?<![\d.,$])(?:\+?1[\s.-]+)?(?:\(\d{3}\)\s*|\d{3}[\s.-]+)"
    r"(?:\d{3}[\s.-]+\d{4}|trinet\d)(?!\d|\.\d)"
)
_ACTIVITY = re.compile(
    r"\b(?:total|net pay|gross pay|checking|savings|account type|direct deposit|"
    r"deductions?|withholding|earnings|taxes|bonus|fees?|adjustments?|reimbursement)\b"
)
_MONEY = re.compile(r"[$]|\busd\b|\d\s*[.,]\s*\d|(?:^|\s)[+-]?\.\d")


def _check_tail(line: Line, terminal: Line, section: str) -> None:
    """Allow contact text only after a completed table. Keep errors value-free."""
    key = _key(line.text)
    if key in {"trinet", "trinet®"} or re.fullmatch(r"page \d+( of \d+)?", key):
        return
    remaining, phones = _PHONE.subn(" ", key)
    separated = bool(
        line.centers_y
        and terminal.centers_y
        and min(line.centers_y) - max(terminal.centers_y) > 0.05 * line.width
    )
    if _MONEY.search(remaining) or (
        remaining.strip() and re.fullmatch(r"[\d\s()+-]+", remaining)
    ):
        reason = "Possible additional amount"
    elif key in _SECTIONS or _ACTIVITY.search(remaining):
        reason = "Possible additional payroll row"
    elif line.page != terminal.page or not (separated or phones):
        reason = "Text close to the table or on another page"
    else:
        return
    raise StatementError(
        f"{line.locator}: {reason} after {section}. Check the totals and footer in the original PDF."
    )


class _Panel:
    """Read one panel in isolation. Repeated table headers resume a section."""

    def __init__(self, right: bool) -> None:
        self.section = ""
        self.seen: set[str] = set()
        self.rows: list[PayItem] = []
        self.last_detail = False
        self.terminal: Line | None = None
        self.earnings_edge = 0.54
        self.current, self.ytd = (0.84, 0.973) if right else (0.28, 0.54)

    def read(self, line: Line) -> None:
        key = _key(line.text)
        if not key:
            return
        deposit_header = "account type" in key and "deposit amount" in key
        if self.terminal:
            # Employer benefits can be followed by leave and deposit tables.
            label = self.rows[-1].label
            if label != "Employer" or not (
                deposit_header or key in {"time off", "direct deposit"}
            ):
                _check_tail(line, self.terminal, label)
                return
        if key in {"trinet", "trinet®"}:
            return
        if deposit_header:
            self.terminal = None
            self.section = "Direct deposit"
            self.seen.add(self.section)
            self.ytd = line.words[-1][1] / line.width
            self.last_detail = False
            return
        if key in _SECTIONS:
            self.terminal = None
            self.section = _SECTIONS[key]
            self.seen.add(self.section)
            self.last_detail = False
            return
        if key == "deductions" or re.fullmatch(r"page \d+( of \d+)?", key):
            return
        if key.startswith("description ") and key.endswith("earnings"):
            self.earnings_edge = line.words[-1][1] / line.width
            return
        if "current" in key and ("year-to-date" in key or "year to date" in key):
            label = key.split("current")[0].strip().removesuffix(" deductions")
            if label not in _HEADERS:
                raise StatementError(
                    f"{line.locator}: Unsupported payroll section. Check the table headings."
                )
            self.terminal = None
            self.section = _HEADERS[label]
            self.seen.add(self.section)
            self.current = (
                next(x for w, x in line.words if "current" in w.lower()) / line.width
            )
            self.ytd = line.words[-1][1] / line.width
            self.last_detail = False
            return
        if not self.section:
            if key.startswith(
                (
                    "total benefits ",
                    "total taxable ",
                    "total non-taxable ",
                    "checking ",
                    "savings ",
                )
            ):
                raise StatementError(
                    f"{line.locator}: Check for missing payroll headings."
                )
            return
        section = self.section
        if section in ("Earnings", "YTD earnings"):
            amount = _value(line, self.earnings_edge, section, 0.045)
            label = re.split(
                r"\s+(?=[-+$]?\d+(?:[./]|$))",
                line.column(0, line.width * 0.42).text,
                maxsplit=1,
            )[0]
            if key.startswith(("gross pay ", "fed taxable gross ")):
                label = "Gross pay" if key.startswith("gross") else "Fed taxable gross"
                section = (
                    "YTD control" if section == "YTD earnings" else "Current control"
                )
            current, ytd = (
                (None, amount) if section.startswith("YTD") else (amount, None)
            )
        elif section == "Direct deposit":
            current, ytd = _value(line, self.ytd, "Direct deposit", 0.043), None
            # Never retain the account number or other free text in this panel.
            kind = key.split()[0]
            if kind == "total":
                section, label = "Summary", "Direct deposit"
            elif kind in ("checking", "savings"):
                label = kind.title()
            else:
                raise StatementError(
                    f"{line.locator}: Check the direct deposit account type and amount."
                )
        else:
            # Keep a long description that ends just inside the current
            # amount band. Only leading alphabetic words can extend a label.
            label_words = []
            for word, edge in line.words:
                pos = edge / line.width
                if pos >= self.current - 0.085 and (
                    pos > self.current or not re.fullmatch(r"[A-Za-z&/()-]+", word)
                ):
                    break
                label_words.append(word)
            label = " ".join(label_words)
            offset = len(label_words)
            values = replace(
                line,
                text=" ".join(w for w, _ in line.words[offset:]),
                words=line.words[offset:],
                left_edges=line.left_edges[offset:],
                centers_y=line.centers_y[offset:],
            )
            current = _value(values, self.current, f"{section} / current")
            ytd = _value(values, self.ytd, f"{section} / YTD")
            name = _key(label)
            if name.startswith(("total before", "total after")):
                name = name.removesuffix(" deductions")
            if name in _TOTALS:
                section, label = "Summary", _TOTALS[name]
            elif name.startswith("total") or section == "Employer":
                raise StatementError(
                    f"{line.locator}: Check tax, deduction or employer benefit headings and totals."
                )
            # Only the middle plan-year column may contain another amount.
            for word, x in values.words:
                pos = x / line.width
                if word == "$" or pos < self.current - 0.085:
                    continue
                if min(abs(pos - self.current), abs(pos - self.ytd)) > 0.034:
                    if (
                        self.section == "Before tax"
                        and 0.34 < pos < 0.41
                        and _AMOUNT.fullmatch(word)
                    ):
                        continue
                    raise StatementError(
                        f"{line.locator}: Check current, plan-year and YTD columns."
                    )
        if current is None and ytd is None:
            if (
                section != "Direct deposit"
                and self.last_detail
                and re.fullmatch(r"[A-Za-z &/()-]+", line.text)
            ):
                last = self.rows[-1]
                self.rows[-1] = replace(last, label=last.label + " " + line.text)
                return
            raise StatementError(
                f"{line.locator}: Missing payroll amount. Check for a cut-off row."
            )
        if not label:
            raise StatementError(
                f"{line.locator}: Check for a missing payroll description."
            )
        if section == "Summary" and label in {"Net pay", "Direct deposit", "Employer"}:
            self.terminal = line
        self.last_detail = section == self.section
        self.rows.append(PayItem(section, label, current, ytd, line.locator))


def _starred_ytd(items: list[PayItem], summaries: dict[str, PayItem]) -> int:
    """Recognize the supplemental layout without reclassifying printed rows."""
    employer = summaries.get("Employer")
    taxable = summaries.get("Taxable benefits")
    if not employer or employer.current != 0 or (taxable and taxable.ytd != 0):
        return 0
    # Only prior-period, explicitly marked life/disability benefits qualify.
    # No inference from the size of the mismatch or another paycheck.
    marked = [
        i for i in items if i.section == "Non-taxable benefits" and "*" in i.label
    ]
    labels = [_key(i.label).replace(" *", "*") for i in marked]
    if (
        len(labels) != len(set(labels))
        or not set(labels) <= {"basic life*", "ltd*"}
        or any(i.current not in (None, 0) or not i.ytd or i.ytd < 0 for i in marked)
    ):
        return 0
    return sum(i.ytd or 0 for i in marked)


def _validate(
    items: list[PayItem], seen: set[str], headline: int
) -> tuple[ControlTotal, ...]:
    summaries: dict[str, PayItem] = {}
    for row in items:
        if row.section == "Summary":
            if (
                row.label in summaries
                or row.current is None
                or (row.label != "Direct deposit" and row.ytd is None)
            ):
                raise StatementError(
                    f"{row.locator}: Check for duplicate or incomplete {row.label} totals."
                )
            summaries[row.label] = row
    required = {"Gross pay", "Taxes", "Deductions", "Net pay"}
    sections = {
        "Taxes",
        "Before tax",
        "After tax",
        "Taxable benefits",
        "Non-taxable benefits",
        "Direct deposit",
    }
    required |= sections & seen
    if seen & {"Employer", "Taxable benefits", "Non-taxable benefits"}:
        required.add("Employer")
    if missing := required - summaries.keys():
        raise StatementError(
            "Check for missing totals or pages: " + ", ".join(sorted(missing)) + "."
        )
    checks = []
    for col in ("current", "ytd"):

        def value(item: PayItem) -> int:
            return (item.current if col == "current" else item.ytd) or 0

        def total(name: str) -> int:
            return value(summaries[name]) if name in summaries else 0

        def check(name: str, actual: int, note: str = "") -> None:
            checks.append(ControlTotal(f"{name} ({col})", total(name), actual, note))

        check("Gross pay", sum(value(i) for i in items if i.section == "Earnings"))
        for section in sorted(sections - {"Direct deposit"}):
            if section in summaries or section in seen:
                check(section, sum(value(i) for i in items if i.section == section))
        check("Deductions", total("Before tax") + total("After tax"))
        if "Fed taxable gross" in summaries:
            federal = (
                total("Gross pay") - total("Before tax") + total("Taxable benefits")
            )
            note = ""
            if col == "ytd" and federal != total("Fed taxable gross"):
                adjustment = _starred_ytd(items, summaries)
                if adjustment:
                    federal += adjustment
                    note = "Includes starred YTD benefits"
            check("Fed taxable gross", federal, note)
        check("Net pay", total("Gross pay") - total("Taxes") - total("Deductions"))
        if "Employer" in summaries:
            check("Employer", total("Taxable benefits") + total("Non-taxable benefits"))
        if col == "current":
            checks.append(ControlTotal("Headline net", headline, total("Net pay")))
            if "Direct deposit" in summaries:
                deposits = [i.current for i in items if i.section == "Direct deposit"]
                if not deposits or any(v is None or v <= 0 for v in deposits):
                    raise StatementError(
                        "Check for missing or invalid direct deposit allocations."
                    )
                check("Direct deposit", sum(v for v in deposits if v is not None))
                checks.append(
                    ControlTotal(
                        "Deposited net", total("Net pay"), total("Direct deposit")
                    )
                )
    return tuple(checks)


class TriNet(AbstractIngestor):
    version = "4"
    required_controls = frozenset(
        {
            "Taxes (current)",
            "Taxes (ytd)",
            "Deductions (current)",
            "Deductions (ytd)",
            "Headline net",
            "Gross pay (current)",
            "Gross pay (ytd)",
            "Net pay (current)",
            "Net pay (ytd)",
        }
    )

    @staticmethod
    def institution() -> str:
        return "TriNet"

    @staticmethod
    def account_type() -> str:
        return "payroll"

    @staticmethod
    def display_name() -> str:
        return "TriNet earnings statement"

    @staticmethod
    def signature(text: str) -> bool:
        key = _key(text)
        return (
            "earnings statement" in key
            and "current hours and earnings" in key
            and ("ytd hours and earnings" in key or "taxes and deductions" in key)
        )

    def extract(self, lines: tuple[Line, ...]) -> Statement:
        text = " ".join(line.text for line in lines)
        pay_date = _date(text, rf"Check\s+Date\s*:?\s*({_DATE})")
        period = rf"Pay\s+Period\s*:?\s*"
        start = _date(text, period + rf"({_DATE})")
        end = _date(text, period + rf"{_DATE}\s*[-–—]\s*({_DATE})")
        if start > end:
            raise StatementError("Check the pay period. Its end precedes its start.")
        left, right = _Panel(False), _Panel(True)
        headlines: set[int] = set()
        for page in sorted({l.page for l in lines}):
            rows = [l for l in lines if l.page == page]
            # Ignore variable identity blocks above the first panel on each page.
            active = not any("earnings statement" in _key(l.text) for l in rows)
            headline_parts: list[str] = []
            for line in rows:
                a = line.column(0, 0.557 * line.width)
                b = line.column(0.557 * line.width, line.width)
                if not active:
                    if _key(a.text) not in _SECTIONS and _key(b.text) not in _SECTIONS:
                        headline_parts.extend(
                            w for w, x in b.words if x / line.width > 0.78
                        )
                        continue
                    active = True
                # A full-width footer can straddle the gutter. Inspect it
                # before column clipping drops a phone fragment or an amount.
                if (
                    left.terminal
                    and right.terminal
                    and right.rows[-1].label == "Direct deposit"
                ):
                    last = max(
                        (left.terminal, right.terminal),
                        key=lambda row: (row.page, row.number),
                    )
                    _check_tail(line, last, "net pay and direct deposit")
                    continue
                left.read(a)
                right.read(b)
            # Different font sizes can put USD and the larger amount on adjacent baselines.
            header = " ".join(headline_parts)
            if "USD" in header:
                amounts = [w for w in headline_parts if _AMOUNT.fullmatch(w)]
                if len(amounts) != 1:
                    raise StatementError(
                        "Check the USD net pay headline for ambiguous amounts."
                    )
                headlines.add(_money(amounts[0], rows[0]))
        if len(headlines) != 1:
            raise StatementError(
                "Check the USD net pay headline and select a single statement."
            )
        items = []
        controls: dict[str, dict[str, PayItem]] = {
            "Current control": {},
            "YTD control": {},
        }
        for item in left.rows + right.rows:
            if item.section in controls:
                group = controls[item.section]
                if item.label in group:
                    raise StatementError(
                        f"{item.locator}: Duplicate earnings total. Select one statement."
                    )
                group[item.label] = item
            elif item.section == "YTD earnings":
                items.append(replace(item, section="Earnings"))
            else:
                items.append(item)
        now, year = controls.values()
        if now.keys() != year.keys() or "Gross pay" not in now:
            raise StatementError("Check current and YTD earnings totals on all pages.")
        for name, row in now.items():
            items.append(
                PayItem(
                    "Summary",
                    name,
                    row.current,
                    year[name].ytd,
                    row.locator + " / " + year[name].locator,
                )
            )
        totals = _validate(items, left.seen | right.seen, headlines.pop())
        return Statement(start, end, (), totals, Paystub(pay_date, tuple(items)))

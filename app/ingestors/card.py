"""Shared validation for monthly card statements with MM/DD transaction dates."""

import re
from datetime import date, datetime
from decimal import Decimal

from app.core.models import ControlTotal
from app.ingestors.base import Line, RawTransaction, Statement, StatementError

MONEY = r"\$ ?(?:\d+|\d{1,3}(?:,\d{3})+)\.\d{2}"
DATE = r"(\d{2}/\d{2}/\d{4})"
_DATE_PREFIX = re.compile(r"^\S{1,2}/\S{1,2}(?:\s|$)")
# Labels used in the account and activity summaries and the corresponding tables.
_SECTIONS = {
    "purchases": "purchases",
    "purchases and other debits": "purchases",
    "payments and credits": "credits",
    "payments and other credits": "credits",
    "fees": "fees",
    "service charges": "fees",
    "fees charged": "fees",
    "interest": "interest",
    "interest charged": "interest",
}
_LABELS = {
    **_SECTIONS,
    # A values-bearing Discover summary line only. "Transactions" by itself
    # is a table heading and must never select a transaction section.
    "transactions": "purchases",
    "other debits": "other debits",
    "payments": "payments",
    "other credits": "other credits",
    "previous balance": "opening",
    "new balance": "closing",
    "balance transfers": "transfers",
    "cash advances": "advances",
    "advances": "advances",
}
_COMPACT_SECTIONS = {key.replace(" ", ""): value for key, value in _SECTIONS.items()}
_COMPACT_LABELS = {key.replace(" ", ""): key for key in _LABELS}
_FIELD_NAMES = "|".join(_COMPACT_LABELS)
_CONTROL = re.compile(
    rf"(?P<label>{_FIELD_NAMES})\s*[:=]?\s*(?P<sign>[+-]?)\s*"
    rf"(?P<amount>{MONEY})(?:\s*(?P<cr>CR))?(?=\s|$)",
    re.I,
)
_SUMMARY_FIELD = re.compile(rf"(?P<label>{_FIELD_NAMES})\b")


def cents(amount: str) -> int:
    value = int(Decimal(amount.replace(",", "").removeprefix("$").lstrip()) * 100)
    if value > 2**63 - 1:
        raise StatementError(
            "Amount exceeds the supported range. Check this statement."
        )
    return value


def period(lines: tuple[Line, ...], pattern: re.Pattern[str]) -> tuple[date, date]:
    periods = {m.groups() for line in lines for m in pattern.finditer(line.text)}
    if len(periods) == 1:
        left, right = periods.pop()
        try:
            start, end = (
                datetime.strptime(s, "%m/%d/%Y").date() for s in (left, right)
            )
            if 0 <= (end - start).days <= 31:
                return start, end
        except ValueError:
            pass
    raise StatementError(
        "Missing or invalid statement period. Select one complete monthly statement."
    )


def resolve(
    mmdd: str, start: date, end: date, line: Line, *, lookback_days: int = 0
) -> str:
    """Resolve a printed month/day in a bounded window without altering coverage."""
    earliest = date.fromordinal(max(1, start.toordinal() - lookback_days))
    month, day = map(int, mmdd.split("/"))
    valid_date = False
    for year in range(earliest.year, end.year + 1):
        try:
            candidate = date(year, month, day)
        except ValueError:
            continue
        valid_date = True
        if earliest <= candidate <= end:
            return candidate.isoformat()
    if not valid_date:
        raise StatementError(
            f"{line.locator} has an invalid calendar date. Check the month and day."
        )
    hint = "Check the statement period."
    if lookback_days:
        hint = (
            f"Purchases can be up to {lookback_days} days before opening "
            "and cannot be after closing."
        )
    raise StatementError(f"{line.locator} has an out-of-range date. {hint}")


def _label(text: str) -> str:
    return " ".join(re.sub(r"[&/]", " and ", text.lower()).split())


def _summary_text(text: str) -> str:
    # Word boundaries inside a PDF label vary with font spacing. Preserve
    # boundaries between numbers so two separate amounts can never become one.
    label = _label(text).replace("\u2212", "-")
    return re.sub(r"(?<=[a-z]) (?=[a-z])", "", label)


def _summary_rows(
    lines: tuple[Line, ...], left: float = 0, right: float = float("inf")
) -> tuple[Line, ...]:
    """Assemble rows inside one panel, retaining the original label's locator."""
    if not all(line.centers_y and line.left_edges for line in lines):
        return tuple(line.column(left, right) for line in lines)
    # A larger typeface can put an amount above the label's text line. Compare
    # vertical centers within a bounded band, never chaining through a sidebar.
    cells = sorted(
        (y, x, word, line.number)
        for line in lines
        for y, x, word in zip(line.centers_y, line.left_edges, line.words)
        if left <= x < right
    )
    rows: list[Line] = []
    start = 0
    while start < len(cells):
        end = start + 1
        while end < len(cells) and cells[end][0] - cells[start][0] <= 4:
            end += 1
        row = sorted(cells[start:end], key=lambda cell: cell[1])
        words = tuple(cell[2] for cell in row)
        rows.append(
            Line(
                1,
                row[0][3],
                " ".join(word for word, _ in words),
                words,
                tuple(cell[1] for cell in row),
                tuple(cell[0] for cell in row),
            )
        )
        start = end
    return tuple(rows)


def _amount_boundary(lines: tuple[Line, ...]) -> float:
    """Find the gutter after Discover's right-aligned charges and credits."""
    edges: dict[str, float] = {}
    for line in lines:
        if not line.left_edges or "$" not in line.text:
            continue
        match = _CONTROL.match(_summary_text(line.text))
        if not match or match["label"] not in (
            "purchases",
            "transactions",
            "paymentsandcredits",
        ):
            continue
        # Require a separate amount column. Inline text with two amounts of
        # similar width is insufficient evidence for cropping other rows.
        index = next(i for i, (word, _) in enumerate(line.words) if "$" in word)
        if not any(
            line.left_edges[i] - line.words[i - 1][1] >= 18 for i in range(1, index + 1)
        ):
            continue
        if line.words[index][0].endswith("$"):
            index += 1
        edges[_LABELS[_COMPACT_LABELS[match["label"]]]] = line.words[index][1]
    if len(edges) == 2 and max(edges.values()) - min(edges.values()) <= 3:
        return max(edges.values()) + 12
    return float("inf")


def _summary_column(lines: tuple[Line, ...]) -> tuple[float, float]:
    # Discover's right-hand payment panel can begin on a different baseline
    # from Previous Balance. Use the headings when the balance pair is absent.
    payment_left = _amount_boundary(lines)
    for line in lines:
        if line.page != 1:
            break
        words = [word.lower().rstrip(":") for word, _ in line.words]
        for index, left in enumerate(line.left_edges):
            if words[index] == "activitysummary" or words[index : index + 2] == [
                "activity",
                "summary",
            ]:
                return left - 6, float("inf")
            if (
                words[index] == "paymentinformation"
                or words[index : index + 2] == ["payment", "information"]
            ) and "accountsummary" in "".join(words[:index]):
                payment_left = min(payment_left, left - 6)
            if (
                words[0] in ("previous", "previousbalance")
                and words[index] in ("new", "newbalance")
                and any("$" in word for word in words[:index])
            ):
                return 0, min(payment_left, left - 6)
    return 0, payment_left


def _summary_error(
    line: Line, label: str, field: re.Match[str] | None, previous: str
) -> StatementError:
    # Use only known labels and structural information in the dialog.
    name = _COMPACT_LABELS[field["label"]] if field else "unknown label"
    if previous:
        name += f" after {previous}"
    if "$" not in label:
        detail = "The amount is missing from this row."
    elif label.count("$") > 1:
        detail = "Multiple amounts appear on this row."
    elif label.startswith(("$", "+", "-")):
        detail = "An amount appears without its label."
    elif not field:
        detail = "The label beside the amount was not recognized."
    else:
        detail = "The amount or its sign could not be read."
    return StatementError(
        f"{line.locator} has an unreadable summary field ({name}). "
        f"{detail} Check the account summary on page 1."
    )


def controls(
    lines: tuple[Line, ...], *, transactions_as_purchases: bool = False
) -> dict[str, int]:
    values: dict[str, int] = {}
    combined_debits = False
    previous = ""
    first = tuple(line for line in lines if line.page == 1)
    left, right = _summary_column(_summary_rows(first))
    for line in _summary_rows(first, left, right):
        text = line.text
        label = _summary_text(text)
        if label in ("transactions", "transactiondetails") or _DATE_PREFIX.match(text):
            break
        match = _CONTROL.fullmatch(label)
        if not match:
            field = _SUMMARY_FIELD.match(label)
            in_summary = bool(values) and "closing" not in values
            if (field and ("$" in label or in_summary)) or (
                "$" in label
                and (
                    in_summary
                    or re.search(
                        r"(?:charges?|fees?|adjustments?|activity|debits?)\s*[:+-]?\s*\$",
                        label,
                    )
                )
                and not label.startswith(("minimumpayment", "paymentdue", "rewards"))
            ):
                raise _summary_error(line, label, field, previous)
            continue
        previous = _COMPACT_LABELS[match["label"]]
        if previous == "transactions" and not transactions_as_purchases:
            raise StatementError(
                f"{line.locator} has an unsupported Transactions total. "
                "Check the purchase and credit labels."
            )
        key = _LABELS[previous]
        if match["label"] == "purchasesandotherdebits":
            combined_debits = True
        value = cents(match["amount"])
        if key in values:
            raise StatementError(
                "Repeated summary totals. Select a single complete monthly statement."
            )
        negative = match["sign"] == "-" or match["cr"]
        if key in ("credits", "payments", "other credits"):
            if match["sign"] == "+" and value:
                raise StatementError(
                    f"{line.locator} has a conflicting credit sign. Check the summary."
                )
            value = -value
        elif negative and key in ("opening", "closing"):
            value = -value
        elif negative and value:
            raise StatementError(
                f"{line.locator} has an unexpected summary sign. Check the printed total."
            )
        if key in ("advances", "transfers") and value:
            raise StatementError(
                "Advances and balance transfers are unsupported. Choose a standard card statement."
            )
        values[key] = value
    if "other debits" in values and "purchases" in values and not combined_debits:
        values["purchases"] += values.pop("other debits")
    if "payments" in values and "other credits" in values and "credits" not in values:
        values["credits"] = values.pop("payments") + values.pop("other credits")
    if (
        not {"purchases", "credits"} <= values.keys()
        or {"payments", "other credits", "other debits"} & values.keys()
    ):
        raise StatementError(
            "Missing or ambiguous purchase and credit totals. Select a complete statement with its summary."
        )
    if ("opening" in values) != ("closing" in values):
        raise StatementError(
            "Incomplete balance summary. Check the previous and new balances."
        )
    return values


_SUBTOTALS = {
    "totalthisperiod": None,
    "totalfeesforthisperiod": "fees",
    "totalinterestforthisperiod": "interest",
    **{"total" + label: section for label, section in _COMPACT_SECTIONS.items()},
}


def section_for(
    line: Line, current: str | None, expected: dict[str, int]
) -> str | None:
    if _DATE_PREFIX.match(line.text):
        return current
    label = re.sub(r"\s*(?:\(continued\)|continued|:)$", "", _label(line.text))
    compact = label.replace(" ", "")
    if "year-to-date" in label or compact.startswith("interestchargecalculation"):
        return None
    # A subtotal ends a section, but remaining money in the table still
    # needs a recognized heading and a dated row.
    if compact == "feesandinterestcharged":
        return "between"
    if current and compact.startswith("total"):
        subtotal = re.fullmatch(rf"([a-z]+)(-?{MONEY}(?:cr)?)?", compact)
        if not subtotal or subtotal[1] not in _SUBTOTALS:
            raise StatementError(
                f"{line.locator} has an unsupported activity total. Check the table."
            )
        key = _SUBTOTALS[subtotal[1]] or current
        if subtotal[2]:
            raw = subtotal[2]
            value = cents(raw.removeprefix("-").removesuffix("cr"))
            if raw.startswith("-") or raw.endswith("cr"):
                value = -value
            if value != expected.get(key, 0):
                raise StatementError(
                    f"{line.locator} does not match the summary. Check the section total."
                )
        return "between"
    heading = re.fullmatch(r"(?:trans\.?)?date(.+?)amount", compact)
    if heading:
        compact = re.sub(r"^purchases[a-z]*category$", "purchases", heading[1])
    if compact in ("advances", "cashadvances", "balancetransfers") or (
        current
        and label.endswith((" adjustments", " advances", " transfers", " activity"))
    ):
        raise StatementError(
            f"{line.locator} starts an unsupported transaction section. Check the statement layout."
        )
    return _COMPACT_SECTIONS.get(compact, current)


def candidate(line: Line, section: str | None) -> bool:
    # A broken date can defeat an anchored row regex. Treat a remaining
    # currency field or numeric date fragment in the table as suspect too.
    if section == "fees" and "$" in line.text and not _DATE_PREFIX.match(line.text):
        raise StatementError(
            f"{line.locator} has a fee without a readable date. Review the dated fee detail before importing."
        )
    if section == "between" and line.text.lower().startswith("total"):
        return False
    return bool(
        _DATE_PREFIX.match(line.text)
        or (section and ("$" in line.text or re.match(r"^\d{1,2}[-/]", line.text)))
    )


def check_row(line: Line, section: str | None, amount: int) -> str:
    if not section or section == "between" or (section == "credits") != (amount < 0):
        raise StatementError(
            f"{line.locator} has a missing or conflicting section. Check the transaction table."
        )
    return section


def reconcile(
    start: date, end: date, rows: list[RawTransaction], expected: dict[str, int]
) -> Statement:
    totals = []
    for name in ("purchases", "credits", "fees", "interest", "advances", "transfers"):
        actual = sum(row.amount_cents for row in rows if row.section == name)
        if name in expected:
            totals.append(ControlTotal(name, expected[name], actual))
        elif actual:
            raise StatementError(f"Missing {name} total. Check the statement summary.")
    if "closing" in expected:
        closing = expected["opening"] + sum(row.amount_cents for row in rows)
        totals.append(ControlTotal("closing balance", expected["closing"], closing))
    return Statement(start.isoformat(), end.isoformat(), tuple(rows), tuple(totals))

"""User-mapped USD checking exports. Read one snapshot and keep every record."""

import csv
import re
from dataclasses import dataclass
from datetime import date, datetime
from enum import Enum
from hashlib import sha256
from io import StringIO
from pathlib import Path

from app.ingestors.base import RawTransaction, Statement, StatementError

DATE_FORMATS = {
    "YYYY-MM-DD": "%Y-%m-%d",
    "MM/DD/YYYY": "%m/%d/%Y",
    "DD/MM/YYYY": "%d/%m/%Y",
}


class Convention(Enum):
    INFLOW = "Positive amounts are inflows"
    OUTFLOW = "Positive amounts are outflows"
    SPLIT = "Separate debit (outflow) and credit (inflow)"


@dataclass(frozen=True)
class CsvMapping:
    date: str
    description: str
    convention: Convention
    date_format: str = "YYYY-MM-DD"
    amount: str | None = None
    debit: str | None = None
    credit: str | None = None
    reference: str | None = None
    posted: str | None = None

    def validate(self, headers: tuple[str, ...]) -> None:
        if self.date_format not in DATE_FORMATS:
            raise StatementError("Choose a supported date format.")
        if self.convention == Convention.SPLIT:
            if self.amount is not None or not self.debit or not self.credit:
                raise StatementError("Choose both debit and credit columns.")
        elif self.convention in (Convention.INFLOW, Convention.OUTFLOW):
            if not self.amount or self.debit is not None or self.credit is not None:
                raise StatementError("Choose one signed amount column.")
        else:
            raise StatementError("Choose a sign convention.")
        fields = [self.date, self.description]
        fields.extend(
            f
            for f in (self.amount, self.debit, self.credit, self.reference, self.posted)
            if f is not None
        )
        if not set(fields) <= set(headers) or len(fields) != len(set(fields)):
            raise StatementError("Map each field to a different CSV column.")


@dataclass(frozen=True)
class Record:
    line: int
    values: tuple[str, ...]
    raw: str


@dataclass(frozen=True)
class CsvFile:
    filename: str
    digest: str
    headers: tuple[str, ...]
    records: tuple[Record, ...]


# csv.reader(strict=True) still permits a stray quote in an unquoted field.
_FIELD = r'(?:"(?:[^"]|"")*"|[^,"\r\n]*)'
_RECORD = re.compile(rf"{_FIELD}(?:,{_FIELD})*")


def read_csv(path: Path) -> CsvFile:
    try:
        data = path.read_bytes()
        text = data.decode("utf-8-sig")
    except (OSError, UnicodeDecodeError) as exc:
        raise StatementError("Choose a readable UTF-8 checking CSV.") from exc
    if "\0" in text:
        raise StatementError("Remove null characters or export as UTF-8 CSV.")
    stream = StringIO(text, newline="")
    reader = csv.reader(stream, strict=True)
    headers: tuple[str, ...] = ()
    records = []
    line = 1
    offset = 0
    try:
        for values in reader:
            end = stream.tell()
            raw = text[offset:end].rstrip("\r\n")
            if not _RECORD.fullmatch(raw):
                raise StatementError(f"Row {line}: check CSV quoting.")
            if line == 1:
                headers = tuple(value.strip() for value in values)
                if (
                    len(headers) < 3
                    or not all(headers)
                    or len(set(headers)) != len(headers)
                ):
                    raise StatementError(
                        "Use a comma-separated header with distinct, nonempty column names."
                    )
            elif len(values) != len(headers):
                raise StatementError(
                    f"Row {line}: column count does not match the header."
                )
            else:
                records.append(Record(line, tuple(values), raw))
            line = reader.line_num + 1
            offset = end
    except csv.Error as exc:
        raise StatementError(
            f"Row {line}: check CSV quoting and field lengths."
        ) from exc
    if not records:
        raise StatementError("Choose a CSV with a header and at least one transaction.")
    return CsvFile(path.name, sha256(data).hexdigest(), headers, tuple(records))


def _date(value: str, format_name: str) -> date:
    value = value.strip()
    try:
        if format_name == "YYYY-MM-DD":
            parsed = date.fromisoformat(value)
            if value != parsed.isoformat():
                raise ValueError
            return parsed
        return datetime.strptime(value, DATE_FORMATS[format_name]).date()
    except ValueError as exc:
        raise StatementError(f"Enter a valid {format_name} date.") from exc


def _cents(value: str) -> int:
    match = re.fullmatch(r"([+-]?)([0-9]{1,17})(?:\.([0-9]{1,2}))?", value.strip())
    if not match:
        raise StatementError("Use a USD amount with at most two decimal places.")
    sign, dollars, fraction = match.groups()
    cents = int(dollars) * 100 + int((fraction or "").ljust(2, "0"))
    if cents > 2**63 - 1:
        raise StatementError("Amount exceeds the supported range.")
    return -cents if sign == "-" else cents


def _amount(fields: dict[str, str], mapping: CsvMapping) -> int:
    if mapping.amount is not None:
        amount = _cents(fields[mapping.amount])
        return -amount if mapping.convention == Convention.INFLOW else amount
    assert mapping.debit and mapping.credit
    debit = _cents(fields[mapping.debit].strip() or "0")
    credit = _cents(fields[mapping.credit].strip() or "0")
    if debit < 0 or credit < 0 or bool(debit) == bool(credit):
        raise StatementError(
            "Enter one positive debit or credit. Leave the other blank or zero."
        )
    return debit - credit


def extract(source: CsvFile, mapping: CsvMapping, start: str, end: str) -> Statement:
    mapping.validate(source.headers)
    first, last = _date(start, "YYYY-MM-DD"), _date(end, "YYYY-MM-DD")
    if first > last:
        raise StatementError("Coverage must start on or before its end date.")
    rows = []
    for record in source.records:
        fields = dict(zip(source.headers, record.values, strict=True))
        locator = f"Row {record.line}"
        try:
            day = _date(fields[mapping.date], mapping.date_format)
            if not first <= day <= last:
                raise StatementError(
                    "Transaction date is outside the declared coverage."
                )
            description = fields[mapping.description]
            if not description.strip():
                raise StatementError("A description is required.")
            posted = fields[mapping.posted].strip() if mapping.posted else ""
            amount = _amount(fields, mapping)
            rows.append(
                RawTransaction(
                    date=day.isoformat(),
                    post_date=(
                        _date(posted, mapping.date_format).isoformat()
                        if posted
                        else None
                    ),
                    description=description,
                    amount_cents=amount,
                    raw_line=record.raw,
                    locator=locator,
                    section="checking CSV",
                    provider_reference=(
                        (fields[mapping.reference] or None)
                        if mapping.reference
                        else None
                    ),
                )
            )
        except StatementError as exc:
            raise StatementError(f"{locator}: {exc}") from exc
    return Statement(first.isoformat(), last.isoformat(), tuple(rows), ())

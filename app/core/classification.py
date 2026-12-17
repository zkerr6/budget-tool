"""Local ledger suggestions and atomic review decisions."""

import re
import sqlite3
from collections import defaultdict

from app.core.categorizer import Categorizer
from app.core.db import write_transaction
from app.core.models import EconomicType

# Match common card descriptors, including punctuation and attached store IDs.
# Put specific services before their parent brands (e.g. Uber Eats vs rides).
_SPEND = (
    ("Giving", r"donation|giving fund|gofundme|charitable gift|tithe ly|givelify"),
    (
        "Fees and interest",
        r"annual fee|late fee|interest charge|foreign transaction fee|overdraft fee",
    ),
    (
        "Restaurants",
        r"uber *eats|door *dash|grub *hub|postmates|dining|"
        r"firebirds|casey s corner|aramark|panera bread|"
        r"amk [a-z0-9 ]{1,40} (?:which|cafe|grill|deli)",
    ),
    (
        "Travel",
        r"airlines?|airways|air lines|frontier online ds|southwest air|"
        r"jetblue|allegiant air|airbnb|vrbo|booking com|expedia|hotels?|motel|"
        r"marriott|hilton|hyatt|hampton inn|holiday inn|resort",
    ),
    (
        "Services",
        r"fedex|ups store|usps|postal service|dry clean(?:ers|ing)|"
        r"barber(?:shop)?|hair salon|great clips",
    ),
    (
        "Transportation",
        r"gas station|fuel(?: center)?|shell oil|exxon(?:mobil)?|"
        r"speedway|chevron|marathon (?:oil|petro)|sunoco|bp (?:gas|oil)|"
        r"rent a car|car rental|parking|toll road|uber|lyft|transit|amtrak",
    ),
    (
        "Groceries",
        r"grocery|groceries|supermarket|kroger|aldi|whole *foods|"
        r"trader joe s|trader joes|publix|safeway|meijer|instacart|wegmans|"
        r"food lion|fresh markets?|sprouts farmers market|farmers markets?|"
        r"sq [a-z0-9 ]{1,40} markets",
    ),
    (
        "Restaurants",
        r"restaurants?|cafe|coffee|starbucks|chipotle|pizza|"
        r"chick *fil *a|mcdonald ?s|wendy ?s|taco bell|panera|dunkin|"
        r"burger king|jimmy john ?s|panda express|domino ?s|papa john ?s|"
        r"waffle house|texas roadhouse|jersey mike ?s|dairy queen|"
        r"steakhouse|pizzeria|taqueria|bar and grill|bakery|bread|diner|bistro|"
        r"brewery|tavern|sushi|bbq|burger|ice cream|donuts|bagels|sandwiches",
    ),
    ("Housing", r"rent|mortgage"),
    (
        "Utilities",
        r"utilities|electric bill|water bill|duke energy|"
        r"verizon wireless|t mobile|xfinity|comcast|spectrum internet",
    ),
    (
        "Entertainment",
        r"netflix|spotify(?:usa)?|cinema|cinemark|"
        r"amc theatres|hulu|disney plus|steamgames|steam purchase|youtube|"
        r"tickets|fandango|tickpick|ticketmaster|stubhub|seatgeek|theme park",
    ),
    (
        "Shopping",
        r"amazon|amzn(?: mktp| marketplace)?|target|wal *mart|"
        r"wm supercenter|wmt plus|best *buy|home depot|lowe ?s|"
        r"costco|sam ?s club|etsy|ebay|ikea|tj maxx|marshalls|old navy",
    ),
    (
        "Health",
        r"pharmacy|cvs|walgreens|urgent care|dentistry|dental|"
        r"optometry|medical center|planet fitness",
    ),
)
_SPEND_PATTERNS = tuple(
    (label, re.compile(rf"(?:^| )(?:{pattern})(?= |[0-9]|$)"))
    for label, pattern in _SPEND
)


def spending_category(description: str) -> str | None:
    if re.match(r"^\s*giv\s*\*", description, re.I):
        return "Giving"
    text = re.sub(r"[\W_]+", " ", description.casefold()).strip()
    return next(
        (label for label, pattern in _SPEND_PATTERNS if pattern.search(text)), None
    )


_REFUND = r"\b(refund|return|reimbursement|purchase reversal)\b"


_CARD_PAYMENT = re.compile(
    r"\b((?:credit )?card (?:payment|pmt|autopay)|payment to (?:credit )?card|"
    r"(?:discover|visa|mastercard|amex) (?:payment|pmt|epay|autopay))\b",
    re.I,
)
_BANK_TRANSFER = re.compile(
    r"\b(?:transfer|xfer) (?:to|from) (?:my |own )?(?:checking|savings)\b", re.I
)


def normalize_merchant(description: str) -> str:
    text = re.sub(r"\s+", " ", description.strip().lower())
    text = re.sub(_REFUND, "", text)
    text = re.sub(
        r"^(?:(?:pos|debit card|card purchase|purchase|ach|credit)\b[\s:*-]*|"
        r"(?:sq|tst|giv)\s*\*\s*)+",
        "",
        text.strip(),
    )
    text = re.sub(r"\s*#\s*\d+\b", "", text)
    text = re.sub(r"\s+\d{3}[-.]\d{3}[-.]\d{4}(?:\s+[a-z]{2})?$", "", text)
    return " ".join(text.strip(" :-*").split()).title().replace("'S", "'s")


def _suggest_type(row: sqlite3.Row, spend: bool) -> EconomicType:
    text = " ".join(row["description"].lower().split())
    card = row["account_type"] == "credit_card"
    bank = row["account_type"] in ("checking", "savings", "bank")
    credit = row["amount"] < 0
    if not row["amount"] or not (bank or card):
        return "unresolved"
    card_payment = _CARD_PAYMENT.search(text) or (
        card
        and credit
        and re.search(
            r"\b(?:payment|pmt|autopay|direct *pay(?: *full *balance)?|"
            r"(?:internet|online)payment(?:thankyou)?)\b",
            text,
        )
    )
    transfer = (
        card_payment
        or _BANK_TRANSFER.search(text)
        or re.search(r"\binternal (?:transfer|xfer)\b", text)
    )
    refund = re.search(_REFUND, text)
    income = re.search(
        r"\b(payroll|paycheck|salary|interest earned|interest paid)\b", text
    )
    if sum(bool(v) for v in (transfer, refund, income)) > 1:
        return "unresolved"
    if card_payment:
        return (
            "internal_transfer"
            if (bank and not credit) or (card and credit)
            else "unresolved"
        )
    if transfer:
        return "internal_transfer" if bank else "unresolved"
    if refund:
        return "refund" if credit else "unresolved"
    if income:
        return "income" if bank and credit else "unresolved"
    if re.search(r"\b(transfer|xfer|zelle|venmo|cash advance|wire)\b", text):
        return "unresolved"
    if credit:
        return "unresolved"
    if (
        card
        or spend
        or re.search(
            r"\b(pos|purchase|fee|service charge|shop|market|debit card)\b", text
        )
    ):
        return "expense"
    return "unresolved"


def refresh_suggestions(conn: sqlite3.Connection) -> None:
    """Backfill older imports and reapply the current rules at startup."""
    with write_transaction(conn):
        apply_suggestions(conn)


def apply_suggestions(
    conn: sqlite3.Connection, *, categories_only: bool = False
) -> None:
    """Run inside the import or review transaction. Never modify source fields."""
    if not conn.in_transaction:
        raise sqlite3.ProgrammingError("Expected a write transaction")
    rules = Categorizer(conn)
    rules.load_rules()
    categories = {
        name: key for key, name in conn.execute("SELECT id, name FROM categories")
    }
    # Only reuse a prior category when all categorized purchases agree.
    purchases: dict[tuple[int, str], set[int]] = defaultdict(set)
    rows = conn.execute("""SELECT t.*, a.type AS account_type,
            (d.debit_id IS NOT NULL OR c.credit_id IS NOT NULL) AS linked
        FROM transactions t JOIN accounts a ON a.id=t.account_id
        LEFT JOIN transfer_links d ON d.debit_id=t.id
        LEFT JOIN transfer_links c ON c.credit_id=t.id
        ORDER BY t.date, t.amount DESC, t.id""").fetchall()
    # Only learn from explicit edits. Looking at all edits first lets a
    # correction help earlier purchases without suggestions teaching themselves.
    reviewed: dict[tuple[int, str], set[int]] = defaultdict(set)
    for row in rows:
        if row["category_overridden"] and row["economic_type"] == "expense":
            merchant = (
                (row["merchant"] or "")
                if categories_only or row["merchant_overridden"]
                else normalize_merchant(row["description"])
            )
            if merchant and row["category_id"]:
                reviewed[row["account_id"], merchant.casefold()].add(row["category_id"])
    for row in rows:
        merchant = (
            row["merchant"]
            if categories_only or row["merchant_overridden"]
            else normalize_merchant(row["description"])
        )
        key = (row["account_id"], (merchant or "").casefold())
        label = spending_category(row["description"])
        kind = (
            row["economic_type"]
            if categories_only or row["type_overridden"] or row["linked"]
            else _suggest_type(row, bool(label))
        )
        category, sub = row["category_id"], row["subcategory_id"]
        if not row["category_overridden"]:
            match = rules.categorize(row["description"])
            if match:
                category, sub = match
            else:
                sub = None
                if kind == "refund" and merchant and purchases[key]:
                    category = (
                        next(iter(purchases[key])) if len(purchases[key]) == 1 else None
                    )
                elif kind in ("expense", "refund"):
                    category = categories.get(label or "")
                    if category is None and len(reviewed.get(key, ())) == 1:
                        category = next(iter(reviewed[key]))
                else:
                    category = categories.get(
                        {"income": "Income", "internal_transfer": "Transfers"}.get(
                            kind, ""
                        )
                    )
        if (
            kind == "expense"
            and merchant
            and category
            and category != categories.get("Uncategorized")
        ):
            purchases[key].add(category)
        values = (kind, merchant, category, sub)
        if values != (
            row["economic_type"],
            row["merchant"],
            row["category_id"],
            row["subcategory_id"],
        ):
            conn.execute(
                """UPDATE transactions SET economic_type=?, merchant=?,
                category_id=?, subcategory_id=? WHERE id=?""",
                (*values, row["id"]),
            )


def transfer_candidates(conn: sqlite3.Connection) -> dict[int, list[int]]:
    """Suggest both directions. A linked leg can replace its own partner only."""
    result: dict[int, list[int]] = defaultdict(list)
    pairs = conn.execute("""SELECT d.id, c.id, dl.credit_id, cl.debit_id,
                d.description, ca.type
        FROM transactions d JOIN transactions c ON c.amount=-d.amount
        JOIN accounts da ON da.id=d.account_id JOIN accounts ca ON ca.id=c.account_id
        LEFT JOIN transfer_links dl ON dl.debit_id=d.id
        LEFT JOIN transfer_links cl ON cl.credit_id=c.id
        WHERE d.amount>0 AND d.account_id<>c.account_id
          AND da.type IN ('checking','bank','savings')
          AND ca.type IN ('checking','bank','savings','credit_card')
          AND abs(julianday(d.date)-julianday(c.date)) <= 5
          AND d.economic_type IN ('internal_transfer','unresolved')
          AND c.economic_type IN ('internal_transfer','unresolved')
          AND (d.economic_type='internal_transfer' OR c.economic_type='internal_transfer')
        ORDER BY d.id, c.id""")
    for debit, credit, existing_credit, existing_debit, description, target in pairs:
        if _CARD_PAYMENT.search(description) and target != "credit_card":
            continue
        if _BANK_TRANSFER.search(description) and target == "credit_card":
            continue
        if existing_credit is None:
            result[credit].append(debit)
        if existing_debit is None:
            result[debit].append(credit)
    return dict(result)


def review_reason(row: sqlite3.Row, candidates: dict[int, list[int]]) -> str:
    if row["economic_type"] == "unresolved":
        return "Unresolved type"
    if row["economic_type"] in ("expense", "refund") and row["category"] in (
        None,
        "Uncategorized",
    ):
        return "Uncategorized spend"
    if row["partner"] is None and row["id"] in candidates:
        return "Transfer match"
    return ""


def save_review(
    conn: sqlite3.Connection,
    transaction_id: int,
    *,
    economic_type: EconomicType | None = None,
    merchant: str | None = None,
    category_id: int | None = None,
    unlink: int | None = None,
    link: int | None = None,
) -> None:
    """Only supplied edits become overrides. Unlink names the expected old partner."""
    with write_transaction(conn):
        row = conn.execute(
            "SELECT amount FROM transactions WHERE id=?", (transaction_id,)
        ).fetchone()
        if row is None:
            raise ValueError("Transaction no longer exists.")
        if unlink is not None:
            deleted = conn.execute(
                """DELETE FROM transfer_links WHERE
                (debit_id=? AND credit_id=?) OR (credit_id=? AND debit_id=?)""",
                (transaction_id, unlink, transaction_id, unlink),
            )
            if not deleted.rowcount:
                raise ValueError("Transfer changed. Reopen this transaction.")
        if economic_type is not None:
            conn.execute(
                "UPDATE transactions SET economic_type=?, type_overridden=1 WHERE id=?",
                (economic_type, transaction_id),
            )
        if merchant is not None:
            conn.execute(
                "UPDATE transactions SET merchant=?, merchant_overridden=1 WHERE id=?",
                (merchant.strip(), transaction_id),
            )
        if category_id is not None:
            conn.execute(
                """UPDATE transactions SET category_id=?, subcategory_id=NULL,
                category_overridden=1 WHERE id=?""",
                (category_id, transaction_id),
            )
        if link is not None:
            if economic_type not in (None, "internal_transfer"):
                raise ValueError("Both linked rows must be internal transfers.")
            if link not in transfer_candidates(conn).get(transaction_id, []):
                raise ValueError("That transfer match is unavailable. Check both legs.")
            pair = (transaction_id, link) if row[0] > 0 else (link, transaction_id)
            conn.execute(
                """UPDATE transactions SET economic_type='internal_transfer',
                type_overridden=1 WHERE id IN (?, ?)""",
                pair,
            )
            conn.execute(
                "INSERT INTO transfer_links(debit_id, credit_id) VALUES (?, ?)", pair
            )
        apply_suggestions(conn, categories_only=True)

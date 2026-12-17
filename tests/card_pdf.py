"""Small, deterministic, selectable-text PDFs with positioned columns for tests."""

from pathlib import Path


def pdf_bytes(
    *pages: list[str],
    font_size: int = 10,
    margin: int = 30,
    line_spacing: int = 16,
    first_page_offsets: dict[tuple[int, int], int] | None = None,
    first_page_columns: tuple[int, int] = (408, 450),
) -> bytes:
    """Use Courier at 10pt. Tabs place the amount and rewards in separate columns."""
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Count {len(pages)} /Kids ["
        + " ".join(f"{4 + i * 2} 0 R" for i in range(len(pages)))
        + "] >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>",
    ]
    for page_number, page in enumerate(pages):
        amount, sidebar = first_page_columns if page_number == 0 else (408, 450)
        commands = []
        for index, line in enumerate(page):
            for col, cell in enumerate(line.split("\t")):
                x = (margin, amount - 6 * len(cell), sidebar)[col]
                y = 750 - line_spacing * index
                if page_number == 0 and first_page_offsets:
                    y += first_page_offsets.get((index, col), 0)
                cell = (
                    cell.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
                )
                commands.append(f"BT /F1 {font_size} Tf {x} {y} Td ({cell}) Tj ET\n")
        stream = "".join(commands)
        objects.extend(
            [
                "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
                "/Resources << /Font << /F1 3 0 R >> >> "
                f"/Contents {len(objects) + 2} 0 R >>",
                f"<< /Length {len(stream)} >>\nstream\n{stream}endstream",
            ]
        )
    # Binary comment keeps checkout line-ending conversion from breaking xref.
    doc = "%PDF-1.4\n%\x80\x81\x82\x83\x00\n"
    offsets = []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(doc))
        doc += f"{number} 0 obj\n{obj}\nendobj\n"
    start = len(doc)
    size = len(objects) + 1
    doc += f"xref\n0 {size}\n0000000000 65535 f \n"
    doc += "".join(f"{pos:010d} 00000 n \n" for pos in offsets)
    return (
        doc + f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n"
    ).encode("latin-1")


DISCOVER = "DISCOVER IT CARD ENDING IN 0000"
KROGER = "Kroger Rewards Mastercard Cardmember Service"


def discover() -> list[list[str]]:
    return [
        [
            DISCOVER,
            "OPEN TO CLOSE DATE: 02/01/2024 - 02/29/2024",
            "Account Summary",
            "Previous Balance $10.00",
            "Payments and Credits -$3.00",
            "Purchases +$25.00",
            "New Balance $32.00",
        ],
        [
            "Payments and Credits",
            "Trans Date Description\tAmount",
            "02/05 TEST CREDIT\t-$3.00",
            "Purchases",
            "Trans Date Description\tAmount",
            "02/29 EXAMPLE $5.00 SHOP\t$12.50\tRewards $8.00",
        ],
        [
            "Purchases (continued)",
            "Trans Date Description\tAmount",
            "02/29 EXAMPLE $5.00 SHOP\t$12.50\tRewards $8.00",
        ],
    ]


def kroger() -> list[list[str]]:
    return [
        [
            KROGER,
            "Open Date: 01/01/2024 Closing Date: 01/31/2024",
            "Activity Summary",
            "Previous Balance $12.00",
            "Payments $4.00CR",
            "Other Credits $0.00",
            "Purchases and Other Debits $15.00",
            "New Balance $23.00",
        ],
        [
            "Payments and Other Credits",
            "Post Date Trans Date Ref Description\tAmount",
            "01/02 01/01 A12 SAMPLE PAYMENT\t$4.00 CR",
            "Purchases and Other Debits",
            "01/02 12/31 A12 SAMPLE $1.23 SHOP\t$15.00",
        ],
    ]


def write_parser_samples(folder: Path) -> None:
    """Reproduce the original assertion cases using only synthetic statements."""
    first = [
        DISCOVER,
        "OPEN TO CLOSE DATE: 01/04/2026 - 02/03/2026",
        "Account Summary",
        "Payments and Credits -$1,265.06",
        "Purchases $388.00",
    ]
    rows = [
        "Payments and Credits",
        "Trans Date Description\tAmount",
        "01/26 TEST EXAMPLE CAFE\t-$27.50",
        "01/08 TEST DIRECTPAY\t-$1,234.56",
        "01/16 TEST CREDIT A\t-$1.00",
        "01/17 TEST CREDIT B\t-$2.00",
        "Purchases",
        "Trans Date Description\tAmount",
        "01/04 TEST SAMPLE PIZZA\t$35.25\tRewards $3.00",
        "01/08 TEST SAMPLE RENT\t$329.75",
    ]
    rows += [f"01/{i:02} EXAMPLE STORE {i}\t$1.00" for i in range(5, 27)]
    end = [
        "Purchases (continued)",
        "Trans Date Description\tAmount",
        "02/02 EXAMPLE STORE A\t$0.50",
        "02/03 EXAMPLE STORE B\t$0.50",
    ]
    (folder / "discover_card_sample.pdf").write_bytes(
        pdf_bytes(first, ["Test notices"], rows, end)
    )
    (folder / "discover_card_page1.txt").write_text("\n".join(first), encoding="utf-8")

    first = [
        KROGER,
        "Open Date: 01/28/2026 Closing Date: 02/27/2026",
        "Activity Summary",
        "Payments and Other Credits $432.10CR",
        "Purchases and Other Debits $590.00",
    ]
    rows = [
        "Payments and Other Credits",
        "Post Date Trans Date Ref Description\tAmount",
        "02/03 02/01 P0 TEST PAYMENT\t$432.10CR",
        "Purchases and Other Debits",
        "01/30 01/28 R1 TEST MARKET #0001\t$68.75",
    ]
    rows += [f"02/{i:02} 02/{i:02} R{i} EXAMPLE MARKET\t$60.00" for i in range(2, 9)]
    end = [
        "Purchases and Other Debits (continued)",
        "02/16 02/15 R9 TEST EXAMPLE GROCER\t$52.50",
        "02/17 02/17 R10 EXAMPLE MARKET\t$48.75",
    ]
    (folder / "USB_Kroger_Card_Sample.pdf").write_bytes(pdf_bytes(first, rows, end))
    (folder / "usb_kroger_card_page1.txt").write_text(
        "\n".join(first), encoding="utf-8"
    )


def discover_columns() -> list[list[str]]:
    pages = discover()
    pages[0][3:] = [
        "PreviousBalance\t$10.00\tNew Balance $32.00",
        "PaymentsandCredits\t-$3.00\tMinimum Due $1.00",
        "Purchases\t+$25.00\tPayment $9.00",
        "FeesCharged\t+$0.00",
        "InterestCharged\t+$0.00",
        "NewBalance:\t$32.00",
    ]
    pages[1] = [
        "Transactions\t\tCashback Rewards",
        "DATE PAYMENTSANDCREDITS\tAMOUNT\tRewards $7.00",
        pages[1][2],
        "DATE PURCHASES CATEGORY\tAMOUNT",
        pages[1][-1],
        "     CONTINUATION TEXT",
    ]
    pages[-1] = [
        "DATE PURCHASES CATEGORY\tAMOUNT",
        "\t\t02/11 REWARDS $4.00",
        pages[-1][-1],
        "FeesandInterestCharged",
        "TOTALFEESFORTHISPERIOD\t$0.00",
        "TOTALINTERESTFORTHISPERIOD\t$0.00",
        "YEAR-TO-DATE CHARGED\tAMOUNT",
        "TOTAL FEES CHARGED\t$8.00",
    ]
    return pages


def discover_summary_pair(*, masked: bool) -> list[list[str]]:
    """Use the earlier Discover layout's separate, right-aligned money columns."""
    pages = discover_columns()
    customer = "XXXX" if masked else "SAMPLE CUSTOMER 1234"
    pages[0] = [
        f"DISCOVER IT CARD ENDING IN {customer}",
        "OPEN TO CLOSE DATE: 02/01/2024 - 02/29/2024",
        "Account Summary\t\t" + customer,
        "Previous Balance\t$10.00",
        "Paymentsand Credits\t- $ 3.00",
        "Purchases\t+ $25.00",
        "BalanceTransfers\t+ $0.00",
        "Cash Advances\t+ $ 0.00",
        "Fees Charged\t+ $0.00",
        "InterestCharged\t+ $0.00",
        "New Balance:\t$32.00",
    ]
    if not masked:
        pages[0][3] += "\tMinimum Payment"
        pages[0][4] += "\t$18.00"
        pages[0][7] += "\tLate fee $30.00"
        pages[0].insert(5, "\t\t$32.00  $18.00")
        pages[0].insert(0, "Example household")
    return pages


def discover_transactions(*, masked: bool) -> list[list[str]]:
    """Discover's Transactions summary and Purchases table, using fake values."""
    customer = "XXXX" if masked else "EXAMPLE CUSTOMER 0000"
    first = [
        "DISCOVER IT CARD ENDING IN " + customer,
        "OPEN TO CLOSE DATE: 02/01/2024 - 02/29/2024",
        "Account Summary\t\tPayment Information",
        "Previous Balance\t$10.00\tNew Balance    Minimum Payment    Payment Due Date",
        "Payments and Credits\t-$3.00",
        "Transactions\t+$25.00\tLate Payment Warning",
        "Cash Advances\t+$0.00",
        "Fees Charged\t+$0.00",
        "Interest Charged\t+$0.00",
        "New Balance:\t$32.00",
        "Credit Line\t$100.00",
        "Credit Line Available\t$68.00",
    ]
    if not masked:
        first[4] += "\t$32.00         $5.00              03/20/2024"
        first[6] += "\tA late fee of up to $30.00 may apply."
        first[:0] = ["Page 1 of 4", "EXAMPLE HOUSEHOLD"]
    return [
        first,
        ["Important information about your account"],
        [
            "Transactions\t\tCashback Rewards",
            "TRANS.",
            "DATE PAYMENTS AND CREDITS\tAMOUNT",
            "02/05 TEST CREDIT\t-$3.00",
            "TRANS.",
            "DATE PURCHASES\tAMOUNT",
            "02/29 EXAMPLE $5.00 SHOP\t$12.50\tRewards $8.00",
        ],
        [
            "Transactions continued",
            "TRANS.",
            "DATE PURCHASES\tAMOUNT",
            "02/29 EXAMPLE $5.00 SHOP\t$12.50",
            "Fees and Interest Charged",
            "TOTAL FEES FOR THIS PERIOD\t$0.00",
            "TOTAL INTEREST FOR THIS PERIOD\t$0.00",
            "2024 TOTALS YEAR-TO-DATE CHARGED\tAMOUNT",
            "TOTAL FEES CHARGED IN 2024\t$8.00",
        ],
    ]


def kroger_columns() -> list[list[str]]:
    pages = kroger()
    pages[0][2:] = [
        "New Balance $23.00\t\tActivity Summary",
        "Minimum Due $3.00\t\tPrevious Balance + $12.00",
        "Payment Due Date\t\tPayments - $4.00CR",
        "\t\tOther Credits $0.00",
        "Rewards $8.00\t\tPurchases + $14.00",
        "\t\tOther Debits $1.00",
        "Rewards earned\t\tNew Balance = $23.00",
        "New Balance $23.00",
    ]
    pages[1].insert(3, "TOTAL THIS PERIOD\t$4.00CR")
    pages.append(
        ["Transactions", pages[1][-2], pages[1].pop(), "TOTAL THIS PERIOD\t$15.00"]
    )
    return pages


def service_charge(dated: bool) -> list[list[str]]:
    pages = discover()
    pages[0].pop(3)
    pages[0][-1] = "Service Charges +$4.00"
    pages[-1] += [
        "Total Purchases",
        "Service Charges",
        ("02/28 " if dated else "") + "TEST FEE\t$4.00",
    ]
    return pages


def write_layout_samples(folder: Path) -> None:
    """Create the four selectable-text CC-02A desktop trial files."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, pages in (
        ("discover", discover_columns()),
        ("kroger", kroger_columns()),
        ("dated", service_charge(True)),
        ("undated", service_charge(False)),
    ):
        (folder / f"{name}.pdf").write_bytes(pdf_bytes(*pages))

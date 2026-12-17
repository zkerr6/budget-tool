"""Fictional TriNet geometry in 170 Courier cells. No external PDF is needed."""

from itertools import zip_longest

from tests.card_pdf import pdf_bytes


def stub(
    *,
    filled: bool = True,
    split: bool = True,
    benefits: bool = True,
    second: bool = False,
    multiple: bool = False,
    sparse: bool = False,
    supplemental: bool = False,
    footer: bool = False,
    footer_lines: tuple[str, ...] | None = None,
    gap: int = 5,
    deposit: bool = True,
    broken: tuple[str, str] | None = None,
) -> bytes:
    def row(name: str, current: str = "", year: str = "", middle: str = "") -> str:
        return name.ljust(27) + current.rjust(16) + middle.rjust(18) + year.rjust(26)

    def right(name: str, current: str = "", year: str = "") -> str:
        return name.ljust(25) + current.rjust(20) + year.rjust(23)

    def earn(name: str, amount: str, mid: str = "") -> str:
        return name.ljust(26) + mid.ljust(40) + amount.rjust(21)

    month = "03" if second else "02"
    header = ["EARNINGS STATEMENT"]
    if filled:
        header += [
            "TriNet     Example Orchard LLC".ljust(104) + "Check Number: 11112222",
            "Taylor Morgan Fictional-Sample    Employee ID 001234567890",
            "100 Test Avenue, Mock City, ZZ 00000",
        ]
    header += [
        " " * 104 + f"Check Date: {month}/15/2024",
        " " * 104 + f"Pay Period: {month}/01/2024 - {month}/15/2024",
        "Pay Rate: $78,000.00 Annual".ljust(140) + "Net Pay",
    ]
    net, year = ("2,450.00", "4,900.00") if benefits else ("2,600.00", "5,200.00")
    if supplemental:
        net = "450.00"
    header += [" " * 140 + "USD $" + net]
    left = [
        "Current Hours and Earnings",
        earn("Description", "Earnings", "Earnings Range     Rate   Hours   Units"),
        earn("Regular", "2,700.00", "                 33.75    80.00"),
        earn("Overtime", "100.00"),
        earn("Bonus", "200.00"),
        earn("Gross Pay", "3,000.00"),
        earn("Fed Taxable Gross", "2,905.00" if benefits else "3,000.00"),
        "YTD Hours and Earnings",
        earn("Description", "Earnings", "Hours                 Units"),
        earn("Regular", "5,700.00", "160.00"),
        earn("Overtime", "100.00"),
        earn("Bonus", "200.00"),
        earn("Gross Pay", "6,000.00"),
        earn("Fed Taxable Gross", "5,810.00" if benefits else "6,000.00"),
        "Taxes and Deductions",
        row("Taxes", "Current", "Year-to-Date"),
        row("Fed Withholding", "200.00", "400.00"),
        row("Fed MED/EE", "30.00", "60.00"),
        row("Fed OASDI/EE", "100.00", "200.00"),
        row("OH Withholding", "50.00", "100.00"),
        row("OH TESTVILLE", "20.00", "40.00"),
        "Withholding",
        row("Total Taxes", "400.00", "800.00"),
    ]
    if sparse:
        # The reference has a single current salary with no hours, YTD hours,
        # and an oversized amount whose baseline can differ from the currency.
        header[-1:] = [" " * 142 + "$" + net, " " * 135 + "USD"]
        left[2:5] = [earn("Regular", "3,000.00")]
        left[7:10] = [earn("Regular", "6,000.00", "        160.00")]
    other = [
        "Tax Withholding",
        right("Description", "Federal", "OH State"),
        right("Deductions", "999.00", "888.00"),
    ]
    if benefits:
        left += [
            row("Before-Tax", "Current", "Year-to-Date", "Plan Year"),
            "Deductions",
            row("Medical", "40.00", "80.00", "500.00"),
            row("401(k)", "60.00", "120.00", "700.00"),
            row("Total Before Tax", "100.00", "200.00"),
            "Deductions",
            row("After-Tax", "Current", "Year-to-Date"),
            "Deductions",
            row("Hospital", "50.00", "100.00"),
            "Indemnity",
            row("Total After Tax", "50.00", "100.00"),
            "Deductions",
        ]
        other += [
            "Company-Paid Benefits",
            right("Taxable Benefits", "Current", "Year-to-Date"),
            right("Basic Life", "5.00", "10.00"),
            right("Total Taxable", "5.00", "10.00"),
            right("Non-Taxable Benefits", "Current", "Year-to-Date"),
            right("Medical", "300.00", "600.00"),
            right("401(k) match", "30.00", "60.00"),
            right("Total Non-Taxable", "330.00", "660.00"),
            right("Total Benefits", "335.00", "670.00"),
        ]
    left += [
        row(
            "Total Deductions",
            "150.00" if benefits else "0.00",
            "300.00" if benefits else "0.00",
        ),
        row("Net Pay", net, year),
    ]
    if supplemental:
        # Second check for the same pay date. Only the current column changes.
        left = [
            "Current Hours and Earnings",
            earn("Description", "Earnings", "Rate  Hours  Units"),
            earn("Regular", "500.00"),
            earn("Gross Pay", "500.00"),
            earn("Fed Taxable Gross", "500.00"),
            "YTD Hours and Earnings",
            earn("Description", "Earnings", "Hours      Units"),
            earn("Regular", "6,000.00"),
            earn("Gross Pay", "6,000.00"),
            earn("Fed Taxable Gross", "5,810.00"),
            "Taxes and Deductions",
            row("Taxes", "Current", "Year-to-Date"),
            row("Fed Withholding", "50.00", "800.00"),
            row("Total Taxes", "50.00", "800.00"),
            row("Before-Tax", "Current", "Year-to-Date", "Plan Year"),
            "Deductions",
            row("Medical", "0.00", "200.00", "500.00"),
            row("Total Before Tax", "0.00", "200.00"),
            row("After-Tax", "Current", "Year-to-Date"),
            "Deductions",
            row("Hospital", "0.00", "100.00"),
            row("Total After Tax", "0.00", "100.00"),
            row("Total Deductions", "0.00", "300.00"),
            row("Net Pay", net, year),
        ]
        other = [
            "Tax Withholding",
            "Company-Paid Benefits",
            right("Taxable Benefits", "Current", "Year-to-Date"),
            right("Total Taxable", "0.00", "0.00"),
            right("Non-Taxable Benefits", "Current", "Year-to-Date"),
            right("Medical", "0.00", "600.00"),
            right("Basic Life", "0.00", "60.00"),
            right("Basic Life*", "0.00", "3.25"),
            right("LTD*", "0.00", "6.75"),
            right("Total Non-Taxable", "0.00", "670.00"),
            right("Total Benefits", "0.00", "670.00"),
        ]
        split = False
    other += ["Time Off", right("End Balance", "", "123.00")]
    if deposit:
        other += [
            "Direct Deposit",
            right("Account Type", "Account No.", "Deposit Amount"),
            right("Checking", "1234" if filled else "", ("2,000.00" if split else net)),
        ]
        if split:
            other += [
                right(
                    "Checking",
                    "9876" if filled else "",
                    "450.00" if benefits else "600.00",
                )
            ]
        other += [right("Total", "", net)]
    body = [
        (a.ljust(96) + b).rstrip() for a, b in zip_longest(left, other, fillvalue="")
    ]
    if footer:
        # The two panels have independent baselines. Identity and contact text in
        # an original may be completely absent from a masked copy.
        header.extend(
            ["Example Office", "Department A", "Location Example", "Staff ID TEST"]
            if filled
            else []
        )
        body = []
        for a, b in zip_longest(left, other, fillvalue=""):
            if a:
                body.append(a)
            if b:
                body.append(" " * 96 + b)
        if filled:
            contact = (
                footer_lines
                if footer_lines is not None
                else (
                    " " * 35 + "Call us at the sample office for help",
                    " " * 110 + "Support 1.800.555.0199",
                )
            )
            body.extend([""] * gap + list(contact))
    elif footer_lines and filled:
        # Keep both columns on shared baselines, including the continuation page.
        body.extend([""] * gap + list(footer_lines))
    if sparse:
        body = [
            " "
            + line.replace("Current Hours and Earnings", "Current  Hours and Earnings")
            for line in body
        ]
    if broken:
        body = [line.replace(*broken) for line in body]
    pages = (
        [header + body]
        if not multiple
        else [
            header + body[:14],
            [
                "EARNINGS STATEMENT",
                "Taxes and Deductions",
                row("Taxes", "Current", "Year-to-Date"),
            ]
            + body[14:],
        ]
    )
    return pdf_bytes(
        *pages, font_size=6, margin=5, line_spacing=10 if footer or footer_lines else 16
    )

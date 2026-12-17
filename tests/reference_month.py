"""Generate the release example without touching the user's ledger."""

import sys
from pathlib import Path

from tests.card_pdf import DISCOVER, pdf_bytes


def generate(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "checking.csv").write_text(
        "Date,Description,Amount\n"
        "2024-02-02,Payroll,3000.00\n"
        "2024-02-20,Card payment,-200.00\n",
        encoding="utf-8",
    )
    (directory / "card.pdf").write_bytes(
        pdf_bytes(
            [
                DISCOVER,
                "OPEN TO CLOSE DATE: 02/01/2024 - 02/29/2024",
                "Account Summary",
                "Previous Balance $50.00",
                "Payments and Credits -$250.00",
                "Purchases +$200.00",
                "New Balance $0.00",
            ],
            [
                "Payments and Credits",
                "Trans Date Description\tAmount",
                "02/12 SAMPLE SHOP REFUND\t-$50.00",
                "02/20 CARD PAYMENT\t-$200.00",
                "Purchases",
                "Trans Date Description\tAmount",
                "02/05 SAMPLE SHOP\t$200.00",
            ],
        )
    )


if __name__ == "__main__":
    generate(Path(sys.argv[1]))

from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path


PRODUCTS = [
    "Apple iPad 9th gen 64GB Wi-Fi",
    "Apple iPad 9th gen 256GB Cellular",
    "iPhone 13 128GB Unlocked",
    "Samsung Galaxy S22 128GB",
    "Nintendo Switch Console",
    "Google Pixel 7 128GB Unlocked",
]

NOISY = [
    "Subtotal",
    "Shipping",
    "Tax",
    "Bundle Lot of 3 mixed tablets",
]


def generate_rows(n: int) -> list[list[str]]:
    rng = random.Random(42)
    rows: list[list[str]] = []
    for i in range(n):
        if i % 20 == 0:
            title = rng.choice(NOISY)
            qty = ""
            unit = ""
        else:
            title = rng.choice(PRODUCTS)
            qty = str(rng.randint(1, 3))
            unit = f"{rng.randint(40, 450)}.00"
        rows.append([title, qty, unit])
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate large PMA manifest CSV for manual perf testing.")
    ap.add_argument("-n", "--rows", type=int, default=1000, help="number of data rows")
    ap.add_argument("-o", "--out", type=str, default="large_manifest.csv", help="output CSV path")
    args = ap.parse_args()

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Title", "Qty", "Unit Cost"])
        w.writerows(generate_rows(max(1, int(args.rows))))
    print(out.resolve())


if __name__ == "__main__":
    main()

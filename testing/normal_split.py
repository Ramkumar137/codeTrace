"""Create a conventional row-level train/test split for the sample dataset.

This is intentionally a normal random split. Because each user has multiple
reports, the same user can appear in both outputs; use the leakage audit with
``user_id`` as the group column to measure that overlap.
"""

import csv
import random
from pathlib import Path


ROOT = Path(__file__).resolve().parent
INPUT_PATH = ROOT / "sample_dataset.csv"
TRAIN_PATH = ROOT / "normal_train_split.csv"
TEST_PATH = ROOT / "normal_test_split.csv"
TEST_SIZE = 0.2
RANDOM_SEED = 42


def split_rows(rows: list[dict[str, str]]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Return a deterministic random row split without requiring third-party packages."""
    shuffled = rows.copy()
    random.Random(RANDOM_SEED).shuffle(shuffled)
    test_count = round(len(shuffled) * TEST_SIZE)
    return shuffled[test_count:], shuffled[:test_count]


def write_rows(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as output_file:
        writer = csv.DictWriter(output_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    with INPUT_PATH.open(newline="", encoding="utf-8") as input_file:
        reader = csv.DictReader(input_file)
        rows = list(reader)
        fieldnames = reader.fieldnames or []

    train_rows, test_rows = split_rows(rows)
    write_rows(TRAIN_PATH, fieldnames, train_rows)
    write_rows(TEST_PATH, fieldnames, test_rows)

    train_users = {row["user_id"] for row in train_rows}
    test_users = {row["user_id"] for row in test_rows}
    overlap = train_users & test_users
    print(f"Rows: {len(rows)}; train: {len(train_rows)}; test: {len(test_rows)}")
    print(f"Users in both splits: {len(overlap)} of {len(test_users)}")
    print(f"Wrote {TRAIN_PATH.name} and {TEST_PATH.name}")


if __name__ == "__main__":
    main()

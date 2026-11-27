"""Generate synthetic medical datasets and notebooks for CodeTrace testing."""

import csv
import json
import random
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "sample_datasets"
SEED = 20261113
ROW_COUNT = 320


def _notebook(source: str, title: str) -> dict:
    return {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {"kernelspec": {"display_name": "Python 3", "name": "python3"}},
        "cells": [
            {
                "cell_type": "markdown",
                "id": "purpose",
                "metadata": {},
                "source": [f"# {title}\n", "\n", "Synthetic data only; not suitable for clinical diagnosis."],
            },
            {
                "cell_type": "code",
                "execution_count": None,
                "id": "workflow",
                "metadata": {},
                "outputs": [],
                "source": source.splitlines(keepends=True),
            },
        ],
    }


def _write_notebooks(name: str, target: str, features: list[str]) -> None:
    feature_list = ", ".join(repr(feature) for feature in features)
    clean = f"""import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score

df = pd.read_csv("{name}.csv")
X = df[[{feature_list}]]
y = df["{target}"]
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42, stratify=y
)
scaler = StandardScaler()
X_train = scaler.fit_transform(X_train)
X_test = scaler.transform(X_test)
model = LogisticRegression(random_state=42)
model.fit(X_train, y_train)
predictions = model.predict(X_test)
accuracy = accuracy_score(y_test, predictions)
print(accuracy)
"""
    variants = {
        "clean": clean,
        "preprocessing_leakage": f"""import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

df = pd.read_csv("{name}.csv")
X = df[[{feature_list}]]
y = df["{target}"]
scaler = StandardScaler()
X_scaled = scaler.fit_transform(X)
X_train, X_test, y_train, y_test = train_test_split(X_scaled, y, test_size=0.2, random_state=42)
""",
        "target_leakage": f"""import pandas as pd
from sklearn.model_selection import train_test_split

df = pd.read_csv("{name}.csv")
X = df[[{feature_list}, "{target}"]]
y = df["{target}"]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
""",
        "patient_id_feature": f"""import pandas as pd
from sklearn.model_selection import train_test_split

df = pd.read_csv("{name}.csv")
X = df[["patient_id", {feature_list}]]
y = df["{target}"]
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)
""",
    }
    for variant, source in variants.items():
        path = DATA_DIR / f"{name}_{variant}.ipynb"
        path.write_text(
            json.dumps(_notebook(source, f"{name.replace('_', ' ').title()} — {variant}"), indent=1),
            encoding="utf-8",
        )


def _generate_diabetes(rng: random.Random) -> tuple[list[str], list[dict[str, object]], str]:
    fields = [
        "patient_id", "age", "gender", "bmi", "glucose_level",
        "blood_pressure", "insulin_level", "family_history",
        "physical_activity", "diabetes",
    ]
    rows = []
    for index in range(1, ROW_COUNT + 1):
        age = rng.randint(18, 82)
        bmi = round(rng.uniform(18.5, 42.0), 1)
        glucose = rng.randint(70, 220)
        diabetes = int(glucose >= 126 or bmi >= 31 or age >= 65)
        rows.append({
            "patient_id": f"diabetes-patient-{index:04d}",
            "age": age,
            "gender": rng.choice(["female", "male", "nonbinary"]),
            "bmi": bmi,
            "glucose_level": glucose,
            "blood_pressure": rng.randint(90, 180),
            "insulin_level": rng.randint(30, 280),
            "family_history": rng.choice(["yes", "no"]),
            "physical_activity": rng.choice(["low", "moderate", "high"]),
            "diabetes": diabetes,
        })
    return fields, rows, "diabetes"


def _generate_heart(rng: random.Random) -> tuple[list[str], list[dict[str, object]], str]:
    fields = [
        "patient_id", "age", "gender", "cholesterol",
        "resting_blood_pressure", "heart_rate", "smoking_status",
        "diabetes_history", "chest_pain_type", "heart_disease",
    ]
    rows = []
    for index in range(1, ROW_COUNT + 1):
        age = rng.randint(25, 85)
        cholesterol = rng.randint(140, 320)
        smoking = rng.choice(["never", "former", "current"])
        disease = int(age >= 60 and cholesterol >= 230 or smoking == "current" and age >= 50)
        rows.append({
            "patient_id": f"heart-patient-{index:04d}",
            "age": age,
            "gender": rng.choice(["female", "male", "nonbinary"]),
            "cholesterol": cholesterol,
            "resting_blood_pressure": rng.randint(90, 190),
            "heart_rate": rng.randint(50, 150),
            "smoking_status": smoking,
            "diabetes_history": rng.choice(["yes", "no"]),
            "chest_pain_type": rng.choice(["none", "atypical", "typical"]),
            "heart_disease": disease,
        })
    return fields, rows, "heart_disease"


def _generate_kidney(rng: random.Random) -> tuple[list[str], list[dict[str, object]], str]:
    fields = [
        "patient_id", "age", "gender", "blood_pressure",
        "serum_creatinine", "blood_urea", "hemoglobin", "albumin",
        "diabetes_history", "kidney_disease",
    ]
    rows = []
    for index in range(1, ROW_COUNT + 1):
        age = rng.randint(18, 88)
        creatinine = round(rng.uniform(0.5, 5.2), 2)
        urea = round(rng.uniform(10, 140), 1)
        disease = int(creatinine >= 2.0 or urea >= 75 or age >= 75)
        rows.append({
            "patient_id": f"kidney-patient-{index:04d}",
            "age": age,
            "gender": rng.choice(["female", "male", "nonbinary"]),
            "blood_pressure": rng.randint(90, 190),
            "serum_creatinine": creatinine,
            "blood_urea": urea,
            "hemoglobin": round(rng.uniform(8.0, 17.5), 1),
            "albumin": round(rng.uniform(1.0, 5.0), 1),
            "diabetes_history": rng.choice(["yes", "no"]),
            "kidney_disease": disease,
        })
    return fields, rows, "kidney_disease"


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    generators = [_generate_diabetes, _generate_heart, _generate_kidney]
    for offset, generator in enumerate(generators):
        fields, rows, target = generator(random.Random(SEED + offset))
        name = {
            "diabetes": "diabetes",
            "heart_disease": "heart_disease",
            "kidney_disease": "kidney_disease",
        }[target]
        missing_field = next(
            field for field in fields
            if field not in {"patient_id", target, "gender"}
        )
        for row in rows[::79]:
            row[missing_field] = ""
        path = DATA_DIR / f"{name}.csv"
        with path.open("w", newline="", encoding="utf-8") as output_file:
            writer = csv.DictWriter(output_file, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        feature_columns = [field for field in fields if field not in {"patient_id", target}]
        _write_notebooks(name, target, feature_columns[:4])
        print(f"{path.name}: {len(rows)} synthetic records")


if __name__ == "__main__":
    main()

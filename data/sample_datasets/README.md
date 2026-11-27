# Synthetic medical datasets

These CSV files are reproducible synthetic fixtures for CodeTrace development
and testing. They contain no real patient information and are not suitable for
clinical diagnosis or medical decision-making.

Each dataset has 320 records, realistic numerical and categorical fields,
target labels, and a small number of deterministic missing values:

- `diabetes.csv` with target `diabetes`
- `heart_disease.csv` with target `heart_disease`
- `kidney_disease.csv` with target `kidney_disease`

Matching notebooks demonstrate clean preprocessing, preprocessing before the
split, target-column leakage, and accidental patient-ID feature use. Regenerate
the fixtures with:

```text
python testing/generate_medical_fixtures.py
```

# How CodeTrace Detects Leakage and Suggests Repairs

## Short answer

CodeTrace does not use a trained AI or machine-learning model to detect
leakage. It uses deterministic program analysis and dataset comparison:

1. Parse the notebook source.
2. Analyze Python syntax using the AST.
3. Profile the uploaded CSV.
4. Link notebook dataset references to the uploaded CSV.
5. Apply rules for suspicious workflow patterns.
6. Compare train/test files using set intersections.
7. Generate repair suggestions from safe, predefined templates.

## What happens after uploading a notebook and CSV?

### 1. Notebook validation

The notebook is parsed with `nbformat`. CodeTrace extracts:

- Code and Markdown cells
- Imports
- `read_csv()` calls
- Feature selection
- Target selection
- Preprocessing operations
- Train/test split operations
- Model training
- Evaluation

The main implementation is in:

- `backend/app/services/notebook_parser.py`nbvcx
- `backend/app/services/notebook_analyzer.py`

### 2. Dataset profiling

The CSV is read in memory and summarized. CodeTrace checks:

- Number of rows and columns
- Inferred data types
- Missing values
- Duplicate rows
- Possible identifier columns
- Possible target columns
- Target class distribution

Raw patient values are not returned in the report.

The integrated implementation is in:

`backend/app/services/integrated_analysis.py`

### 3. Notebook-to-dataset linking

For example:

```python
df = pd.read_csv("diabetes.csv")
```

If the uploaded file is also named `diabetes.csv`, CodeTrace marks the
relationship as `linked`.

If the notebook loads `heart.csv` but the uploaded file is `diabetes.csv`,
CodeTrace reports `mismatch`.

If no static CSV loading statement is found, the result is `inconclusive`.

CodeTrace does not blindly assume that the uploaded CSV is being used.

## How overlap detection works

### Exact row overlap

When separate training and testing files are uploaded, CodeTrace converts each
row into a tuple and compares sets:

```python
train_rows = set(train_records)
test_rows = set(test_records)
shared_rows = train_rows & test_rows
```

If `shared_rows` is not empty, CodeTrace reports exact train/test row overlap.

This logic is implemented in:

`backend/app/services/dataset_overlap.py`

### Patient or group overlap

When `patient_id` or another group column is selected:

```python
train_patients = set(train_df["patient_id"])
test_patients = set(test_df["patient_id"])
overlap = train_patients & test_patients
```

For example:

```text
Training patients: patient-001, patient-002
Testing patients:  patient-001, patient-003
```

`patient-001` appears in both partitions.

This can be leakage when the research objective is to predict outcomes for
unseen patients.

## Important limitation

Uploading one complete CSV does not reveal the actual train/test row overlap.

For example:

```python
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2
)
```

Static analysis can detect that a random split exists, but it cannot know the
exact rows assigned to each partition unless:

- The notebook is executed and produces split artifacts, or
- The generated train/test CSV files are uploaded separately.

Use the explicit train/test comparison feature with:

- `testing/normal_train_split.csv`
- `testing/normal_test_split.csv`

Configure:

```text
Evaluation objective: Generalize to unseen entities/groups
Group column: user_id
```

## Leakage rules

### Preprocessing leakage

Problematic code:

```python
scaler = StandardScaler()
X_scaled = scaler.fit_transform(X)

X_train, X_test, y_train, y_test = train_test_split(X_scaled, y)
```

The scaler learns from the complete dataset before the split. CodeTrace checks
the operation order and identifies preprocessing that occurs before splitting.

### Target leakage

Problematic code:

```python
X = df[["age", "bmi", "diabetes"]]
y = df["diabetes"]
```

The target column is included in the model features.

### Patient identifier leakage

Problematic code:

```python
X = df[["patient_id", "age", "bmi"]]
```

If `patient_id` is configured as an identifier, CodeTrace can flag its use as a
model feature.

These checks use Python AST analysis and variable lineage. They are not
predictions from a machine-learning model.

## How automatic repair works

The repair system is rule and template based. It does not freely rewrite
notebooks.

A repair is proposed only when:

1. The finding matches a supported rule.
2. The affected code can be identified safely.
3. The proposed change can be validated.
4. The repair does not conflict with another repair.
5. The corrected notebook remains valid notebook JSON.
6. Python syntax validation passes.

The repair engine is implemented in:

`backend/app/services/repair_engine.py`

For example, it may propose splitting first and fitting preprocessing only on
the training partition.

## Does CodeTrace automatically repair overlap?

No. Overlap is usually a research-design decision, not a safe text replacement.

If the same patient appears in both partitions, the correct solution could be:

- Remove duplicate rows
- Use `GroupShuffleSplit`
- Use `GroupKFold`
- Keep overlap for a future-prediction task involving known patients
- Change the research objective

Because the correct action depends on the research objective, overlap findings
require human review.

CodeTrace may recommend a group-aware split such as:

```python
from sklearn.model_selection import GroupShuffleSplit

splitter = GroupShuffleSplit(
    n_splits=1,
    test_size=0.2,
    random_state=42
)

train_idx, test_idx = next(
    splitter.split(X, y, groups=patient_id)
)
```

The researcher must approve that decision.

## Mentor-friendly explanation

> CodeTrace is an evidence-based static analysis tool. It does not train a
> model to guess whether leakage exists. It parses the notebook's Python
> syntax, builds a lightweight data-flow representation, profiles the uploaded
> CSV, and applies deterministic rules for target leakage, preprocessing order,
> identifier usage, and evaluation patterns. When separate training and testing
> files are available, it compares rows, identifiers, and groups using set
> intersection. Repair suggestions are generated only from validated
> source-code templates. Ambiguous problems such as patient overlap require
> human approval because the correct split strategy depends on the research
> objective.

The overall approach is:

```text
AST analysis
+ variable lineage
+ deterministic leakage rules
+ aggregate CSV profiling
+ set-based overlap comparison
```
It is not a black-box machine-learning leakage detector.
"""Joint, source-only notebook and CSV analysis."""

import csv
import io
import re
from collections import Counter
from pathlib import PurePath
from typing import Any

from backend.app.services.dataset_analyzer import DatasetAnalysisError


TARGET_NAMES = {"target", "label", "outcome", "class", "diabetes", "heart_disease", "kidney_disease"}
IDENTIFIER_NAMES = {"id", "patient_id", "user_id", "subject_id", "record_id", "uuid"}


def _column_type(values: list[str]) -> str:
    non_empty = [value.strip() for value in values if value.strip()]
    if not non_empty:
        return "empty"
    lowered = {value.casefold() for value in non_empty}
    if lowered <= {"true", "false", "yes", "no", "0", "1"}:
        return "boolean"
    try:
        for value in non_empty:
            float(value)
        return "number"
    except ValueError:
        return "text"


def _profile_dataset(filename: str, content: bytes) -> dict[str, Any]:
    try:
        text = content.decode("utf-8-sig")
        reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
        if not reader.fieldnames or any(not name.strip() for name in reader.fieldnames):
            raise DatasetAnalysisError(
                "invalid_csv_structure",
                "The uploaded CSV must contain a non-empty header.",
                422,
            )
        columns = [name.strip() for name in reader.fieldnames]
        if len(set(columns)) != len(columns):
            raise DatasetAnalysisError(
                "invalid_csv_structure",
                "CSV column names must be unique.",
                422,
            )
        rows: list[dict[str, str]] = []
        for row_number, row in enumerate(reader, start=2):
            if None in row or len(row) != len(columns):
                raise DatasetAnalysisError(
                    "invalid_csv_structure",
                    f"CSV record {row_number} does not match the header.",
                    422,
                )
            rows.append({column: (row.get(column) or "").strip() for column in columns})
    except UnicodeDecodeError as error:
        raise DatasetAnalysisError(
            "invalid_csv_encoding",
            "The uploaded CSV must use UTF-8 text encoding.",
            400,
        ) from error
    except csv.Error as error:
        raise DatasetAnalysisError(
            "invalid_csv_structure",
            "The uploaded file contains malformed CSV data.",
            422,
        ) from error

    duplicates = len(rows) - len({tuple(row[column] for column in columns) for row in rows})
    identifier_candidates = [
        column for column in columns
        if column.casefold() in IDENTIFIER_NAMES
        or column.casefold().endswith("_id")
    ]
    target_candidates = [
        column for column in columns
        if column.casefold() in TARGET_NAMES
        or column.casefold().endswith(("_target", "_outcome", "_label"))
    ]
    column_profiles = []
    for column in columns:
        values = [row[column] for row in rows]
        non_empty = [value for value in values if value]
        inferred = _column_type(values)
        numeric_summary = None
        if inferred in {"integer", "number"} and non_empty:
            nums: list[float] = []
            for value in non_empty:
                try:
                    nums.append(float(value))
                except ValueError:
                    pass
            if nums:
                min_val = min(nums)
                max_val = max(nums)
                mean_val = sum(nums) / len(nums)

                def _fmt(n: float) -> str:
                    return f"{int(n)}" if n.is_integer() else f"{round(n, 4)}"

                numeric_summary = {
                    "count": len(nums),
                    "minimum": _fmt(min_val),
                    "maximum": _fmt(max_val),
                    "mean": _fmt(mean_val),
                }
        missing_count = len(values) - len(non_empty)
        missing_pct = round(missing_count / len(rows) * 100, 2) if rows else 0.0
        column_profiles.append(
            {
                "name": column,
                "inferred_type": inferred,
                "non_empty_values": len(non_empty),
                "missing_values": missing_count,
                "missing_percentage": missing_pct,
                "unique_values": len(set(non_empty)),
                "numeric_summary": numeric_summary,
            }
        )

    target_distributions = {}
    for target in target_candidates:
        target_distributions[target] = dict(Counter(row[target] for row in rows if row[target]))

    return {
        "filename": filename,
        "row_count": len(rows),
        "column_count": len(columns),
        "columns": column_profiles,
        "duplicate_rows": duplicates,
        "identifier_candidates": identifier_candidates,
        "target_candidates": target_candidates,
        "target_distributions": target_distributions,
    }


def _source_text(notebook: dict[str, Any]) -> str:
    return "\n".join(
        cell.get("source", "")
        for cell in notebook.get("cells", [])
        if cell.get("cell_type") == "code"
    )


def _quoted_columns(pattern: str, source: str) -> set[str]:
    return {
        match.group(1)
        for match in re.finditer(pattern, source, flags=re.IGNORECASE)
    }


def _link_notebook_dataset(
    notebook: dict[str, Any],
    dataset_filename: str,
    dataset_columns: list[str],
    explicit_target: str | None,
) -> dict[str, Any]:
    analysis = notebook.get("analysis", {})
    references = analysis.get("dataset_references", [])
    filename = dataset_filename.casefold()
    matching = [
        reference for reference in references
        if PurePath(str(reference.get("path", ""))).name.casefold() == filename
    ]
    source = _source_text(notebook)
    target_candidates = _quoted_columns(
        r"""(?:\[|drop\s*\(\s*columns\s*=\s*\[)\s*["']([^"']+)["']""",
        source,
    )
    target = explicit_target or next(
        (candidate for candidate in target_candidates if candidate in dataset_columns),
        None,
    )
    feature_columns = sorted(
        column for column in _quoted_columns(
            r"""(?:\[\[|\[\s*["'])["']?([^"'\]]+)["']?""",
            source,
        )
        if column in dataset_columns and column != target
    )
    if matching:
        status = "linked"
        message = "The notebook loads the uploaded CSV filename."
    elif references:
        status = "mismatch"
        message = "The notebook references a CSV, but not the uploaded filename."
    else:
        status = "inconclusive"
        message = "No static CSV loading path was found in the notebook."

    return {
        "status": status,
        "message": message,
        "dataset_references": references,
        "matching_references": matching,
        "dataframe_variables": sorted(
            set(re.findall(r"\b([A-Za-z_]\w*)\s*=\s*[^;\n]*read_csv\s*\(", source))
        ),
        "target_column": target,
        "target_exists": target in dataset_columns if target else None,
        "feature_columns": feature_columns,
        "missing_feature_columns": [
            column for column in feature_columns if column not in dataset_columns
        ],
    }


def build_integrated_analysis(
    notebook: dict[str, Any],
    dataset_filename: str,
    dataset_content: bytes,
    *,
    research_objective: str,
    target_column: str | None = None,
    identifier_column: str | None = None,
    group_column: str | None = None,
    date_column: str | None = None,
) -> dict[str, Any]:
    profile = _profile_dataset(dataset_filename, dataset_content)
    columns = [column["name"] for column in profile["columns"]]
    linkage = _link_notebook_dataset(
        notebook, dataset_filename, columns, target_column
    )
    notebook_analysis = notebook.get("analysis", {})
    split_operations = notebook_analysis.get("operations", {}).get("split", [])
    findings: list[dict[str, Any]] = []

    if linkage["status"] == "mismatch":
        findings.append({
            "id": "dataset_linkage_mismatch",
            "title": "Notebook and uploaded dataset do not match",
            "severity": "high",
            "confidence": "high",
            "category": "dataset_linkage",
            "explanation": linkage["message"],
            "recommendation": "Upload the CSV referenced by the notebook or update its loading path.",
        })
    if linkage["target_column"] and not linkage["target_exists"]:
        findings.append({
            "id": "target_column_missing",
            "title": "Notebook target column is missing from the uploaded dataset",
            "severity": "high",
            "confidence": "high",
            "category": "dataset_linkage",
            "explanation": f"Target column '{linkage['target_column']}' was not found in the uploaded CSV.",
            "recommendation": "Select an existing target column and update the notebook target selection.",
        })
    if not split_operations:
        findings.append({
            "id": "split_not_detected",
            "title": "No train/test split was detected",
            "severity": "medium",
            "confidence": "medium",
            "category": "split",
            "explanation": "The notebook contains no recognized split operation.",
            "recommendation": "Split features and target before fitting the model and evaluate on held-out data.",
        })
    if identifier_column and identifier_column in columns:
        if identifier_column in linkage.get("feature_columns", []):
            findings.append({
                "id": "identifier_used_as_feature",
                "title": "Identifier column appears in the selected features",
                "severity": "high",
                "confidence": "medium",
                "category": "group_leakage",
                "explanation": f"'{identifier_column}' is configured as an identifier and appears in feature selection.",
                "recommendation": "Remove the identifier from model features.",
            })
    selected_group = group_column or identifier_column
    if selected_group and selected_group in columns:
        unique_count = next(
            column["unique_values"]
            for column in profile["columns"]
            if column["name"] == selected_group
        )
        if unique_count < profile["row_count"] and research_objective in {
            "unseen_entities", "unseen_groups", "generalization"
        }:
            findings.append({
                "id": "repeated_groups_require_group_split",
                "title": "Repeated groups require group-aware splitting",
                "severity": "high",
                "confidence": "high",
                "category": "group_leakage",
                "explanation": f"'{selected_group}' has repeated values while the objective requires unseen groups.",
                "recommendation": "Use GroupShuffleSplit or GroupKFold with the configured group column.",
            })
    if date_column and date_column in columns and research_objective in {
        "forecasting", "time_series_forecasting", "future_prediction"
    } and split_operations:
        findings.append({
            "id": "random_split_for_temporal_objective",
            "title": "Random splitting may be unsuitable for a temporal objective",
            "severity": "medium",
            "confidence": "medium",
            "category": "temporal_leakage",
            "explanation": "A split operation was detected for a future-prediction objective with a configured date column.",
            "recommendation": "Sort by time and use a chronological holdout or TimeSeriesSplit.",
        })

    return {
        "dataset_profile": profile,
        "linkage": linkage,
        "workflow": {
            "split_operations": split_operations,
            "training_operations": notebook_analysis.get("operations", {}).get("training", []),
            "evaluation_operations": notebook_analysis.get("operations", {}).get("evaluation", []),
            "preprocessing_operations": notebook_analysis.get("operations", {}).get("preprocessing", []),
        },
        "configuration": {
            "research_objective": research_objective,
            "target_column": target_column,
            "identifier_column": identifier_column,
            "group_column": group_column,
            "date_column": date_column,
        },
        "findings": findings,
        "recommendations": [finding["recommendation"] for finding in findings],
        "limitations": [
            "Static notebook analysis does not execute code or reveal actual train/test indices.",
            "Group and temporal overlap findings require the configured research objective and columns.",
        ],
    }

"""Tests for joint notebook and CSV analysis."""

import json

from fastapi.testclient import TestClient

from backend.app.main import app


client = TestClient(app)


def _notebook(filename: str = "diabetes.csv") -> bytes:
    notebook = {
        "nbformat": 4,
        "nbformat_minor": 5,
        "metadata": {},
        "cells": [
            {
                "cell_type": "code",
                "execution_count": None,
                "id": "workflow",
                "metadata": {},
                "outputs": [],
                "source": (
                    "import pandas as pd\n"
                    "from sklearn.model_selection import train_test_split\n"
                    f'df = pd.read_csv("{filename}")\n'
                    'X = df[["age", "bmi"]]\n'
                    'y = df["diabetes"]\n'
                    "X_train, X_test, y_train, y_test = train_test_split(\n"
                    "    X, y, test_size=0.2, random_state=42, stratify=y\n"
                    ")\n"
                ),
            }
        ],
    }
    return json.dumps(notebook).encode()


def _dataset() -> bytes:
    return (
        "patient_id,age,bmi,diabetes\n"
        "patient-001,45,28.2,0\n"
        "patient-001,46,28.5,0\n"
        "patient-002,61,34.1,1\n"
        "patient-003,52,30.5,1\n"
    ).encode()


def test_integrated_upload_links_notebook_and_dataset():
    response = client.post(
        "/api/analyze-integrated",
        files={
            "notebook": ("workflow.ipynb", _notebook(), "application/json"),
            "dataset": ("diabetes.csv", _dataset(), "text/csv"),
        },
        data={"target_column": "diabetes"},
    )

    assert response.status_code == 200
    body = response.json()
    analysis = body["integrated_analysis"]
    assert body["status"] == "success"
    assert analysis["dataset_profile"]["row_count"] == 4
    assert analysis["linkage"]["status"] == "linked"
    assert analysis["linkage"]["target_column"] == "diabetes"
    assert len(analysis["workflow"]["split_operations"]) == 1


def test_integrated_upload_reports_filename_mismatch():
    response = client.post(
        "/api/analyze-integrated",
        files={
            "notebook": ("workflow.ipynb", _notebook("other.csv"), "application/json"),
            "dataset": ("diabetes.csv", _dataset(), "text/csv"),
        },
    )

    assert response.status_code == 200
    analysis = response.json()["integrated_analysis"]
    assert analysis["linkage"]["status"] == "mismatch"
    assert any(item["id"] == "dataset_linkage_mismatch" for item in analysis["findings"])


def test_integrated_upload_flags_repeated_groups_for_unseen_entities():
    response = client.post(
        "/api/analyze-integrated",
        files={
            "notebook": ("workflow.ipynb", _notebook(), "application/json"),
            "dataset": ("diabetes.csv", _dataset(), "text/csv"),
        },
        data={
            "research_objective": "unseen_entities",
            "group_column": "patient_id",
        },
    )

    assert response.status_code == 200
    analysis = response.json()["integrated_analysis"]
    assert any(
        item["id"] == "repeated_groups_require_group_split"
        for item in analysis["findings"]
    )


def test_integrated_upload_requires_both_files():
    response = client.post(
        "/api/analyze-integrated",
        files={"notebook": ("workflow.ipynb", _notebook(), "application/json")},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "missing_file"

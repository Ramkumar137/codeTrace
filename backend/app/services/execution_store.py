"""SQLite persistence for notebook execution inputs, datasets, and results."""

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Generator


EXECUTION_STATUSES = {
    "queued",
    "running",
    "completed",
    "failed",
    "timed_out",
    "cancelled",
    "unavailable",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _access_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class ExecutionStore:
    """Persist execution records without using client-supplied paths."""

    def __init__(self, data_dir: str | Path | None = None) -> None:
        default_dir = Path.home() / ".codetrace"
        self.data_dir = Path(
            data_dir or os.environ.get("CODETRACE_DATA_DIR", default_dir)
        ).expanduser()
        self.database_path = self.data_dir / "executions.sqlite3"

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        self.data_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        if os.name != "nt":
            os.chmod(self.data_dir, 0o700)
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        if os.name != "nt":
            os.chmod(self.database_path, 0o600)
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS notebooks (
                notebook_id TEXT PRIMARY KEY,
                original_notebook_id TEXT,
                notebook_type TEXT NOT NULL,
                filename TEXT NOT NULL,
                content BLOB NOT NULL,
                research_objective TEXT NOT NULL DEFAULT 'unspecified',
                access_token_hash TEXT NOT NULL,
                approved INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS datasets (
                dataset_id TEXT PRIMARY KEY,
                notebook_id TEXT NOT NULL REFERENCES notebooks(notebook_id),
                filename TEXT NOT NULL,
                content BLOB NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        notebook_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(notebooks)")
        }
        if "research_objective" not in notebook_columns:
            connection.execute(
                "ALTER TABLE notebooks ADD COLUMN research_objective "
                "TEXT NOT NULL DEFAULT 'unspecified'"
            )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS executions (
                execution_id TEXT PRIMARY KEY,
                notebook_id TEXT NOT NULL REFERENCES notebooks(notebook_id),
                status TEXT NOT NULL,
                started_at TEXT,
                completed_at TEXT,
                duration_seconds REAL,
                executed_cell_count INTEGER NOT NULL DEFAULT 0,
                successful_cell_count INTEGER NOT NULL DEFAULT 0,
                failed_cell_number INTEGER,
                error_details TEXT,
                python_version TEXT,
                package_versions TEXT NOT NULL DEFAULT '{}',
                environment TEXT NOT NULL DEFAULT '{}',
                dataset_references TEXT NOT NULL DEFAULT '[]',
                outputs TEXT NOT NULL DEFAULT '[]',
                logs TEXT NOT NULL DEFAULT '',
                artifact BLOB,
                artifact_checksum TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        execution_columns = {
            row["name"] for row in connection.execute("PRAGMA table_info(executions)")
        }
        if "artifact_checksum" not in execution_columns:
            connection.execute(
                "ALTER TABLE executions ADD COLUMN artifact_checksum TEXT"
            )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS corrected_repairs (
                corrected_notebook_id TEXT NOT NULL
                    REFERENCES notebooks(notebook_id),
                repair_id TEXT NOT NULL,
                manifest TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (corrected_notebook_id, repair_id)
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS verifications (
                verification_id TEXT PRIMARY KEY,
                original_notebook_id TEXT NOT NULL
                    REFERENCES notebooks(notebook_id),
                corrected_notebook_id TEXT NOT NULL
                    REFERENCES notebooks(notebook_id),
                original_execution_id TEXT NOT NULL
                    REFERENCES executions(execution_id),
                corrected_execution_id TEXT NOT NULL
                    REFERENCES executions(execution_id),
                result TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                report_id TEXT PRIMARY KEY,
                notebook_id TEXT NOT NULL REFERENCES notebooks(notebook_id),
                generated_at TEXT NOT NULL,
                status TEXT NOT NULL,
                schema_version TEXT NOT NULL,
                report_data TEXT NOT NULL,
                html_artifact BLOB NOT NULL,
                pdf_artifact BLOB NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS paired_experiments (
                pair_id TEXT PRIMARY KEY,
                original_notebook_id TEXT NOT NULL
                    REFERENCES notebooks(notebook_id),
                corrected_notebook_id TEXT NOT NULL
                    REFERENCES notebooks(notebook_id),
                original_execution_id TEXT NOT NULL
                    REFERENCES executions(execution_id),
                corrected_execution_id TEXT NOT NULL
                    REFERENCES executions(execution_id),
                verification_result TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS experiment_history (
                experiment_id TEXT PRIMARY KEY,
                notebook_id TEXT NOT NULL REFERENCES notebooks(notebook_id),
                timestamp TEXT NOT NULL,
                record TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS notebook_context_cache (
                notebook_id TEXT PRIMARY KEY REFERENCES notebooks(notebook_id),
                integrated_analysis TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS agent_proposals (
                proposal_id TEXT PRIMARY KEY,
                notebook_id TEXT NOT NULL REFERENCES notebooks(notebook_id),
                finding_id TEXT,
                status TEXT NOT NULL,
                proposal_json TEXT NOT NULL,
                corrected_notebook_id TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS agent_interactions (
                interaction_id TEXT PRIMARY KEY,
                notebook_id TEXT NOT NULL REFERENCES notebooks(notebook_id),
                section TEXT NOT NULL,
                question TEXT NOT NULL,
                response_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.commit()
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def create_original_notebook(
        self,
        filename: str,
        content: bytes,
        research_objective: str = "unspecified",
    ) -> tuple[str, str]:
        notebook_id = str(uuid.uuid4())
        access_token = secrets.token_urlsafe(32)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO notebooks
                    (notebook_id, notebook_type, filename, content,
                     research_objective, access_token_hash, created_at)
                VALUES (?, 'original', ?, ?, ?, ?, ?)
                """,
                (
                    notebook_id,
                    filename,
                    content,
                    research_objective,
                    _access_hash(access_token),
                    _now(),
                ),
            )
        return notebook_id, access_token

    def get_notebook(self, notebook_id: str, access_token: str) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM notebooks WHERE notebook_id = ?", (notebook_id,)
            ).fetchone()
        if row is None or not hmac.compare_digest(
            row["access_token_hash"], _access_hash(access_token)
        ):
            return None
        return dict(row)

    def get_notebook_for_repair(
        self, notebook_id: str, access_token: str
    ) -> dict[str, Any] | None:
        notebook = self.get_notebook(notebook_id, access_token)
        if notebook is None or notebook["notebook_type"] != "original":
            return None
        return notebook

    def create_corrected_notebook(
        self,
        original: dict[str, Any],
        filename: str,
        content: bytes,
        approved_repairs: list[dict[str, Any]] | None = None,
    ) -> str:
        notebook_id = str(uuid.uuid4())
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO notebooks
                    (notebook_id, original_notebook_id, notebook_type, filename,
                     content, research_objective, access_token_hash, approved, created_at)
                VALUES (?, ?, 'corrected', ?, ?, ?, ?, 1, ?)
                """,
                (
                    notebook_id,
                    original["notebook_id"],
                    filename,
                    content,
                    original.get("research_objective", "unspecified"),
                    original["access_token_hash"],
                    _now(),
                ),
            )
            for repair_manifest in approved_repairs or []:
                repair = repair_manifest["repair"]
                connection.execute(
                    """
                    INSERT INTO corrected_repairs
                        (corrected_notebook_id, repair_id, manifest, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        notebook_id,
                        repair["repair_id"],
                        json.dumps(repair_manifest),
                        _now(),
                    ),
                )
        return notebook_id

    def get_approved_repairs(
        self, corrected_notebook_id: str, access_token: str
    ) -> list[dict[str, Any]] | None:
        notebook = self.get_notebook(corrected_notebook_id, access_token)
        if (
            notebook is None
            or notebook["notebook_type"] != "corrected"
            or not notebook["approved"]
        ):
            return None
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT manifest FROM corrected_repairs
                WHERE corrected_notebook_id = ?
                ORDER BY created_at, repair_id
                """,
                (corrected_notebook_id,),
            ).fetchall()
        return [json.loads(row["manifest"]) for row in rows]

    def add_dataset(
        self, notebook_id: str, filename: str, content: bytes
    ) -> str:
        dataset_id = str(uuid.uuid4())
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO datasets (dataset_id, notebook_id, filename, content, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (dataset_id, notebook_id, filename, content, _now()),
            )
        return dataset_id

    def list_datasets(self, notebook_id: str) -> list[dict[str, str]]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT dataset_id, filename, created_at
                FROM datasets WHERE notebook_id = ? ORDER BY created_at
                """,
                (notebook_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def create_experiment_history(
        self, notebook_id: str, access_token: str, record: dict[str, Any]
    ) -> dict[str, Any] | None:
        notebook = self.get_notebook(notebook_id, access_token)
        if notebook is None or notebook["notebook_type"] != "original":
            return None
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO experiment_history
                    (experiment_id, notebook_id, timestamp, record)
                VALUES (?, ?, ?, ?)
                """,
                (
                    record["experiment_id"],
                    notebook_id,
                    record["timestamp"],
                    json.dumps(record, ensure_ascii=False),
                ),
            )
        return record

    def list_experiment_history(
        self, notebook_id: str, access_token: str
    ) -> list[dict[str, Any]] | None:
        notebook = self.get_notebook(notebook_id, access_token)
        if notebook is None:
            return None
        original_notebook_id = (
            notebook["original_notebook_id"]
            if notebook["notebook_type"] == "corrected"
            else notebook_id
        )
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT e.record
                FROM experiment_history e
                JOIN notebooks n ON n.notebook_id = e.notebook_id
                WHERE e.notebook_id = ?
                ORDER BY e.timestamp, e.experiment_id
                """,
                (original_notebook_id,),
            ).fetchall()
        return [json.loads(row["record"]) for row in rows]

    def get_datasets(
        self, notebook_id: str, dataset_ids: list[str]
    ) -> list[dict[str, Any]] | None:
        if not dataset_ids:
            return []
        placeholders = ",".join("?" for _ in dataset_ids)
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT dataset_id, filename, content
                FROM datasets
                WHERE notebook_id = ? AND dataset_id IN ({placeholders})
                """,
                [notebook_id, *dataset_ids],
            ).fetchall()
        if len(rows) != len(dataset_ids):
            return None
        return [dict(row) for row in rows]

    def create_execution(
        self,
        notebook_id: str,
        dataset_references: list[dict[str, str]],
        environment: dict[str, Any],
    ) -> str:
        execution_id = str(uuid.uuid4())
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO executions
                    (execution_id, notebook_id, status, dataset_references,
                     environment, created_at)
                VALUES (?, ?, 'queued', ?, ?, ?)
                """,
                (
                    execution_id,
                    notebook_id,
                    json.dumps(dataset_references),
                    json.dumps(environment),
                    _now(),
                ),
            )
        return execution_id

    def update_execution(self, execution_id: str, **fields: Any) -> None:
        allowed = {
            "status",
            "started_at",
            "completed_at",
            "duration_seconds",
            "executed_cell_count",
            "successful_cell_count",
            "failed_cell_number",
            "error_details",
            "python_version",
            "package_versions",
            "environment",
            "dataset_references",
            "outputs",
            "logs",
            "artifact",
            "artifact_checksum",
        }
        updates: dict[str, Any] = {}
        for key, value in fields.items():
            if key not in allowed:
                raise ValueError(f"Unsupported execution field: {key}")
            if key in {
                "error_details",
                "package_versions",
                "environment",
                "dataset_references",
                "outputs",
            }:
                value = json.dumps(value)
            updates[key] = value
        if "status" in updates and updates["status"] not in EXECUTION_STATUSES:
            raise ValueError("Unsupported execution status.")
        if not updates:
            return
        assignments = ", ".join(f"{key} = ?" for key in updates)
        with self._connect() as connection:
            connection.execute(
                f"UPDATE executions SET {assignments} WHERE execution_id = ?",
                [*updates.values(), execution_id],
            )

    def mark_cancelled_if_active(
        self, execution_id: str, completed_at: str, duration_seconds: float | None
    ) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE executions
                SET status = 'cancelled',
                    completed_at = ?,
                    duration_seconds = COALESCE(?, duration_seconds),
                    error_details = ?
                WHERE execution_id = ? AND status IN ('queued', 'running')
                """,
                (
                    completed_at,
                    duration_seconds,
                    json.dumps(
                        {"message": "Execution was cancelled by the user."}
                    ),
                    execution_id,
                ),
            )
        return cursor.rowcount == 1

    def get_execution(
        self, execution_id: str, access_token: str
    ) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT e.*, n.access_token_hash, n.filename AS notebook_filename,
                       n.notebook_type
                FROM executions e
                JOIN notebooks n ON n.notebook_id = e.notebook_id
                WHERE e.execution_id = ?
                """,
                (execution_id,),
            ).fetchone()
        if row is None or not hmac.compare_digest(
            row["access_token_hash"], _access_hash(access_token)
        ):
            return None
        return self._decode_execution(row)

    @staticmethod
    def _decode_execution(row: sqlite3.Row) -> dict[str, Any]:
        result = dict(row)
        del result["access_token_hash"]
        for key in (
            "package_versions",
            "environment",
            "dataset_references",
            "outputs",
        ):
            result[key] = json.loads(result[key])
        result["error_details"] = (
            json.loads(result["error_details"]) if result["error_details"] else None
        )
        result["logs"] = result["logs"] or ""
        result["artifact_available"] = result["artifact"] is not None
        result.pop("artifact", None)
        return result

    def list_executions(
        self, notebook_id: str, access_token: str
    ) -> list[dict[str, Any]] | None:
        notebook = self.get_notebook(notebook_id, access_token)
        if notebook is None:
            return None
        original_notebook_id = (
            notebook["original_notebook_id"]
            if notebook["notebook_type"] == "corrected"
            else notebook_id
        )
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT e.*, n.access_token_hash,
                       n.filename AS notebook_filename, n.notebook_type
                FROM executions e
                JOIN notebooks n ON n.notebook_id = e.notebook_id
                WHERE n.notebook_id = ? OR n.original_notebook_id = ?
                ORDER BY e.created_at DESC
                """,
                (original_notebook_id, original_notebook_id),
            ).fetchall()
        token_hash = _access_hash(access_token)
        return [
            self._decode_execution(row)
            for row in rows
            if hmac.compare_digest(row["access_token_hash"], token_hash)
        ]

    def create_verification(self, result: dict[str, Any]) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO verifications
                    (verification_id, original_notebook_id,
                     corrected_notebook_id, original_execution_id,
                     corrected_execution_id, result, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result["verification_id"],
                    result["original_notebook_id"],
                    result["corrected_notebook_id"],
                    result["original_execution_id"],
                    result["corrected_execution_id"],
                    json.dumps(result),
                    result["verified_at"],
                ),
            )

    def create_paired_experiment(
        self,
        original_notebook_id: str,
        corrected_notebook_id: str,
        original_execution_id: str,
        corrected_execution_id: str,
    ) -> dict[str, str]:
        pair = {
            "pair_id": str(uuid.uuid4()),
            "original_notebook_id": original_notebook_id,
            "corrected_notebook_id": corrected_notebook_id,
            "original_execution_id": original_execution_id,
            "corrected_execution_id": corrected_execution_id,
            "created_at": _now(),
        }
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO paired_experiments
                    (pair_id, original_notebook_id, corrected_notebook_id,
                     original_execution_id, corrected_execution_id, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                tuple(pair.values()),
            )
        return pair

    def get_paired_experiment(
        self, pair_id: str, access_token: str
    ) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT p.*, n.access_token_hash
                FROM paired_experiments p
                JOIN notebooks n ON n.notebook_id = p.original_notebook_id
                WHERE p.pair_id = ?
                """,
                (pair_id,),
            ).fetchone()
        if row is None or not hmac.compare_digest(
            row["access_token_hash"], _access_hash(access_token)
        ):
            return None
        result = dict(row)
        del result["access_token_hash"]
        result["verification_result"] = (
            json.loads(result["verification_result"])
            if result["verification_result"]
            else None
        )
        return result

    def list_paired_experiments(
        self, notebook_id: str, access_token: str
    ) -> list[dict[str, Any]] | None:
        notebook = self.get_notebook(notebook_id, access_token)
        if notebook is None or notebook["notebook_type"] != "original":
            return None
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT pair_id FROM paired_experiments
                WHERE original_notebook_id = ?
                ORDER BY created_at DESC
                """,
                (notebook_id,),
            ).fetchall()
        return [
            pair
            for row in rows
            if (pair := self.get_paired_experiment(row["pair_id"], access_token))
            is not None
        ]

    def save_paired_verification(
        self, pair_id: str, result: dict[str, Any]
    ) -> dict[str, Any]:
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                """
                SELECT verification_result FROM paired_experiments
                WHERE pair_id = ?
                """,
                (pair_id,),
            ).fetchone()
            if row is None:
                raise ValueError("The paired experiment does not exist.")
            if row["verification_result"]:
                return json.loads(row["verification_result"])
            connection.execute(
                """
                INSERT INTO verifications
                    (verification_id, original_notebook_id,
                     corrected_notebook_id, original_execution_id,
                     corrected_execution_id, result, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    result["verification_id"],
                    result["original_notebook_id"],
                    result["corrected_notebook_id"],
                    result["original_execution_id"],
                    result["corrected_execution_id"],
                    json.dumps(result),
                    result["verified_at"],
                ),
            )
            connection.execute(
                """
                UPDATE paired_experiments
                SET verification_result = ?
                WHERE pair_id = ?
                """,
                (json.dumps(result), pair_id),
            )
        return result

    def get_verification(
        self, verification_id: str, access_token: str
    ) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT v.result, n.access_token_hash
                FROM verifications v
                JOIN notebooks n
                  ON n.notebook_id = v.original_notebook_id
                WHERE v.verification_id = ?
                """,
                (verification_id,),
            ).fetchone()
        if row is None or not hmac.compare_digest(
            row["access_token_hash"], _access_hash(access_token)
        ):
            return None
        return json.loads(row["result"])

    def list_verifications(
        self, notebook_id: str, access_token: str
    ) -> list[dict[str, Any]] | None:
        notebook = self.get_notebook(notebook_id, access_token)
        if notebook is None:
            return None
        original_notebook_id = (
            notebook["original_notebook_id"]
            if notebook["notebook_type"] == "corrected"
            else notebook_id
        )
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT result FROM verifications
                WHERE original_notebook_id = ?
                ORDER BY created_at DESC
                """,
                (original_notebook_id,),
            ).fetchall()
        return [json.loads(row["result"]) for row in rows]

    def list_notebook_versions(
        self, notebook_id: str, access_token: str
    ) -> list[dict[str, Any]] | None:
        notebook = self.get_notebook(notebook_id, access_token)
        if notebook is None:
            return None
        original_notebook_id = (
            notebook["original_notebook_id"]
            if notebook["notebook_type"] == "corrected"
            else notebook_id
        )
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT n.notebook_id, n.original_notebook_id, n.notebook_type,
                       n.filename, n.content, n.access_token_hash,
                       n.approved, n.created_at, n.research_objective
                FROM notebooks n
                JOIN notebooks root
                  ON root.notebook_id = n.notebook_id
                  OR root.notebook_id = n.original_notebook_id
                WHERE root.notebook_id = ?
                ORDER BY n.created_at, n.notebook_id
                """,
                (original_notebook_id,),
            ).fetchall()
        token_hash = _access_hash(access_token)
        result = []
        for row in rows:
            if not hmac.compare_digest(row["access_token_hash"], token_hash):
                continue
            item = dict(row)
            item.pop("access_token_hash")
            item["content"] = bytes(item["content"])
            result.append(item)
        return result

    def get_notebook_artifact(
        self,
        original_notebook_id: str,
        artifact_notebook_id: str,
        access_token: str,
    ) -> dict[str, Any] | None:
        original = self.get_notebook(original_notebook_id, access_token)
        artifact_notebook = self.get_notebook(artifact_notebook_id, access_token)
        if (
            original is None
            or original["notebook_type"] != "original"
            or artifact_notebook is None
            or (
                artifact_notebook_id != original_notebook_id
                and artifact_notebook["original_notebook_id"] != original_notebook_id
            )
        ):
            return None
        return {
            "notebook_id": artifact_notebook["notebook_id"],
            "notebook_type": artifact_notebook["notebook_type"],
            "filename": artifact_notebook["filename"],
            "content": bytes(artifact_notebook["content"]),
            "research_objective": artifact_notebook.get(
                "research_objective", "unspecified"
            ),
        }

    def create_report(self, report: dict[str, Any], html_artifact: bytes, pdf_artifact: bytes) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO reports
                    (report_id, notebook_id, generated_at, status, schema_version,
                     report_data, html_artifact, pdf_artifact)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report["report_id"],
                    report["overview"]["notebook_id"],
                    report["generated_at"],
                    report["status"],
                    report["schema_version"],
                    json.dumps(report, ensure_ascii=False),
                    html_artifact,
                    pdf_artifact,
                ),
            )

    def list_reports(
        self, notebook_id: str, access_token: str
    ) -> list[dict[str, Any]] | None:
        notebook = self.get_notebook(notebook_id, access_token)
        if notebook is None:
            return None
        original_notebook_id = (
            notebook["original_notebook_id"]
            if notebook["notebook_type"] == "corrected"
            else notebook_id
        )
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT report_id, notebook_id, generated_at, status, schema_version
                FROM reports WHERE notebook_id = ?
                ORDER BY generated_at DESC
                """,
                (original_notebook_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def get_report(
        self, report_id: str, access_token: str
    ) -> dict[str, Any] | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT r.*, n.access_token_hash
                FROM reports r
                JOIN notebooks n ON n.notebook_id = r.notebook_id
                WHERE r.report_id = ?
                """,
                (report_id,),
            ).fetchone()
        if row is None or not hmac.compare_digest(
            row["access_token_hash"], _access_hash(access_token)
        ):
            return None
        return {
            "report_id": row["report_id"],
            "notebook_id": row["notebook_id"],
            "generated_at": row["generated_at"],
            "status": row["status"],
            "schema_version": row["schema_version"],
            "report_data": json.loads(row["report_data"]),
            "html_artifact": bytes(row["html_artifact"]),
            "pdf_artifact": bytes(row["pdf_artifact"]),
        }

    def get_artifact(self, execution_id: str, access_token: str) -> bytes | None:
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT e.artifact, n.access_token_hash
                FROM executions e
                JOIN notebooks n ON n.notebook_id = e.notebook_id
                WHERE e.execution_id = ?
                """,
                (execution_id,),
            ).fetchone()
        if (
            row is None
            or row["artifact"] is None
            or not hmac.compare_digest(
                row["access_token_hash"], _access_hash(access_token)
            )
        ):
            return None
        return bytes(row["artifact"])

    def save_integrated_context(
        self, notebook_id: str, integrated_analysis: dict[str, Any]
    ) -> None:
        """Persist aggregate dataset linkage and profile summary (never raw rows)."""
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO notebook_context_cache (notebook_id, integrated_analysis, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(notebook_id) DO UPDATE SET
                    integrated_analysis = excluded.integrated_analysis,
                    updated_at = excluded.updated_at
                """,
                (
                    notebook_id,
                    json.dumps(integrated_analysis, ensure_ascii=False),
                    _now(),
                ),
            )

    def get_integrated_context(
        self, notebook_id: str, access_token: str
    ) -> dict[str, Any] | None:
        notebook = self.get_notebook(notebook_id, access_token)
        if notebook is None:
            return None
        original_id = (
            notebook["original_notebook_id"]
            if notebook["notebook_type"] == "corrected"
            else notebook_id
        )
        with self._connect() as connection:
            row = connection.execute(
                "SELECT integrated_analysis FROM notebook_context_cache WHERE notebook_id = ?",
                (original_id,),
            ).fetchone()
        return json.loads(row["integrated_analysis"]) if row else None

    def save_agent_proposal(
        self, notebook_id: str, proposal: dict[str, Any]
    ) -> dict[str, Any]:
        now = _now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO agent_proposals (
                    proposal_id, notebook_id, finding_id, status,
                    proposal_json, corrected_notebook_id, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    proposal["proposal_id"],
                    notebook_id,
                    proposal.get("finding_id"),
                    proposal["status"],
                    json.dumps(proposal, ensure_ascii=False),
                    proposal.get("corrected_notebook_id"),
                    now,
                    now,
                ),
            )
        return proposal

    def get_agent_proposal(
        self, proposal_id: str, notebook_id: str, access_token: str
    ) -> dict[str, Any] | None:
        notebook = self.get_notebook_for_repair(notebook_id, access_token)
        if notebook is None:
            return None
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT proposal_json, status, corrected_notebook_id
                FROM agent_proposals
                WHERE proposal_id = ? AND notebook_id = ?
                """,
                (proposal_id, notebook_id),
            ).fetchone()
        if row is None:
            return None
        proposal = json.loads(row["proposal_json"])
        proposal["status"] = row["status"]
        proposal["corrected_notebook_id"] = row["corrected_notebook_id"]
        return proposal

    def list_agent_proposals(
        self, notebook_id: str, access_token: str
    ) -> list[dict[str, Any]] | None:
        notebook = self.get_notebook_for_repair(notebook_id, access_token)
        if notebook is None:
            return None
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT proposal_json, status, corrected_notebook_id
                FROM agent_proposals
                WHERE notebook_id = ?
                ORDER BY created_at DESC
                """,
                (notebook_id,),
            ).fetchall()
        proposals = []
        for row in rows:
            item = json.loads(row["proposal_json"])
            item["status"] = row["status"]
            item["corrected_notebook_id"] = row["corrected_notebook_id"]
            proposals.append(item)
        return proposals

    def update_agent_proposal_status(
        self,
        proposal_id: str,
        notebook_id: str,
        status: str,
        corrected_notebook_id: str | None = None,
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                UPDATE agent_proposals
                SET status = ?, corrected_notebook_id = COALESCE(?, corrected_notebook_id), updated_at = ?
                WHERE proposal_id = ? AND notebook_id = ?
                """,
                (status, corrected_notebook_id, _now(), proposal_id, notebook_id),
            )

    def save_agent_interaction(
        self, notebook_id: str, section: str, question: str, response: dict[str, Any]
    ) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO agent_interactions (
                    interaction_id, notebook_id, section, question, response_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    response["interaction_id"],
                    notebook_id,
                    section,
                    question,
                    json.dumps(response, ensure_ascii=False),
                    _now(),
                ),
            )

    def list_agent_interactions(
        self, notebook_id: str, access_token: str, limit: int = 20
    ) -> list[dict[str, Any]] | None:
        notebook = self.get_notebook(notebook_id, access_token)
        if notebook is None:
            return None
        original_id = (
            notebook["original_notebook_id"]
            if notebook["notebook_type"] == "corrected"
            else notebook_id
        )
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT response_json
                FROM agent_interactions
                WHERE notebook_id = ?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (original_id, limit),
            ).fetchall()
        return [json.loads(row["response_json"]) for row in rows]

    def count_agent_requests(self, notebook_id: str) -> int:
        with self._connect() as connection:
            interactions_count = connection.execute(
                "SELECT COUNT(*) AS cnt FROM agent_interactions WHERE notebook_id = ?",
                (notebook_id,),
            ).fetchone()["cnt"]
            proposals_count = connection.execute(
                "SELECT COUNT(*) AS cnt FROM agent_proposals WHERE notebook_id = ?",
                (notebook_id,),
            ).fetchone()["cnt"]
        return int(interactions_count) + int(proposals_count)

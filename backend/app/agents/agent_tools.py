"""Controlled read-only and validation-only tool interface for CodeTrace AI Agent."""

from typing import Any

from backend.app.services.execution_store import ExecutionStore
from backend.app.agents.notebook_context_builder import build_notebook_context
from backend.app.services.notebook_parser import parse_notebook
from backend.app.services.repair_engine import validate_ai_cell_changes


class CodeTraceToolset:
    """Exposes existing CodeTrace services to the agent under notebook authorization."""

    def __init__(
        self,
        store: ExecutionStore,
        notebook_id: str,
        access_token: str,
    ) -> None:
        self.store = store
        self.notebook_id = notebook_id
        self.access_token = access_token
        self._record = store.get_notebook_for_repair(notebook_id, access_token)
        if self._record is None:
            raise ValueError("The original notebook was not found or is not accessible.")
        self._parsed = parse_notebook(
            self._record["filename"],
            bytes(self._record["content"]),
            self._record.get("research_objective"),
        )

    @property
    def parsed_notebook(self) -> dict[str, Any]:
        return self._parsed

    @property
    def raw_content(self) -> bytes:
        return bytes(self._record["content"])

    @property
    def research_objective(self) -> str:
        return str(self._record.get("research_objective", "unspecified"))

    def get_notebook_context(
        self,
        *,
        task: str = "general",
        section: str = "summary",
        finding_id: str | None = None,
        cell_index: int | None = None,
        execution_id: str | None = None,
        pair_id: str | None = None,
    ) -> dict[str, Any]:
        return build_notebook_context(
            self.store,
            self.notebook_id,
            self.access_token,
            task=task,
            section=section,
            finding_id=finding_id,
            cell_index=cell_index,
            execution_id=execution_id,
            pair_id=pair_id,
        )

    def get_pipeline_details(self) -> dict[str, Any]:
        analysis = self._parsed.get("analysis", {})
        return {
            "pipeline_trace": analysis.get("pipeline_trace", {}),
            "variable_lineage": analysis.get("variable_lineage", {}),
            "operations": analysis.get("operations", {}),
        }

    def get_audit_findings(self, finding_id: str | None = None) -> list[dict[str, Any]]:
        findings = list(self._parsed.get("analysis", {}).get("findings", []))
        integrated = self.store.get_integrated_context(self.notebook_id, self.access_token)
        if integrated and isinstance(integrated.get("findings"), list):
            findings.extend(integrated["findings"])
        if finding_id:
            return [item for item in findings if item.get("id") == finding_id]
        return findings

    def get_repair_details(self, finding_id: str | None = None) -> list[dict[str, Any]]:
        repairs = list(self._parsed.get("analysis", {}).get("repairs", []))
        if finding_id:
            return [item for item in repairs if item.get("finding_id") == finding_id]
        return repairs

    def validate_repair_candidate(
        self,
        cell_changes: list[dict[str, Any]],
        target_finding_rule: str | None = None,
    ) -> dict[str, Any]:
        return validate_ai_cell_changes(
            self.raw_content,
            cell_changes,
            target_finding_rule=target_finding_rule,
            research_objective=self.research_objective,
        )

    def get_experiment_results(
        self, execution_id: str | None = None, pair_id: str | None = None
    ) -> dict[str, Any]:
        executions = self.store.list_executions(self.notebook_id, self.access_token) or []
        pairs = self.store.list_paired_experiments(self.notebook_id, self.access_token) or []
        if execution_id:
            executions = [item for item in executions if item.get("execution_id") == execution_id]
        if pair_id:
            pairs = [item for item in pairs if item.get("pair_id") == pair_id]
        return {
            "executions": executions,
            "paired_experiments": pairs,
            "experiment_history": (
                self.store.list_experiment_history(self.notebook_id, self.access_token) or []
            ),
        }

    def get_verification_details(self) -> list[dict[str, Any]]:
        return self.store.list_verifications(self.notebook_id, self.access_token) or []

    def get_report_information(self) -> list[dict[str, Any]]:
        return self.store.list_reports(self.notebook_id, self.access_token) or []

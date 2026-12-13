"""Reusable, selective context builder for CodeTrace AI Agent tasks."""

from typing import Any

from backend.app.services.execution_store import ExecutionStore
from backend.app.services.notebook_parser import parse_notebook
from backend.app.services.report_service import redact_sensitive


MAX_CELLS_IN_CONTEXT = 8
MAX_CELL_SOURCE_CHARS = 1200


def _compact_cell(cell: dict[str, Any]) -> dict[str, Any]:
    source = str(cell.get("source", ""))
    if len(source) > MAX_CELL_SOURCE_CHARS:
        source = source[:MAX_CELL_SOURCE_CHARS] + "\n# [truncated]"
    return {
        "cell_index": cell.get("index"),
        "cell_type": cell.get("cell_type"),
        "execution_count": cell.get("execution_count"),
        "source": source,
    }


def _select_relevant_cells(
    cells: list[dict[str, Any]],
    *,
    cell_index: int | None,
    finding: dict[str, Any] | None,
    repair: dict[str, Any] | None,
    findings: list[dict[str, Any]],
    task: str,
) -> list[dict[str, Any]]:
    selected_indices: list[int] = []

    def add_idx(idx: Any) -> None:
        if isinstance(idx, int) and 0 <= idx < len(cells) and idx not in selected_indices:
            selected_indices.append(idx)

    if cell_index is not None:
        add_idx(cell_index)
    if finding:
        for idx in finding.get("cell_indices", []):
            add_idx(idx)
    if repair:
        for idx in repair.get("affected_cells", []):
            add_idx(idx)

    if task in {"proactive", "explain_pipeline", "general"} or not selected_indices:
        for item in findings:
            for idx in item.get("cell_indices", []):
                add_idx(idx)
                if len(selected_indices) >= MAX_CELLS_IN_CONTEXT:
                    break
            if len(selected_indices) >= MAX_CELLS_IN_CONTEXT:
                break

    if len(selected_indices) < MAX_CELLS_IN_CONTEXT and task != "propose_repair":
        for cell in cells:
            if cell.get("cell_type") == "code":
                add_idx(cell.get("index"))
            if len(selected_indices) >= MAX_CELLS_IN_CONTEXT:
                break

    by_index = {cell["index"]: cell for cell in cells if isinstance(cell.get("index"), int)}
    return [_compact_cell(by_index[idx]) for idx in selected_indices if idx in by_index]


def _compact_findings(
    findings: list[dict[str, Any]], integrated: dict[str, Any] | None
) -> list[dict[str, Any]]:
    items = [
        {
            "id": item.get("id"),
            "rule_id": item.get("rule_id", item.get("id")),
            "category": item.get("category"),
            "title": item.get("title"),
            "severity": item.get("severity"),
            "confidence": item.get("confidence"),
            "classification": item.get("classification"),
            "cell_indices": item.get("cell_indices", []),
            "related_variables": item.get("related_variables", []),
            "related_pipeline_node_ids": item.get("related_pipeline_node_ids", []),
            "explanation": item.get("risk_explanation") or item.get("explanation", ""),
            "recommendation": item.get("recommendation", ""),
            "evidence": item.get("evidence", [])[:4],
            "limitations": item.get("limitations", [])[:2],
            "source_origin": "notebook_static_analysis",
        }
        for item in findings
    ]
    if integrated and isinstance(integrated.get("findings"), list):
        for item in integrated["findings"]:
            items.append(
                {
                    "id": item.get("id"),
                    "rule_id": item.get("id"),
                    "category": item.get("category", "dataset_linkage"),
                    "title": item.get("title"),
                    "severity": item.get("severity"),
                    "confidence": item.get("confidence"),
                    "classification": "integrated_dataset_linkage",
                    "cell_indices": [],
                    "related_variables": [],
                    "related_pipeline_node_ids": [],
                    "explanation": item.get("explanation", ""),
                    "recommendation": item.get("recommendation", ""),
                    "evidence": [],
                    "limitations": [],
                    "source_origin": "integrated_dataset_analysis",
                }
            )
    return items


def build_notebook_context(
    store: ExecutionStore,
    notebook_id: str,
    access_token: str,
    *,
    task: str = "general",
    section: str = "summary",
    finding_id: str | None = None,
    cell_index: int | None = None,
    execution_id: str | None = None,
    pair_id: str | None = None,
) -> dict[str, Any]:
    """Retrieve only the task-relevant, secret-redacted notebook context from stored records."""
    record = store.get_notebook_for_repair(notebook_id, access_token)
    if record is None:
        raise ValueError("The original notebook was not found or is not accessible.")

    parsed = parse_notebook(
        record["filename"],
        bytes(record["content"]),
        record.get("research_objective"),
    )
    analysis = parsed.get("analysis", {})
    cells = parsed.get("cells", [])
    trace = analysis.get("pipeline_trace", {})
    integrated = store.get_integrated_context(notebook_id, access_token)
    all_findings = _compact_findings(analysis.get("findings", []), integrated)

    target_finding = next(
        (item for item in all_findings if item.get("id") == finding_id),
        None,
    ) if finding_id else None

    repairs = analysis.get("repairs", [])
    target_repair = next(
        (item for item in repairs if item.get("finding_id") == finding_id),
        None,
    ) if finding_id else None

    context: dict[str, Any] = {
        "task": task,
        "section": section,
        "notebook_metadata": {
            "notebook_id": notebook_id,
            "filename": parsed["filename"],
            "research_objective": record.get("research_objective", "unspecified"),
            "total_cells": parsed["total_cells"],
            "code_cells": parsed["code_cells"],
            "markdown_cells": parsed["markdown_cells"],
            "libraries": analysis.get("libraries", []),
            "dataset_references": analysis.get("dataset_references", []),
            "analysis_summary": analysis.get("analysis_summary", ""),
        },
        "audit_findings": all_findings,
        "selected_finding": target_finding,
        "relevant_cells": _select_relevant_cells(
            cells,
            cell_index=cell_index,
            finding=target_finding,
            repair=target_repair,
            findings=all_findings,
            task=task,
        ),
    }

    if integrated:
        profile = integrated.get("dataset_profile", {})
        context["dataset_context"] = {
            "filename": profile.get("filename"),
            "row_count": profile.get("row_count"),
            "column_count": profile.get("column_count"),
            "identifier_candidates": profile.get("identifier_candidates", []),
            "target_candidates": profile.get("target_candidates", []),
            "linkage": integrated.get("linkage", {}),
        }

    if task in {"explain_pipeline", "proactive", "explain_finding", "propose_repair", "general"} or section in {"pipeline", "audit"}:
        nodes = trace.get("nodes", [])
        edges = trace.get("edges", [])
        context["pipeline"] = {
            "node_count": len(nodes),
            "edge_count": len(edges),
            "nodes": [
                {
                    "id": node.get("id"),
                    "operation_type": node.get("operation_type"),
                    "operation_name": node.get("operation_name"),
                    "cell_index": node.get("cell_index"),
                    "line": node.get("line"),
                    "input_variables": node.get("input_variables", []),
                    "output_variables": node.get("output_variables", []),
                    "status": node.get("status"),
                    "finding_ids": node.get("finding_ids", []),
                }
                for node in nodes[:25]
            ],
            "edges": [
                {
                    "source": edge.get("source"),
                    "target": edge.get("target"),
                    "variables": edge.get("variables", []),
                    "relationship": edge.get("relationship"),
                }
                for edge in edges[:35]
            ],
            "unresolved_references": trace.get("unresolved_references", [])[:15],
        }
        lineage_nodes = analysis.get("variable_lineage", {}).get("nodes", [])
        if target_finding and target_finding.get("related_variables"):
            rel_vars = set(target_finding["related_variables"])
            lineage_nodes = [
                n for n in lineage_nodes
                if n.get("variable") in rel_vars or (rel_vars & set(n.get("parent_variables", [])))
            ]
        context["variable_lineage"] = lineage_nodes[:20]

    if task in {"proactive", "propose_repair", "explain_finding"} or section == "repairs":
        context["repairs"] = [
            {
                "repair_id": r.get("repair_id"),
                "finding_id": r.get("finding_id"),
                "repair_status": r.get("repair_status"),
                "affected_cells": r.get("affected_cells", []),
                "explanation": r.get("explanation", ""),
                "validation_status": r.get("validation_status"),
            }
            for r in repairs
        ]

    if task in {"explain_execution", "compare_experiments", "proactive", "general"} or section in {
        "execution",
        "verification",
        "evidence",
    }:
        executions = store.list_executions(notebook_id, access_token) or []
        if execution_id:
            executions = [e for e in executions if e.get("execution_id") == execution_id] or executions[:4]
        else:
            executions = executions[:4]
        context["executions"] = [
            {
                "execution_id": e.get("execution_id"),
                "notebook_type": e.get("notebook_type"),
                "status": e.get("status"),
                "duration_seconds": e.get("duration_seconds"),
                "executed_cell_count": e.get("executed_cell_count"),
                "successful_cell_count": e.get("successful_cell_count"),
                "failed_cell_number": e.get("failed_cell_number"),
                "error_details": e.get("error_details"),
                "outputs": e.get("outputs", [])[:5],
            }
            for e in executions
        ]

        pairs = store.list_paired_experiments(notebook_id, access_token) or []
        if pair_id:
            pairs = [p for p in pairs if p.get("pair_id") == pair_id] or pairs[:2]
        else:
            pairs = pairs[:2]
        context["paired_experiments"] = [
            {
                "pair_id": p.get("pair_id"),
                "original_execution_id": p.get("original_execution_id"),
                "corrected_execution_id": p.get("corrected_execution_id"),
                "verification_result": p.get("verification_result"),
            }
            for p in pairs
        ]

        verifications = store.list_verifications(notebook_id, access_token) or []
        context["verifications"] = verifications[:3]
        history = store.list_experiment_history(notebook_id, access_token) or []
        context["experiment_history_count"] = len(history)
        context["experiment_history_recent"] = history[-5:]

    if section == "evidence" or task == "report":
        reports = store.list_reports(notebook_id, access_token) or []
        context["reports"] = reports[:3]

    return redact_sensitive(context)

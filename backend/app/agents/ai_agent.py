"""CodeTrace AI Agent orchestrator with controlled tools and approval safety."""

import ast
import re
import uuid
from typing import Any

from backend.app.models.agent import (
    AgentAskRequest,
    AgentAskResponse,
    AgentCellChange,
    AgentEvidenceCitation,
    AgentProactiveRequest,
    AgentProactiveResponse,
    AgentProposalDecisionRequest,
    AgentProposeRepairRequest,
    AgentRecommendation,
    AgentRepairProposalResponse,
)
from backend.app.agents.agent_tools import CodeTraceToolset
from backend.app.agents.ai_provider import (
    AIConfig,
    AIProviderUnavailableError,
    AIResponseValidationError,
    AgentInferenceProvider,
    HuggingFaceInferenceProvider,
    load_ai_config,
)
from backend.app.services.execution_store import ExecutionStore
from backend.app.services.repair_engine import (
    AUTOMATICALLY_REPAIRABLE,
    RepairError,
    generate_ai_corrected_notebook,
)


class AgentRateLimitError(RuntimeError):
    """Raised when the per-notebook AI request budget is reached."""


class AgentProposalError(ValueError):
    """Raised when an AI repair proposal cannot be created or applied."""


def _infer_task(request: AgentAskRequest) -> str:
    q = request.question.lower()
    if request.execution_id or any(w in q for w in ("error", "fail", "traceback", "log", "execution", "timeout")):
        if request.pair_id or "compar" in q or "original and corrected" in q or "metric" in q:
            return "compare_experiments"
        return "explain_execution"
    if request.pair_id or "compar" in q or "verif" in q or request.section == "verification":
        return "compare_experiments"
    if any(w in q for w in ("fix", "correct", "repair", "rewrite", "patch")) or request.section == "repairs":
        return "propose_repair"
    if request.finding_id or any(w in q for w in ("finding", "leak", "detect", "audit", "flag", "why")):
        return "explain_finding"
    if request.section == "pipeline" or any(w in q for w in ("pipeline", "graph", "edge", "node", "lineage", "flow")):
        return "explain_pipeline"
    if request.section == "evidence":
        return "report"
    return "general"


def _effective_notice(
    config: AIConfig,
    allow_external_inference: bool,
    fallback_reason: str | None = None,
) -> str | None:
    if fallback_reason:
        return fallback_reason
    if not config.enabled:
        return "External AI inference is disabled by configuration (CODETRACE_AI_ENABLED=false); using local evidence-grounded analysis."
    if not allow_external_inference and not config.allow_external_by_default:
        return "External Hugging Face inference requires explicit opt-in; using local evidence-grounded analysis."
    if not config.is_configured:
        return "Hugging Face API token is not configured; using local evidence-grounded fallback."
    return None


def _valid_cell_indices(raw_indices: list[Any], total_cells: int) -> list[int]:
    return sorted(
        {
            idx
            for idx in raw_indices
            if isinstance(idx, int) and 0 <= idx < total_cells
        }
    )


def _deterministic_ask(
    tools: CodeTraceToolset,
    context: dict[str, Any],
    request: AgentAskRequest,
    task: str,
) -> dict[str, Any]:
    parsed = tools.parsed_notebook
    findings = tools.get_audit_findings()
    findings_by_id = {str(f.get("id")): f for f in findings if f.get("id")}
    trace = tools.get_pipeline_details().get("pipeline_trace", {})
    nodes = trace.get("nodes", [])
    edges = trace.get("edges", [])
    exp_data = tools.get_experiment_results(request.execution_id, request.pair_id)
    verifications = tools.get_verification_details()

    citations: list[dict[str, str]] = []
    ref_cells: list[int] = []
    ref_findings: list[str] = []
    ref_nodes: list[str] = []
    limitations = [
        "Response generated from CodeTrace static analysis and persisted workflow records without external LLM inference."
    ]
    next_action = "Review the referenced cells and audit findings."
    parts: list[str] = []

    target_finding = (
        findings_by_id.get(request.finding_id)
        if request.finding_id
        else (findings[0] if findings and task in {"explain_finding", "propose_repair"} else None)
    )

    if task in {"explain_execution", "compare_experiments"}:
        executions = exp_data.get("executions", [])
        pairs = exp_data.get("paired_experiments", [])
        if task == "compare_experiments" and (pairs or verifications):
            verification = (
                (pairs[0].get("verification_result") if pairs else None)
                or (verifications[0] if verifications else None)
            )
            if verification:
                comparison = verification.get("comparison", {})
                comparable = comparison.get("comparable", False)
                parts.append(
                    f"Experiment comparability: {'comparable' if comparable else 'not established'}."
                )
                for m in comparison.get("metric_comparisons", []):
                    orig_vals = ", ".join(map(str, m.get("original_values", []))) or "none"
                    corr_vals = ", ".join(map(str, m.get("corrected_values", []))) or "none"
                    delta = (
                        ", ".join(map(str, m.get("deltas", [])))
                        if m.get("comparison_available")
                        else "withheld"
                    )
                    parts.append(
                        f"- Metric `{m.get('name')}`: original=[{orig_vals}], corrected=[{corr_vals}], delta={delta}."
                    )
                for vf in verification.get("findings", []):
                    ref_findings.append(str(vf.get("finding_id")))
                    parts.append(
                        f"- Repair verification for `{vf.get('finding_id')}`: "
                        f"`{vf.get('verification_status_normalized') or vf.get('verification_status')}`."
                    )
                for reason in comparison.get("comparability_reasons", [])[:3]:
                    limitations.append(reason)
                citations.append(
                    {
                        "source_type": "verification_record",
                        "reference": str(verification.get("verification_id", "saved")),
                        "snippet": f"original={verification.get('original_execution_status')}, corrected={verification.get('corrected_execution_status')}",
                    }
                )
                next_action = "Open Verification or Reports to inspect full verification evidence."
            else:
                parts.append(
                    "No completed paired experiment or verification record exists yet to compare original and corrected results."
                )
                next_action = "Run both original and approved corrected notebooks in Experiments first."
        elif executions:
            ex = executions[0]
            parts.append(
                f"Execution `{ex.get('execution_id', '')[:8]}` ({ex.get('notebook_type')}) ended with status `{ex.get('status')}`."
            )
            if ex.get("failed_cell_number"):
                failed_idx = int(ex["failed_cell_number"]) - 1
                ref_cells.append(failed_idx)
                parts.append(f"Failed at Cell {ex['failed_cell_number']}.")
            err = ex.get("error_details") or {}
            if err:
                err_msg = " — ".join(
                    str(v)
                    for v in (err.get("ename"), err.get("evalue"), err.get("message"))
                    if v
                )
                parts.append(f"Recorded error: {err_msg}")
                citations.append(
                    {
                        "source_type": "execution_error",
                        "reference": f"execution:{ex.get('execution_id', '')[:8]}",
                        "snippet": err_msg[:260],
                    }
                )
            next_action = "Check attached execution datasets and cell dependencies in Experiments."
        else:
            parts.append(
                "No execution records exist yet for this notebook. Static analysis does not execute notebook code."
            )
            next_action = "Optionally associate datasets and start an isolated run in Experiments."
    elif task == "explain_finding" and target_finding:
        fid = str(target_finding.get("id"))
        ref_findings.append(fid)
        ref_cells.extend(target_finding.get("cell_indices", []))
        ref_nodes.extend(target_finding.get("related_pipeline_node_ids", []))
        cells_display = ", ".join(f"Cell {i + 1}" for i in ref_cells) or "notebook/dataset context"
        parts.append(
            f"Finding **{target_finding.get('title')}** (`{fid}`, {target_finding.get('severity')} severity, "
            f"{target_finding.get('confidence')} confidence) was detected at {cells_display}."
        )
        if target_finding.get("explanation") or target_finding.get("risk_explanation"):
            parts.append(str(target_finding.get("risk_explanation") or target_finding.get("explanation")))
        if target_finding.get("recommendation"):
            parts.append(f"Recommended correction: {target_finding.get('recommendation')}")
        for ev in target_finding.get("evidence", [])[:3]:
            if isinstance(ev, dict):
                citations.append(
                    {
                        "source_type": "source_evidence",
                        "reference": f"Cell {ev['cell_index'] + 1}:line {ev.get('line')}"
                        if isinstance(ev.get("cell_index"), int)
                        else "dataset",
                        "snippet": str(ev.get("snippet", ""))[:240],
                    }
                )
        limitations.extend(target_finding.get("limitations", [])[:2])
        next_action = "Review the evidence in Leakage Audit or open Repair Center to inspect a correction."
    elif task == "explain_pipeline":
        parts.append(
            f"Pipeline Trace extracted {len(nodes)} recognized operation(s) and {len(edges)} static variable-dependency edge(s) "
            f"across {parsed.get('code_cells', 0)} code cell(s)."
        )
        if nodes:
            stage_summary = ", ".join(
                f"{n.get('operation_name')} (Cell {n.get('cell_index', 0) + 1})"
                for n in nodes[:8]
            )
            parts.append(f"Operations in notebook order: {stage_summary}.")
            ref_nodes.extend(str(n.get("id")) for n in nodes[:5] if n.get("id"))
            ref_cells.extend(n.get("cell_index") for n in nodes[:5] if isinstance(n.get("cell_index"), int))
        flagged = [n for n in nodes if n.get("finding_ids")]
        if flagged:
            parts.append(
                f"{len(flagged)} pipeline node(s) have associated findings: "
                + ", ".join(f"{n.get('operation_name')} (Cell {n.get('cell_index', 0) + 1})" for n in flagged[:5])
                + "."
            )
        unresolved = trace.get("unresolved_references", [])
        if unresolved:
            parts.append(
                f"{len(unresolved)} input variable reference(s) could not be linked to an earlier recognized producer."
            )
        citations.append(
            {
                "source_type": "pipeline_trace",
                "reference": f"{len(nodes)} nodes / {len(edges)} edges",
                "snippet": trace.get("metadata", {}).get("trace_type", "static_source_dependency_graph"),
            }
        )
        next_action = "Click any amber node or edge in Pipeline Trace to inspect its source reference."
    elif request.cell_index is not None and 0 <= request.cell_index < len(parsed.get("cells", [])):
        cell = parsed["cells"][request.cell_index]
        ref_cells.append(request.cell_index)
        cell_ops = [n for n in nodes if n.get("cell_index") == request.cell_index]
        cell_findings = [f for f in findings if request.cell_index in f.get("cell_indices", [])]
        parts.append(
            f"Cell {request.cell_index + 1} (`{cell.get('cell_type')}`) contains {len(cell_ops)} recognized operation(s) "
            f"and {len(cell_findings)} linked finding(s)."
        )
        for op in cell_ops:
            ref_nodes.append(str(op.get("id")))
        for f in cell_findings:
            ref_findings.append(str(f.get("id")))
            parts.append(f"- {f.get('title')}: {f.get('recommendation')}")
        citations.append(
            {
                "source_type": "notebook_cell",
                "reference": f"Cell {request.cell_index + 1}",
                "snippet": str(cell.get("source", ""))[:240],
            }
        )
    else:
        parts.append(
            f"Notebook `{parsed.get('filename')}` has {parsed.get('code_cells', 0)} code cell(s), "
            f"{len(nodes)} traced pipeline operation(s), and {len(findings)} audit finding(s)."
        )
        if findings:
            top = findings[0]
            ref_findings.append(str(top.get("id")))
            ref_cells.extend(top.get("cell_indices", []))
            parts.append(
                f"Highest-attention finding: **{top.get('title')}** ({top.get('severity')} severity). "
                f"{top.get('recommendation', '')}"
            )
        elif parsed.get("code_cells", 0) == 0:
            parts.append("No code cells were detected in this notebook.")
        else:
            parts.append("No supported leakage findings were triggered by the static rules; manual review is still advised.")
        dataset_ctx = context.get("dataset_context")
        if dataset_ctx and dataset_ctx.get("linkage"):
            linkage = dataset_ctx["linkage"]
            parts.append(
                f"Dataset linkage for `{dataset_ctx.get('filename')}`: {linkage.get('status')} — {linkage.get('message')}"
            )
        citations.append(
            {
                "source_type": "notebook_summary",
                "reference": str(parsed.get("filename")),
                "snippet": str(parsed.get("analysis", {}).get("analysis_summary", ""))[:240],
            }
        )

    total_cells = len(parsed.get("cells", []))
    return {
        "answer": " ".join(parts),
        "referenced_cells": _valid_cell_indices(ref_cells, total_cells),
        "referenced_finding_ids": sorted({fid for fid in ref_findings if fid in findings_by_id}),
        "referenced_node_ids": sorted({nid for nid in ref_nodes if any(n.get("id") == nid for n in nodes)}),
        "evidence_citations": citations,
        "grounding_status": "evidence_grounded" if citations or parts else "insufficient_evidence",
        "limitations": list(dict.fromkeys(limitations)),
        "suggested_next_action": next_action,
    }


def _deterministic_proactive(
    tools: CodeTraceToolset,
    context: dict[str, Any],
    max_recommendations: int,
) -> tuple[str, list[dict[str, Any]], list[str]]:
    findings = tools.get_audit_findings()
    repairs = {r.get("finding_id"): r for r in tools.get_repair_details() if r.get("finding_id")}
    trace = tools.get_pipeline_details().get("pipeline_trace", {})
    exp = tools.get_experiment_results()
    dataset_ctx = context.get("dataset_context") or {}

    severity_rank = {"high": 0, "critical": 0, "medium": 1, "low": 2, "informational": 3}
    sorted_findings = sorted(
        findings,
        key=lambda f: severity_rank.get(str(f.get("severity", "low")).lower(), 4),
    )

    recommendations: list[dict[str, Any]] = []
    for f in sorted_findings:
        if len(recommendations) >= max_recommendations:
            break
        fid = str(f.get("id", ""))
        sev = str(f.get("severity", "medium")).lower()
        priority = "high" if sev in {"high", "critical"} else ("medium" if sev == "medium" else "low")
        classification = str(f.get("classification", ""))
        category = (
            "confirmed_source_finding"
            if classification in {"source_evidence", "integrated_dataset_linkage"}
            else "potential_risk"
        )
        repair = repairs.get(fid)
        repair_hint = (
            " An automated Repair Center proposal is available for review."
            if repair and repair.get("repair_status") == AUTOMATICALLY_REPAIRABLE
            else " Review the affected cell(s) or generate an AI-assisted fix proposal for approval."
        )
        recommendations.append(
            {
                "priority": priority,
                "category": category,
                "title": str(f.get("title", "Audit finding")),
                "explanation": str(f.get("risk_explanation") or f.get("explanation") or f.get("description", "")),
                "affected_cells": list(f.get("cell_indices", [])),
                "related_finding_id": fid or None,
                "suggested_action": str(f.get("recommendation", "")).strip() + repair_hint,
                "evidence_basis": (
                    f"CodeTrace {f.get('evidence_type', 'static analysis')} "
                    f"({f.get('confidence', 'medium')} confidence)"
                ),
            }
        )

    if len(recommendations) < max_recommendations and dataset_ctx.get("identifier_candidates"):
        ids = ", ".join(dataset_ctx["identifier_candidates"][:4])
        recommendations.append(
            {
                "priority": "medium",
                "category": "general_best_practice",
                "title": "Confirm entity identifier semantics before splitting",
                "explanation": (
                    f"The linked dataset contains identifier-like column(s) ({ids}). "
                    "If multiple rows belong to the same entity, random splitting can leak entity identity."
                ),
                "affected_cells": [],
                "related_finding_id": None,
                "suggested_action": "Confirm whether rows represent independent records or grouped entities; use GroupShuffleSplit / GroupKFold if generalizing to unseen entities.",
                "evidence_basis": "Dataset profile column-name check (requires human confirmation).",
            }
        )

    if len(recommendations) < max_recommendations and findings and not exp.get("paired_experiments"):
        recommendations.append(
            {
                "priority": "low",
                "category": "general_best_practice",
                "title": "Run an isolated paired comparison after approving repairs",
                "explanation": "Static source analysis cannot confirm runtime metric impact or execution health.",
                "affected_cells": [],
                "related_finding_id": None,
                "suggested_action": "Approve a repair in Repair Center and run original + corrected notebooks in Experiments to verify.",
                "evidence_basis": "No persisted paired experiment exists yet for this notebook.",
            }
        )

    summary = (
        f"Identified {len(findings)} audit finding(s) across {len(trace.get('nodes', []))} traced operation(s); "
        f"prioritized {len(recommendations)} actionable recommendation(s)."
    )
    limitations = [
        "Recommendations distinguish source-evidenced patterns from potential risks and general best practices.",
        "Static analysis does not execute notebook code; runtime behavior requires explicit experiment execution.",
    ]
    return summary, recommendations[:max_recommendations], limitations


def _propose_cell_fix_fallback(
    tools: CodeTraceToolset,
    finding: dict[str, Any] | None,
    cell_index: int | None,
    instruction: str | None,
) -> dict[str, Any] | None:
    """Build a safe, AST-checked candidate fix when no deterministic repair template already succeeded."""
    cells = tools.parsed_notebook.get("cells", [])
    code_cells = {c["index"]: c for c in cells if c.get("cell_type") == "code"}
    rule_id = str(finding.get("rule_id", finding.get("id", ""))) if finding else ""

    if finding:
        repairs = tools.get_repair_details(finding.get("id"))
        if repairs and repairs[0].get("repair_status") == AUTOMATICALLY_REPAIRABLE:
            r = repairs[0]
            return {
                "affected_cells": r["affected_cells"],
                "cell_changes": r["cell_changes"],
                "explanation": r["explanation"],
                "modifications_summary": r.get("reason", "Uses validated Repair Center template."),
                "expected_leakage_effect": f"Addresses `{rule_id}` in static analysis.",
                "remaining_risks": r.get("limitations", []),
            }

    # Case 1: target_column_in_features when X = df[...] appears before y = df[...]
    if rule_id == "target_column_in_features" or (
        finding and "target" in rule_id and "column" in rule_id
    ):
        target_col = None
        target_names = {"y", "target", "targets", "label", "labels", "outcome"}
        for idx, cell in code_cells.items():
            try:
                tree = ast.parse(cell["source"])
            except SyntaxError:
                continue
            for stmt in tree.body:
                if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name):
                    if stmt.targets[0].id.lower() in target_names and isinstance(stmt.value, ast.Subscript):
                        if isinstance(stmt.value.slice, ast.Constant) and isinstance(stmt.value.slice.value, str):
                            target_col = stmt.value.slice.value
        if target_col:
            for idx in finding.get("cell_indices", []) if finding else code_cells:
                cell = code_cells.get(idx)
                if not cell:
                    continue
                src = cell["source"]
                updated = re.sub(
                    rf"""\s*,\s*["']{re.escape(target_col)}["']|["']{re.escape(target_col)}["']\s*,\s*""",
                    "",
                    src,
                )
                if updated != src and target_col in src:
                    return {
                        "affected_cells": [idx],
                        "cell_changes": [
                            {"cell_index": idx, "original_code": src, "corrected_code": updated}
                        ],
                        "explanation": f"Removes the target column `{target_col}` from the feature selection so target values are not passed as model inputs.",
                        "modifications_summary": f"Removed literal column `{target_col}` from feature subscript in Cell {idx + 1}.",
                        "expected_leakage_effect": "Eliminates direct target-column inclusion in features.",
                        "remaining_risks": ["Verify no other derived columns leak target information."],
                    }

    # Case 2: preprocessing_fit_before_split (single-cell or multi-cell fit_transform / fit+transform)
    if rule_id == "preprocessing_fit_before_split":
        target_cells = sorted(set(finding.get("cell_indices", []))) if finding else sorted(code_cells)
        fit_cell_idx = fit_line_idx = transform_line_idx = split_cell_idx = split_line_idx = None
        fit_match = transform_match = fit_transform_match = split_match = None
        for idx in target_cells:
            if idx not in code_cells:
                continue
            lines = code_cells[idx]["source"].splitlines()
            for li, line in enumerate(lines):
                if m := re.match(r"^(\s*)(\w+)\s*=\s*(\w+)\.fit_transform\(\s*(\w+)\s*\)\s*$", line):
                    fit_cell_idx, fit_line_idx, fit_transform_match = idx, li, m
                elif m := re.match(r"^(\s*)(\w+)\.fit\(\s*(\w+)\s*\)\s*$", line):
                    fit_cell_idx, fit_line_idx, fit_match = idx, li, m
                elif m := re.match(r"^(\s*)(\w+)\s*=\s*(\w+)\.transform\(\s*(\w+)\s*\)\s*$", line):
                    transform_line_idx, transform_match = (idx, li), m
                elif m := re.match(
                    r"^(\s*)(\w+)\s*,\s*(\w+)([^=]*)=\s*train_test_split\(\s*(\w+)(.*)$",
                    line,
                ):
                    split_cell_idx, split_line_idx, split_match = idx, li, m

        if split_match is not None and split_cell_idx is not None and split_line_idx is not None:
            indent = split_match.group(1)
            train_var, test_var = split_match.group(2), split_match.group(3)
            rest_lhs, rest_args = split_match.group(4), split_match.group(6)
            split_input = split_match.group(5)

            if fit_transform_match and fit_cell_idx is not None and fit_line_idx is not None:
                scaled_var, scaler_var, raw_var = (
                    fit_transform_match.group(2),
                    fit_transform_match.group(3),
                    fit_transform_match.group(4),
                )
                if scaled_var == split_input:
                    changes = []
                    split_src = code_cells[split_cell_idx]["source"]
                    split_lines = split_src.splitlines()
                    if fit_cell_idx == split_cell_idx:
                        new_lines = list(split_lines)
                        new_lines[split_line_idx] = f"{indent}{train_var}, {test_var}{rest_lhs}= train_test_split({raw_var}{rest_args}"
                        new_lines.insert(split_line_idx + 1, f"{indent}{train_var} = {scaler_var}.fit_transform({train_var})")
                        new_lines.insert(split_line_idx + 2, f"{indent}{test_var} = {scaler_var}.transform({test_var})")
                        del new_lines[fit_line_idx]
                        changes.append({
                            "cell_index": split_cell_idx,
                            "original_code": split_src,
                            "corrected_code": "\n".join(new_lines) + ("\n" if split_src.endswith("\n") else ""),
                        })
                    else:
                        fit_src = code_cells[fit_cell_idx]["source"]
                        fit_lines = fit_src.splitlines()
                        del fit_lines[fit_line_idx]
                        new_fit_src = "\n".join(fit_lines) + ("\n" if fit_src.endswith("\n") and fit_lines else "")
                        new_split_lines = list(split_lines)
                        new_split_lines[split_line_idx] = f"{indent}{train_var}, {test_var}{rest_lhs}= train_test_split({raw_var}{rest_args}"
                        new_split_lines.insert(split_line_idx + 1, f"{indent}{train_var} = {scaler_var}.fit_transform({train_var})")
                        new_split_lines.insert(split_line_idx + 2, f"{indent}{test_var} = {scaler_var}.transform({test_var})")
                        changes.append({
                            "cell_index": fit_cell_idx,
                            "original_code": fit_src,
                            "corrected_code": new_fit_src or "# Scaler initialized; fitted after split below.",
                        })
                        changes.append({
                            "cell_index": split_cell_idx,
                            "original_code": split_src,
                            "corrected_code": "\n".join(new_split_lines) + ("\n" if split_src.endswith("\n") else ""),
                        })
                    return {
                        "affected_cells": [c["cell_index"] for c in changes],
                        "cell_changes": changes,
                        "explanation": f"Moves `{scaler_var}.fit_transform(...)` after `train_test_split(...)` so preprocessing learns parameters from `{train_var}` only.",
                        "modifications_summary": f"Split `{raw_var}` before fitting `{scaler_var}` and applied `.transform({test_var})`.",
                        "expected_leakage_effect": "Prevents held-out test statistics from influencing preprocessing parameters.",
                        "remaining_risks": ["Verify downstream references to scaled variables remain consistent."],
                    }

            if (
                fit_match
                and transform_match
                and fit_cell_idx == split_cell_idx
                and transform_line_idx is not None
                and transform_line_idx[0] == split_cell_idx
                and fit_line_idx is not None
                and fit_match.group(2) == transform_match.group(3)
                and transform_match.group(2) == split_input
                and fit_line_idx < transform_line_idx[1] < split_line_idx
            ):
                scaler_var = fit_match.group(2)
                raw_var = fit_match.group(3)
                src = code_cells[split_cell_idx]["source"]
                lines = src.splitlines()
                new_lines = list(lines)
                new_lines[split_line_idx] = f"{indent}{train_var}, {test_var}{rest_lhs}= train_test_split({raw_var}{rest_args}"
                new_lines.insert(split_line_idx + 1, f"{indent}{scaler_var}.fit({train_var})")
                new_lines.insert(split_line_idx + 2, f"{indent}{train_var} = {scaler_var}.transform({train_var})")
                new_lines.insert(split_line_idx + 3, f"{indent}{test_var} = {scaler_var}.transform({test_var})")
                del new_lines[transform_line_idx[1]]
                del new_lines[fit_line_idx]
                corrected = "\n".join(new_lines) + ("\n" if src.endswith("\n") else "")
                return {
                    "affected_cells": [split_cell_idx],
                    "cell_changes": [{"cell_index": split_cell_idx, "original_code": src, "corrected_code": corrected}],
                    "explanation": f"Moves `{scaler_var}.fit(...)` and `.transform(...)` after `train_test_split(...)` so parameters fit only on `{train_var}`.",
                    "modifications_summary": f"Split `{raw_var}` before fitting `{scaler_var}` and transformed `{train_var}` and `{test_var}` separately.",
                    "expected_leakage_effect": "Prevents held-out test records from influencing preprocessing parameters.",
                    "remaining_risks": ["Verify downstream references to transformed variables match."],
                }

    # Case 3: random_split_for_forecasting -> enforce shuffle=False on train_test_split
    if rule_id == "random_split_for_forecasting":
        for idx in (finding.get("cell_indices", []) if finding else []):
            cell = code_cells.get(idx)
            if not cell:
                continue
            src = cell["source"]
            if "train_test_split(" in src and "shuffle" not in src:
                corrected = re.sub(
                    r"(train_test_split\([^)]*)\)",
                    r"\1, shuffle=False)",
                    src,
                    count=1,
                )
                if corrected != src:
                    return {
                        "affected_cells": [idx],
                        "cell_changes": [
                            {"cell_index": idx, "original_code": src, "corrected_code": corrected}
                        ],
                        "explanation": "Sets `shuffle=False` on `train_test_split` so observations are partitioned in chronological sequence rather than shuffled randomly.",
                        "modifications_summary": f"Added `shuffle=False` to `train_test_split` in Cell {idx + 1}.",
                        "expected_leakage_effect": "Prevents random mixing of past and future timestamps during splitting.",
                        "remaining_risks": ["Confirm the DataFrame is already sorted chronologically by the authoritative timestamp before splitting."],
                    }

    # Case 4: test_data_used_for_fit or evaluation_on_training_data
    if rule_id == "test_data_used_for_fit":
        for idx in (finding.get("cell_indices", []) if finding else []):
            cell = code_cells.get(idx)
            if not cell:
                continue
            src = cell["source"]
            corrected = re.sub(r"\.fit\(\s*([Xx])_test\s*,\s*([Yy])_test", r".fit(\1_train, \2_train", src)
            if corrected != src:
                return {
                    "affected_cells": [idx],
                    "cell_changes": [{"cell_index": idx, "original_code": src, "corrected_code": corrected}],
                    "explanation": "Fits the model on `X_train, y_train` instead of test-split variables.",
                    "modifications_summary": f"Replaced test variables with training variables in `.fit(...)` in Cell {idx + 1}.",
                    "expected_leakage_effect": "Prevents direct model fitting on held-out test records.",
                    "remaining_risks": ["Verify `X_train` and `y_train` exist earlier in notebook execution."],
                }

    if rule_id == "evaluation_on_training_data":
        for idx in (finding.get("cell_indices", []) if finding else []):
            cell = code_cells.get(idx)
            if not cell:
                continue
            src = cell["source"]
            corrected = re.sub(r"\b([Xx])_train\b", r"\1_test", src)
            corrected = re.sub(r"\b([Yy])_train\b", r"\1_test", corrected)
            if corrected != src:
                return {
                    "affected_cells": [idx],
                    "cell_changes": [{"cell_index": idx, "original_code": src, "corrected_code": corrected}],
                    "explanation": "Switches evaluation arguments from training partition variables to held-out test partition variables.",
                    "modifications_summary": f"Updated evaluation call to use test variables in Cell {idx + 1}.",
                    "expected_leakage_effect": "Reports evaluation performance on held-out test data rather than training data.",
                    "remaining_risks": ["Confirm predictions evaluated against `y_test` were computed on `X_test`."],
                }

    # Case 5: explicit cell instruction mentioning a column or shuffle=False
    if cell_index is not None and cell_index in code_cells and instruction:
        src = code_cells[cell_index]["source"]
        match_drop = re.search(r"remove\s+(?:column\s+)?['\"]?([A-Za-z0-9_]+)['\"]?", instruction, re.I)
        if match_drop:
            col = match_drop.group(1)
            updated = re.sub(
                rf"""\s*,\s*["']{re.escape(col)}["']|["']{re.escape(col)}["']\s*,\s*""",
                "",
                src,
            )
            if updated != src and col in src:
                return {
                    "affected_cells": [cell_index],
                    "cell_changes": [{"cell_index": cell_index, "original_code": src, "corrected_code": updated}],
                    "explanation": f"Removes column `{col}` from Cell {cell_index + 1} as requested.",
                    "modifications_summary": f"Removed `{col}` in Cell {cell_index + 1}.",
                    "expected_leakage_effect": "Excludes the specified column from the affected expression.",
                    "remaining_risks": ["Verify downstream feature expectations match."],
                }

    return None


class CodeTraceAgent:
    """State-managed AI agent orchestrating CodeTrace tools, provider inference, validation, and approval."""

    def __init__(
        self,
        store: ExecutionStore,
        provider: AgentInferenceProvider | None = None,
        config: AIConfig | None = None,
    ) -> None:
        self.store = store
        self.config = config or load_ai_config()
        self.provider = provider or HuggingFaceInferenceProvider(self.config)

    def _check_budget(self, notebook_id: str) -> None:
        used = self.store.count_agent_requests(notebook_id)
        if used >= self.config.max_requests_per_notebook:
            raise AgentRateLimitError(
                f"AI request limit ({self.config.max_requests_per_notebook} per notebook) reached."
            )

    def _can_call_external(self, allow_external_inference: bool) -> bool:
        return (
            self.config.is_configured
            and (allow_external_inference or self.config.allow_external_by_default)
        )

    async def ask(
        self,
        notebook_id: str,
        access_token: str,
        request: AgentAskRequest,
    ) -> AgentAskResponse:
        self._check_budget(notebook_id)
        tools = CodeTraceToolset(self.store, notebook_id, access_token)
        task = _infer_task(request)
        context = tools.get_notebook_context(
            task=task,
            section=request.section,
            finding_id=request.finding_id,
            cell_index=request.cell_index,
            execution_id=request.execution_id,
            pair_id=request.pair_id,
        )

        external_used = False
        provider_status: str = "deterministic_fallback"
        model_name = "codetrace-deterministic"
        fallback_reason: str | None = None
        payload: dict[str, Any] | None = None

        if self._can_call_external(request.allow_external_inference):
            system_prompt = (
                "You are the CodeTrace ML Notebook Audit Assistant. Answer ONLY using the provided "
                "CodeTrace notebook context, findings, pipeline trace, execution logs, and verification records. "
                "Never invent cell numbers, findings, metrics, or verification outcomes. If evidence is missing, state so. "
                "Return valid JSON ONLY with keys: answer (string), referenced_cells (list of 0-based ints), "
                "referenced_finding_ids (list of strings), referenced_node_ids (list of strings), "
                "evidence_citations (list of {source_type, reference, snippet}), "
                "grounding_status ('evidence_grounded' or 'insufficient_evidence'), "
                "limitations (list of strings), suggested_next_action (string)."
            )
            user_prompt = (
                f"Section: {request.section}\n"
                f"Question: {request.question}\n\n"
                f"Context:\n{context}"
            )
            try:
                raw = await self.provider.complete_json(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                )
                total_cells = len(tools.parsed_notebook.get("cells", []))
                valid_finding_ids = {str(f.get("id")) for f in tools.get_audit_findings() if f.get("id")}
                valid_node_ids = {
                    str(n.get("id"))
                    for n in tools.get_pipeline_details().get("pipeline_trace", {}).get("nodes", [])
                    if n.get("id")
                }
                raw["referenced_cells"] = _valid_cell_indices(raw.get("referenced_cells", []), total_cells)
                raw["referenced_finding_ids"] = [
                    fid for fid in raw.get("referenced_finding_ids", []) if fid in valid_finding_ids
                ]
                raw["referenced_node_ids"] = [
                    nid for nid in raw.get("referenced_node_ids", []) if nid in valid_node_ids
                ]
                if not isinstance(raw.get("answer"), str) or not raw["answer"].strip():
                    raise AIResponseValidationError("Model response lacked an answer string.")
                payload = raw
                external_used = True
                provider_status = (
                    self.config.provider
                    if self.config.provider in {"huggingface", "openai_compatible"}
                    else "huggingface"
                )
                model_name = self.config.model
            except (AIProviderUnavailableError, AIResponseValidationError, Exception) as error:
                fallback_reason = f"{error} Showing local evidence-grounded analysis instead."

        if payload is None:
            payload = _deterministic_ask(tools, context, request, task)

        response = AgentAskResponse(
            interaction_id=str(uuid.uuid4()),
            notebook_id=notebook_id,
            section=request.section,
            question=request.question,
            answer=payload["answer"],
            referenced_cells=payload.get("referenced_cells", []),
            referenced_finding_ids=payload.get("referenced_finding_ids", []),
            referenced_node_ids=payload.get("referenced_node_ids", []),
            evidence_citations=[
                AgentEvidenceCitation(**item)
                for item in payload.get("evidence_citations", [])
                if isinstance(item, dict) and item.get("source_type") and item.get("reference")
            ],
            grounding_status=payload.get("grounding_status", "evidence_grounded"),
            limitations=payload.get("limitations", []),
            suggested_next_action=payload.get("suggested_next_action", ""),
            provider_status=provider_status,  # type: ignore[arg-type]
            model=model_name,
            external_inference_used=external_used,
            notice=_effective_notice(self.config, request.allow_external_inference, fallback_reason),
        )
        self.store.save_agent_interaction(
            notebook_id, request.section, request.question, response.model_dump()
        )
        return response

    async def proactive_recommendations(
        self,
        notebook_id: str,
        access_token: str,
        request: AgentProactiveRequest,
    ) -> AgentProactiveResponse:
        tools = CodeTraceToolset(self.store, notebook_id, access_token)
        context = tools.get_notebook_context(task="proactive", section="summary")
        total_cells = len(tools.parsed_notebook.get("cells", []))
        valid_finding_ids = {str(f.get("id")) for f in tools.get_audit_findings() if f.get("id")}

        external_used = False
        provider_status: str = "deterministic_fallback"
        model_name = "codetrace-deterministic"
        fallback_reason: str | None = None
        summary: str | None = None
        recommendations: list[AgentRecommendation] | None = None
        limitations: list[str] = []

        if self._can_call_external(request.allow_external_inference):
            system_prompt = (
                "You are the CodeTrace ML Notebook Reviewer. Generate prioritized, notebook-specific "
                "recommendations strictly grounded in the provided audit findings, pipeline trace, and dataset context. "
                "Distinguish confirmed source findings ('confirmed_source_finding'), potential risks ('potential_risk'), "
                "and general best practices ('general_best_practice'). Never include unrelated generic advice. "
                "Return JSON ONLY with keys: summary (string), limitations (list of strings), recommendations (list of "
                "{priority: 'high'|'medium'|'low', category: 'confirmed_source_finding'|'potential_risk'|'general_best_practice', "
                "title, explanation, affected_cells: list[int], related_finding_id: str|null, suggested_action, evidence_basis})."
            )
            user_prompt = f"Max recommendations: {request.max_recommendations}\nContext:\n{context}"
            try:
                raw = await self.provider.complete_json(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                )
                raw_recs = raw.get("recommendations", [])
                if not isinstance(raw_recs, list):
                    raise AIResponseValidationError("recommendations must be a list.")
                parsed_recs: list[AgentRecommendation] = []
                for item in raw_recs[: request.max_recommendations]:
                    if not isinstance(item, dict):
                        continue
                    item["affected_cells"] = _valid_cell_indices(
                        item.get("affected_cells", []), total_cells
                    )
                    if item.get("related_finding_id") not in valid_finding_ids:
                        item["related_finding_id"] = None
                    parsed_recs.append(AgentRecommendation(**item))
                if not parsed_recs and tools.get_audit_findings():
                    raise AIResponseValidationError("Model omitted detected audit findings.")
                summary = str(raw.get("summary") or "Proactive review completed.")
                limitations = [str(l) for l in raw.get("limitations", []) if isinstance(l, str)]
                recommendations = parsed_recs
                external_used = True
                provider_status = (
                    self.config.provider
                    if self.config.provider in {"huggingface", "openai_compatible"}
                    else "huggingface"
                )
                model_name = self.config.model
            except (AIProviderUnavailableError, AIResponseValidationError, Exception) as error:
                fallback_reason = f"{error} Showing local evidence-grounded recommendations instead."

        if recommendations is None:
            summary, recs_dicts, limitations = _deterministic_proactive(
                tools, context, request.max_recommendations
            )
            recommendations = [AgentRecommendation(**item) for item in recs_dicts]

        return AgentProactiveResponse(
            notebook_id=notebook_id,
            summary=summary or "Proactive review completed.",
            recommendations=recommendations,
            provider_status=provider_status,  # type: ignore[arg-type]
            model=model_name,
            external_inference_used=external_used,
            limitations=limitations,
            notice=_effective_notice(self.config, request.allow_external_inference, fallback_reason),
        )

    async def propose_repair(
        self,
        notebook_id: str,
        access_token: str,
        request: AgentProposeRepairRequest,
    ) -> AgentRepairProposalResponse:
        self._check_budget(notebook_id)
        tools = CodeTraceToolset(self.store, notebook_id, access_token)
        findings = tools.get_audit_findings()
        finding = next(
            (f for f in findings if f.get("id") == request.finding_id),
            None,
        ) if request.finding_id else (findings[0] if findings else None)

        context = tools.get_notebook_context(
            task="propose_repair",
            section="repairs",
            finding_id=finding.get("id") if finding else request.finding_id,
            cell_index=request.cell_index,
        )

        external_used = False
        provider_status: str = "deterministic_fallback"
        model_name = "codetrace-deterministic"
        fallback_reason: str | None = None
        candidate: dict[str, Any] | None = None
        validation: dict[str, Any] | None = None
        cells_by_index = {c["index"]: c for c in tools.parsed_notebook.get("cells", [])}

        if self._can_call_external(request.allow_external_inference):
            system_prompt = (
                "You are the CodeTrace Repair Proposal Assistant. Generate a minimal, safe cell-level edit "
                "that fixes ONLY the specified issue without altering unrelated logic. Never emit whole-notebook rewrites. "
                "Return JSON ONLY with keys: affected_cells (list of 0-based ints), "
                "cell_changes (list of {cell_index: int, corrected_code: str}), "
                "explanation (str), modifications_summary (str), expected_leakage_effect (str), remaining_risks (list[str])."
            )
            user_prompt = (
                f"Target finding_id: {request.finding_id}\n"
                f"Target cell_index: {request.cell_index}\n"
                f"Instruction: {request.instruction or 'Propose a safe minimal correction.'}\n\n"
                f"Context:\n{context}"
            )
            try:
                raw = await self.provider.complete_json(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                )
                changes_in = raw.get("cell_changes", [])
                if not isinstance(changes_in, list) or not changes_in:
                    raise AIResponseValidationError("Model response returned no cell_changes.")
                normalized_changes = []
                for change in changes_in:
                    if not isinstance(change, dict) or not isinstance(change.get("cell_index"), int):
                        raise AIResponseValidationError("Invalid cell_change entry.")
                    idx = change["cell_index"]
                    if idx not in cells_by_index:
                        raise AIResponseValidationError(f"Unknown cell_index {idx}.")
                    normalized_changes.append(
                        {
                            "cell_index": idx,
                            "original_code": cells_by_index[idx]["source"],
                            "corrected_code": str(change.get("corrected_code", "")),
                        }
                    )
                validation = tools.validate_repair_candidate(
                    normalized_changes,
                    target_finding_rule=finding.get("rule_id") if finding else None,
                )
                if not validation["passed"]:
                    raise AIResponseValidationError(
                        "Proposed AI edit failed Repair Center validation: "
                        + "; ".join(validation["errors"])
                    )
                candidate = {
                    "affected_cells": [c["cell_index"] for c in normalized_changes],
                    "cell_changes": normalized_changes,
                    "explanation": str(raw.get("explanation", "")),
                    "modifications_summary": str(raw.get("modifications_summary", "")),
                    "expected_leakage_effect": str(raw.get("expected_leakage_effect", "")),
                    "remaining_risks": [str(r) for r in raw.get("remaining_risks", []) if isinstance(r, str)],
                }
                external_used = True
                provider_status = (
                    self.config.provider
                    if self.config.provider in {"huggingface", "openai_compatible"}
                    else "huggingface"
                )
                model_name = self.config.model
            except (AIProviderUnavailableError, AIResponseValidationError, RepairError, Exception) as error:
                fallback_reason = f"{error} Using validated local proposal fallback."

        if candidate is None:
            candidate = _propose_cell_fix_fallback(
                tools, finding, request.cell_index, request.instruction
            )
            if candidate is None:
                raise AgentProposalError(
                    "No safe, syntax-validated automatic correction could be constructed for this finding/cell with the available static evidence. Review and edit the notebook manually."
                )
            validation = tools.validate_repair_candidate(
                candidate["cell_changes"],
                target_finding_rule=finding.get("rule_id") if finding else None,
            )
            if not validation["passed"]:
                raise AgentProposalError(
                    "Generated repair candidate failed static validation: "
                    + "; ".join(validation.get("errors", []))
                )

        proposal_id = f"ai-repair-{uuid.uuid4().hex[:12]}"
        changes = candidate["cell_changes"]
        response = AgentRepairProposalResponse(
            proposal_id=proposal_id,
            notebook_id=notebook_id,
            status="pending_approval",
            finding_id=finding.get("id") if finding else request.finding_id,
            affected_cells=candidate["affected_cells"],
            cell_changes=[AgentCellChange(**c) for c in changes],
            original_code="\n\n".join(c["original_code"] for c in changes),
            corrected_code="\n\n".join(c["corrected_code"] for c in changes),
            explanation=candidate["explanation"],
            modifications_summary=candidate["modifications_summary"],
            expected_leakage_effect=candidate["expected_leakage_effect"],
            remaining_risks=candidate.get("remaining_risks", []),
            approval_required=True,
            validation=validation or {},
            corrected_notebook_id=None,
            provider_status=provider_status,  # type: ignore[arg-type]
            model=model_name,
            external_inference_used=external_used,
            notice=_effective_notice(self.config, request.allow_external_inference, fallback_reason),
        )
        self.store.save_agent_proposal(notebook_id, response.model_dump())
        return response

    def decide_repair_proposal(
        self,
        notebook_id: str,
        proposal_id: str,
        access_token: str,
        decision: AgentProposalDecisionRequest,
    ) -> tuple[dict[str, Any], bytes | None, str | None]:
        original_record = self.store.get_notebook_for_repair(notebook_id, access_token)
        if original_record is None:
            raise AgentProposalError("The original notebook was not found or is not accessible.")
        proposal = self.store.get_agent_proposal(proposal_id, notebook_id, access_token)
        if proposal is None:
            raise AgentProposalError("The repair proposal was not found.")
        if proposal["status"] != "pending_approval":
            raise AgentProposalError(f"This proposal has already been {proposal['status']}.")

        if decision.decision == "rejected":
            self.store.update_agent_proposal_status(proposal_id, notebook_id, "rejected")
            proposal["status"] = "rejected"
            return proposal, None, None

        tools = CodeTraceToolset(self.store, notebook_id, access_token)
        findings = {str(f.get("id")): f for f in tools.get_audit_findings() if f.get("id")}
        finding = findings.get(str(proposal.get("finding_id"))) if proposal.get("finding_id") else None
        rule_id = str(finding.get("rule_id", finding.get("id"))) if finding else None

        corrected_content, corrected_filename, validation = generate_ai_corrected_notebook(
            bytes(original_record["content"]),
            original_record["filename"],
            proposal["cell_changes"],
            target_finding_rule=rule_id,
            research_objective=original_record.get("research_objective"),
        )
        repair_manifest = {
            "source": "ai_assisted_repair",
            "repair": {
                "repair_id": proposal_id,
                "finding_id": proposal.get("finding_id") or proposal_id,
                "finding_category": (finding or {}).get("category", "ai_assisted"),
                "finding_title": (finding or {}).get("title", "AI-assisted repair proposal"),
                "repair_status": AUTOMATICALLY_REPAIRABLE,
                "affected_cells": proposal["affected_cells"],
                "cell_changes": proposal["cell_changes"],
                "explanation": proposal["explanation"],
                "limitations": proposal.get("remaining_risks", []),
            },
            "finding": finding
            or {
                "id": proposal_id,
                "rule_id": "ai_assisted_repair",
                "category": "ai_assisted",
                "title": "User-approved AI correction",
                "cell_indices": proposal["affected_cells"],
                "source_refs": [{"cell_index": i, "line": None} for i in proposal["affected_cells"]],
                "evidence": [],
            },
        }
        corrected_id = self.store.create_corrected_notebook(
            original_record,
            corrected_filename,
            corrected_content,
            [repair_manifest],
        )
        self.store.update_agent_proposal_status(
            proposal_id, notebook_id, "approved", corrected_notebook_id=corrected_id
        )
        proposal["status"] = "approved"
        proposal["corrected_notebook_id"] = corrected_id
        proposal["validation"] = validation
        return proposal, corrected_content, corrected_filename

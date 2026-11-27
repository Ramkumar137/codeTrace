# CodeTrace: Novelty and Research Roadmap for Leakage Detection

## 1. Purpose

This document explains what CodeTrace already provides, what can reasonably be
presented as current novelty, and what must be added before it can be described
as an autonomous or agent-based leakage detector.

It should be used to plan the next implementation and to prepare a paper or
prototype demonstration. It does not claim that any proposed feature is already
implemented.

## 2. Existing System

CodeTrace is an evidence-oriented Jupyter notebook audit system. It combines
static source analysis, pipeline reconstruction, repair proposals, controlled
execution, verification, and report generation.

The application already includes:

- Jupyter Notebook v4 validation and source extraction
- Imports, dataset references, assignments, preprocessing, splits, models, and
  evaluation operation extraction
- Variable-lineage reconstruction across code cells
- A variable-and-operation pipeline graph
- Source-linked leakage and evaluation findings
- Confidence, severity, evidence, impact, recommendation, and limitation fields
- Objective-aware temporal and forecasting checks
- Exact-row, identifier, and group overlap analysis for uploaded train/test CSV
  files
- Experiment-history fingerprints and repeated test-selection warnings
- Narrow deterministic repair templates
- Separate original and corrected notebook artifacts
- Human approval of corrected notebook generation
- Docker-isolated notebook execution with no network access
- CPU, memory, process, output, and timeout limits
- Original/corrected paired execution
- Metric extraction and before/after metric comparison
- Static and execution evidence verification
- HTML, PDF, and JSON evidence reports
- Synthetic benchmark fixtures and a benchmark report

The central implementation areas are:

- [main.py](/k:/kavin/CodeTrace/backend/app/main.py)
- [notebook_analyzer.py](/k:/kavin/CodeTrace/backend/app/services/notebook_analyzer.py)
- [variable_lineage.py](/k:/kavin/CodeTrace/backend/app/services/variable_lineage.py)
- [pipeline_trace.py](/k:/kavin/CodeTrace/backend/app/services/pipeline_trace.py)
- [detection_engine.py](/k:/kavin/CodeTrace/backend/app/services/detection_engine.py)
- [repair_engine.py](/k:/kavin/CodeTrace/backend/app/services/repair_engine.py)
- [docker_runner.py](/k:/kavin/CodeTrace/backend/app/services/docker_runner.py)
- [verification_engine.py](/k:/kavin/CodeTrace/backend/app/services/verification_engine.py)
- [benchmark_evaluator.py](/k:/kavin/CodeTrace/backend/app/services/benchmark_evaluator.py)

## 3. Existing Novel Contributions

CodeTrace can currently demonstrate these contributions:

### 3.1 Source-grounded pipeline reconstruction

The system builds a source-linked pipeline instead of treating leakage as an
isolated keyword or package call. Operations are associated with variables,
affected cells, source code, and downstream model-evaluation operations.

### 3.2 Evidence rather than binary classification

Each finding distinguishes:

- Severity
- Confidence
- Source evidence
- Impact
- Recommendation
- Known limitations
- Whether manual review is required

This is more informative than a single leakage label.

### 3.3 Conservative repair

Repair generation is template-based and only activates for supported source
patterns. The original notebook remains unchanged. Conflict checking and syntax
validation occur before a corrected artifact is generated.

### 3.4 Static correction and runtime verification are separated

CodeTrace does not claim that a passing repair proves safety. It separately
records:

1. Original static findings.
2. Approved source edits.
3. Corrected static analysis.
4. Original execution evidence.
5. Corrected execution evidence.
6. Metric and setup comparability.
7. Remaining uncertainties.

### 3.5 End-to-end evidence trail

The application stores notebook and dataset versions, execution artifacts,
paired experiments, verification records, and report artifacts. This allows a
reviewer to inspect why a result was produced.

### 3.6 Group, temporal, and experiment-history awareness

The prototype supports:

- Explicit train/test row and group overlap
- Temporal objectives and selected forecasting patterns
- Dataset fingerprints
- Repeated test-selection detection

These features help distinguish data leakage from simple linting and generic
code-quality warnings.

## 4. Novel Opportunity Beyond Leakage Detector 2.0

Leakage Detector 2.0 or another comparable leakage detector can be used as a
baseline for identifying notebook issues. CodeTrace should present novelty as
an **end-to-end leakage-audit lifecycle**, not merely as a second detector.

A defensible novel system statement is:

> CodeTrace combines evidence-grounded static pipeline analysis, conservative
> repair generation, isolated paired execution, metric comparison, verification,
> and immutable evidence export into a single review-first workflow.

The strongest research novelty should be demonstrated experimentally:

| Capability | Leakage detector baseline | CodeTrace target |
|---|---|---|
| Finding detection | Issue labels | Labels with source evidence and uncertainty |
| Pipeline context | Local or package-specific checks | Cross-cell variable and operation lineage |
| Repair | Suggestion or no repair | Validated separate corrected notebook |
| Execution | Optional or absent | Original/corrected Docker-isolated pair |
| Verification | Finding removed | Static and runtime evidence independently checked |
| Group/privacy context | Limited | Explicit row, ID, group, and temporal checks |
| Experiment history | Usually absent | Dataset fingerprint and repeated test-selection analysis |
| Evidence | Warning text | HTML, PDF, and JSON evidence trail |

No comparative claim should be made until independently authored notebooks and
reviewed baselines are evaluated.

## 5. Features Missing for Full Agentic Automation

The application is not yet a fully agentic repair system. A model has not been
added because deterministic detection and repair are already safer and more
predictable.

The missing orchestrator should perform:

```text
Detect
  -> Plan repair
  -> Generate candidate
  -> Validate notebook
  -> Re-run static analysis
  -> Run original and corrected notebooks
  -> Compare evidence and metrics
  -> Ask for approval or stop
  -> Generate an audit report
```

### 5.1 Agent workflow service

Add a service such as `backend/app/services/repair_agent.py` with:

- Detection tool
- Repair tool
- Static validation tool
- Re-analysis tool
- Docker execution tool
- Metric comparison tool
- Report-generation tool
- Explicit stop conditions
- A bounded attempt limit

The agent should orchestrate the existing services rather than duplicate their
logic.

### 5.2 LLM integration

The LLM should be optional and provider-neutral. It is suitable for:

- Explaining complex findings
- Handling unsupported source patterns
- Proposing a candidate repair
- Choosing among pre-approved repair strategies
- Summarizing verification evidence

The LLM must not be the detector, safety validator, or sole source of truth.

A provider-neutral interface could be:

```python
class RepairProvider(Protocol):
    async def propose_repair(
        self,
        finding: dict,
        notebook_source: str,
        constraints: dict,
    ) -> dict:
        ...
```

The model response should use strict structured JSON:

- `finding_id`
- `affected_cells`
- `source_edits`
- `explanation`
- `reasoning_summary`
- `required_imports`
- `expected_leakage_effect`
- `remaining_risks`
- `confidence`
- `approval_required`

Free-form source replacement should not be accepted directly.

### 5.3 Agent API

Add an agent workflow API:

```text
POST /api/notebooks/{notebook_id}/agent/analyze
POST /api/notebooks/{notebook_id}/agent/propose
POST /api/notebooks/{notebook_id}/agent/approve
POST /api/notebooks/{notebook_id}/agent/run
POST /api/notebooks/{notebook_id}/agent/verify
GET  /api/notebooks/{notebook_id}/agent/status
```

Each action should return explicit state and preserve a traceable audit log.

### 5.4 Agent session persistence

Persist one agent session containing:

- Session ID
- Original notebook ID
- Detected finding IDs
- Proposed repair IDs
- Human approval or rejection
- Corrected notebook ID
- Execution IDs
- Static re-analysis result
- Verification result
- Metric comparison
- Attempt number
- Final status
- Timestamp

### 5.5 Unsupported repair path

For findings without a deterministic template:

1. An LLM may propose a candidate.
2. A machine-readable diff is required.
3. Notebook JSON and Python syntax are validated.
4. Only affected cells may be changed.
5. Static analysis must confirm that the supported finding is addressed.
6. The result must receive human approval.
7. Docker execution must establish runtime evidence.
8. The user receives a partial or inconclusive verification when evidence is
   insufficient.

## 6. Novel Feature Priorities

### Priority 1: Agentic evidence loop

Implementation priority:

1. Deterministic repair agent with no model.
2. Single-session orchestration and persisted state.
3. Frontend agent status view.
4. Automatic original/corrected paired execution after approval.
5. Terminal verification and evidence report.

This converts existing components into a complete workflow.

### Priority 2: LLM-assisted repair for unsupported findings

Only add this after the deterministic loop is stable.

Requirements:

- Strict repair schema
- Allowed edit scope
- Syntax and conflict validation
- Static re-analysis
- Human approval
- Maximum attempts
- Provider-neutral configuration

### Priority 3: Expanded metric verification

Current metric extraction handles a bounded set of explicitly labeled values.
Add support for:

- Notebook-selected metric specifications
- Cross-validation means and standard deviations
- Confusion-matrix-derived metrics
- Multiple metrics and repeated runs
- Confidence intervals
- Random seed comparisons
- Statistical significance with appropriate replication

A metric increase must be labeled descriptive until comparability and replication
are established.

### Priority 4: Independent benchmark

Build a benchmark with independently authored and human-reviewed cases:

- Leakage-positive notebooks
- Leakage-negative clean notebooks
- Ambiguous notebooks
- Mixed leakage patterns
- Temporal leakage
- Group/entity leakage
- Target leakage
- Preprocessing leakage
- Test contamination
- Repairable and non-repairable findings

Report at least:

- Precision
- Recall
- F1
- False-positive rate
- False-negative rate
- Repair applicability
- Repair success
- Verification accuracy
- Runtime false improvement rate
- Inter-reviewer agreement

Do not evaluate repair success only by "finding removed." Compare it with:

- Notebook validity
- Re-analysis
- Successful execution
- Preserved intended behavior
- Metric comparability
- Residual findings

### Priority 5: Stronger runtime tracing

Static analysis should remain the first step. Later work could collect:

- Runtime split membership
- Preprocessing fit/transform calls
- Model input variables
- Evaluation dataset membership
- Rolling and future-window construction
- Repeated test-set selections

Runtime tracing must remain separate from static evidence and must not treat
successful execution as proof of no leakage.

## 7. Proposed Paper Contribution

A defensible paper title is:

> CodeTrace: Evidence-Grounded Detection, Repair, Execution, and Verification of
> Data Leakage in Machine-Learning Notebooks

The main argument would be:

> A notebook leakage tool should not stop at detection. It should reconstruct
> the workflow, classify evidence quality, generate only reviewable repairs,
> preserve the original, execute original/corrected pairs in isolation, and
> report uncertainty rather than converting warnings into absolute claims.

The experimental evaluation should compare CodeTrace against a leakage detector
baseline and a repair baseline:

| Experiment | Measurement |
|---|---|
| Detection | Precision, recall, F1, false positives, false negatives |
| Localization | Source-cell and variable accuracy |
| Repair | Valid notebook, repair success, residual findings |
| Execution | Success, timeout, failure, isolation |
| Verification | Verified, partial, inconclusive, failed |
| Metrics | Before/after deltas under comparable conditions |
| Usability | Time to review, correction effort, reviewer agreement |
| Safety | Original preservation, unauthorized edits, unverified repair |

## 8. Claims to Avoid Before Validation

Do not state the following without new experiments:

- CodeTrace is 100% accurate.
- A passing repaired notebook is leakage-free.
- A metric decrease or increase proves a repair caused or removed leakage.
- LLM-generated repairs are correct.
- A clean static graph proves correct runtime data flow.
- The current eight-fixture benchmark represents real-world performance.
- CodeTrace is currently a complete autonomous agent.

## 9. Academic Novelty Conclusion

The strongest current novelty is the combination of:

```text
Static pipeline evidence
+ Conservative source repair
+ Human approval
+ Docker-isolated paired execution
+ Independent verification
+ Comparable metric analysis
+ Auditable report artifacts
```

The next innovation is to orchestrate these components as a bounded agent:

```text
Agent planning
+ Deterministic tools
+ Optional LLM proposals
+ Hard validation gates
+ Human-in-the-loop approval
+ Evidence-based termination
```

This is more defensible than presenting CodeTrace as an AI model that directly
detects leakage. The model is optional. The evidence workflow and verification
discipline are the core system.

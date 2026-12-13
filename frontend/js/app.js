/**
 * CodeTrace notebook upload and API-health indicator.
 */

const API_BASE_URL = "http://127.0.0.1:8000";
const HEALTH_CHECK_INTERVAL_MS = 15_000;
const GENERIC_UPLOAD_ERROR = "Something went wrong. Please try again later.";
const healthIndicator = document.getElementById("api-health-indicator");
const uploadForm = document.getElementById("upload-form");
const uploadStage = document.getElementById("upload-stage");
const notebookFile = document.getElementById("notebook-file");
const integratedDatasetFile = document.getElementById("integrated-dataset-file");
const uploadBtn = document.getElementById("upload-btn");
const uploadMessage = document.getElementById("upload-message");
const integratedAnalysisSummary = document.getElementById("integrated-analysis-summary");
const integratedAnalysisDetails = document.getElementById("integrated-analysis-details");
const integratedAnalysisFindings = document.getElementById("integrated-analysis-findings");
const notebookSummary = document.getElementById("notebook-summary");
const summaryBody = document.getElementById("notebook-summary-body");
const inspectView = document.getElementById("inspect-view");
const aboutView = document.getElementById("about-view");
const workflowView = document.getElementById("workflow-view");
const mainView = document.querySelector("main");
const workspace = document.getElementById("investigation-workspace");
const cellSelector = document.getElementById("cell-selector");
const cellMeta = document.getElementById("cell-meta");
const cellSource = document.getElementById("cell-source");
const pipelineVersionSelect = document.getElementById("pipeline-version-select");
const datasetResults = document.getElementById("dataset-results");
const datasetColumns = document.getElementById("dataset-columns");
const executionDatasetForm = document.getElementById("execution-dataset-form");
const executionDatasetFile = document.getElementById("execution-dataset-file");
const executionDatasetMessage = document.getElementById("execution-dataset-message");
const executionDatasetList = document.getElementById("execution-datasets");
const executionDatasetSelect = document.getElementById("execution-dataset-select");
const executionNotebookSelect = document.getElementById("execution-notebook");
const executionForm = document.getElementById("execution-form");
const experimentHistoryForm = document.getElementById("experiment-history-form");
const experimentHistoryStatus = document.getElementById("experiment-history-status");
const experimentHistoryFindings = document.getElementById("experiment-history-findings");
const experimentHistoryRecords = document.getElementById("experiment-history-records");
const loadExperimentHistoryButton = document.getElementById("load-experiment-history");
const startExecutionButton = document.getElementById("start-execution-btn");
const startPairedExperimentButton = document.getElementById("start-paired-experiment");
const pairedExperimentLaunchStatus = document.getElementById("paired-experiment-launch-status");
const loadPairedExperimentsButton = document.getElementById("load-paired-experiments");
const pairedExperimentList = document.getElementById("paired-experiment-list");
const pairedExperimentStatus = document.getElementById("paired-experiment-status");
const pairedExperimentResults = document.getElementById("paired-experiment-results");
const cancelExecutionButton = document.getElementById("cancel-execution-btn");
const executionStatusMessage = document.getElementById("execution-status");
const executionResult = document.getElementById("execution-result");
const executionOutputs = document.getElementById("execution-outputs");
const loadVerificationExecutionsButton = document.getElementById("load-verification-executions");
const verificationOriginalExecution = document.getElementById("verification-original-execution");
const verificationCorrectedExecution = document.getElementById("verification-corrected-execution");
const startVerificationButton = document.getElementById("start-verification");
const verificationStatusMessage = document.getElementById("verification-status-message");
const verificationResults = document.getElementById("verification-results");
const generateReportButton = document.getElementById("generate-report");
const loadReportsButton = document.getElementById("load-reports");
const reportStatusMessage = document.getElementById("report-status");
const reportList = document.getElementById("report-list");
const reportArtifactList = document.getElementById("report-artifact-list");
const reportPreviewContainer = document.getElementById("report-preview-container");
const reportPreview = document.getElementById("report-preview");
const overlapForm = document.getElementById("overlap-form");
const overlapTrainFile = document.getElementById("overlap-train-file");
const overlapTestFile = document.getElementById("overlap-test-file");
const overlapSubmit = document.getElementById("overlap-submit");
const overlapMessage = document.getElementById("overlap-message");
const overlapResults = document.getElementById("overlap-results");
let currentNotebook = null;
let currentNotebookFile = null;
let currentNotebookId = null;
let currentNotebookToken = null;
let correctedNotebookId = null;
let correctedNotebookAnalysis = null;
let currentTraceNotebook = null;
let currentExecutionId = null;
let currentPairedExperimentId = null;
let currentVerificationId = null;
let executionPollTimer = null;
let pairedExperimentPollTimer = null;
let currentPipelineTrace = null;
let repairDecisions = new Map();
let pipelineGraphLayout = null;
let graphViewBox = null;
let graphInitialViewBox = null;
let graphSelectedItem = null;
let graphHighlightFindingPaths = false;
let graphSelectedFindingId = null;
let healthCheckInProgress = false;
let uploadInProgress = false;
let overlapCheckInProgress = false;

cellSelector.addEventListener("change", () => selectCell(Number(cellSelector.value)));
pipelineVersionSelect.addEventListener("change", renderSelectedPipelineVersion);

document.getElementById("graph-type-filters").addEventListener("change", renderPipelineSvg);
document.getElementById("graph-finding-filter").addEventListener("change", renderPipelineSvg);
document.getElementById("finding-severity-filter").addEventListener("change", () => {
  renderFindings(getCurrentFindings());
});
document.getElementById("finding-category-filter").addEventListener("change", () => {
  renderFindings(getCurrentFindings());
});
document.getElementById("graph-zoom-in").addEventListener("click", () => zoomPipelineGraph(0.8));
document.getElementById("graph-zoom-out").addEventListener("click", () => zoomPipelineGraph(1.25));
document.getElementById("graph-fit").addEventListener("click", fitPipelineGraph);
document.getElementById("graph-reset").addEventListener("click", resetPipelineGraph);
document.getElementById("graph-highlight-findings").addEventListener("click", (event) => {
  graphHighlightFindingPaths = !graphHighlightFindingPaths;
  graphSelectedFindingId = null;
  event.currentTarget.setAttribute("aria-pressed", String(graphHighlightFindingPaths));
  renderPipelineSvg();
});
document.getElementById("graph-edges").addEventListener("click", (event) => {
  const button = event.target.closest("[data-edge-id]");
  if (button) {
    selectPipelineEdge(button.dataset.edgeId);
  }
});
document.getElementById("findings-list").addEventListener("click", (event) => {
  const button = event.target.closest("[data-finding-action]");
  if (!button) {
    return;
  }
  const finding = getCurrentFindings().find((item) => item.id === button.dataset.findingId);
  if (!finding) {
    return;
  }
  if (button.dataset.findingAction === "source") {
    showOriginalPipelineVersion();
    const cellIndex = finding.cell_indices[0];
    if (Number.isInteger(cellIndex)) {
      selectCell(cellIndex);
      window.location.hash = "#cells";
    }
  } else if (button.dataset.findingAction === "pipeline") {
    showOriginalPipelineVersion();
    openFindingPipelineNode(finding, button.dataset.nodeId);
  } else if (button.dataset.findingAction === "path") {
    showOriginalPipelineVersion();
    highlightGraphForFinding(finding);
  } else if (button.dataset.findingAction === "ai-explain") {
    askCodeTraceAgent(
      `Why was "${finding.title}" (${finding.id}) detected and why does it matter?`,
      { section: "audit", findingId: finding.id }
    );
  } else if (button.dataset.findingAction === "ai-repair") {
    proposeAiRepair(finding.id, finding.cell_indices?.[0] ?? null);
  }
});
document.getElementById("repairs-list").addEventListener("click", (event) => {
  const button = event.target.closest("[data-repair-action]");
  if (!button) {
    return;
  }
  const repairId = button.dataset.repairId;
  repairDecisions.set(repairId, button.dataset.repairAction);
  renderRepairCenter(getCurrentRepairProposals());
});
document.getElementById("graph-inspect-source").addEventListener("click", () => {
  if (graphSelectedItem && graphSelectedItem.type === "node") {
    selectCell(graphSelectedItem.item.cell_index);
    window.location.hash = "#cells";
  }
});

const graphViewport = document.getElementById("graph-viewport");
graphViewport.addEventListener("pointerdown", (event) => {
  if (event.target.closest(".pipeline-node, .pipeline-edge")) {
    return;
  }
  graphViewport.setPointerCapture(event.pointerId);
  graphViewport.classList.add("is-panning");
  graphViewport.dataset.panStartX = String(event.clientX);
  graphViewport.dataset.panStartY = String(event.clientY);
  graphViewport.dataset.panViewBox = graphViewBox ? JSON.stringify(graphViewBox) : "";
});
graphViewport.addEventListener("pointermove", (event) => {
  if (!graphViewport.hasPointerCapture(event.pointerId) || !graphViewBox) {
    return;
  }
  const initialView = JSON.parse(graphViewport.dataset.panViewBox || "null");
  if (!initialView) {
    return;
  }
  const rect = document.getElementById("pipeline-graph").getBoundingClientRect();
  const deltaX = event.clientX - Number(graphViewport.dataset.panStartX);
  const deltaY = event.clientY - Number(graphViewport.dataset.panStartY);
  graphViewBox = {
    ...initialView,
    x: initialView.x - deltaX * initialView.width / rect.width,
    y: initialView.y - deltaY * initialView.height / rect.height
  };
  updatePipelineViewBox();
});
graphViewport.addEventListener("pointerup", (event) => {
  if (graphViewport.hasPointerCapture(event.pointerId)) {
    graphViewport.releasePointerCapture(event.pointerId);
  }
  graphViewport.classList.remove("is-panning");
});
graphViewport.addEventListener("pointercancel", () => graphViewport.classList.remove("is-panning"));
graphViewport.addEventListener("wheel", (event) => {
  if (!currentPipelineTrace || !graphViewBox) {
    return;
  }
  event.preventDefault();
  zoomPipelineGraph(event.deltaY < 0 ? 0.88 : 1.14);
}, { passive: false });

function setHealth(state, label) {
  healthIndicator.dataset.health = state;
  healthIndicator.setAttribute("aria-label", label);
  healthIndicator.title = label;
}

async function checkApiHealth() {
  if (healthCheckInProgress) {
    return;
  }

  healthCheckInProgress = true;
  try {
    const response = await fetch(`${API_BASE_URL}/api/health`, {
      cache: "no-store"
    });
    if (!response.ok) {
      setHealth("unhealthy", "API is unavailable");
      return;
    }

    const data = await response.json();
    if (data && data.status === "healthy" && data.service === "CodeTrace API") {
      setHealth("healthy", "API is healthy");
    } else {
      setHealth("unhealthy", "API returned an invalid health response");
    }
  } catch {
    setHealth("unhealthy", "API is unavailable");
  } finally {
    healthCheckInProgress = false;
  }
}

setHealth("checking", "Checking API health");
checkApiHealth();
window.setInterval(checkApiHealth, HEALTH_CHECK_INTERVAL_MS);

function showRoute() {
  const aboutIsVisible = window.location.hash === "#about";
  const workflowIsVisible = window.location.hash === "#workflow";
  let workspaceRoute = window.location.hash.slice(1);
  if (workspaceRoute === "inspect") {
    workspaceRoute = currentNotebook ? "summary" : "upload";
  }
  const validWorkspaceRoutes = ["summary", "overview", "pipeline", "audit", "repairs", "execution", "verification", "cells", "evidence"];
  const hasNotebook = Boolean(currentNotebook);
  if (!hasNotebook && validWorkspaceRoutes.includes(workspaceRoute) && workspaceRoute !== "upload") {
    workspaceRoute = "upload";
    window.history.replaceState(null, "", "#inspect");
  } else if (!validWorkspaceRoutes.includes(workspaceRoute)) {
    workspaceRoute = currentNotebook ? "summary" : "upload";
  }
  const showProductInfo = aboutIsVisible || workflowIsVisible;
  const showWorkspace = !showProductInfo && hasNotebook;
  const showUpload = !showProductInfo && !hasNotebook;

  mainView.classList.toggle("workspace-mode", showWorkspace);
  inspectView.classList.toggle("hidden", showProductInfo);
  inspectView.classList.toggle("workspace-open", showWorkspace);
  aboutView.classList.toggle("hidden", !aboutIsVisible);
  workflowView.classList.toggle("hidden", !workflowIsVisible);
  uploadStage.classList.toggle("hidden", !showUpload);
  workspace.classList.toggle("hidden", !showWorkspace);
  if (showWorkspace) {
    document.querySelectorAll("[data-workspace-page]").forEach((page) => {
      page.classList.toggle("hidden", page.dataset.workspacePage !== workspaceRoute);
    });
    document.querySelectorAll("[data-workspace-route]").forEach((link) => {
      if (link.dataset.workspaceRoute === workspaceRoute) {
        link.setAttribute("aria-current", "page");
      } else {
        link.removeAttribute("aria-current");
      }
    });
    if (workspaceRoute === "pipeline" && pipelineGraphLayout) {
      window.requestAnimationFrame(fitPipelineGraph);
    }
    if (workspaceRoute === "execution") {
      loadExecutionEnvironment();
    }
    updateQuickPrompts(workspaceRoute);
  }
  document.querySelectorAll(".primary-nav a").forEach((link) => {
    const activeRoute = aboutIsVisible || workflowIsVisible ? "about" : "inspect";
    if (link.dataset.route === activeRoute) {
      link.setAttribute("aria-current", "page");
    } else {
      link.removeAttribute("aria-current");
    }
  });
}

if (!window.location.hash || window.location.hash === "#") {
  window.history.replaceState(null, "", "#inspect");
}

window.addEventListener("hashchange", showRoute);
showRoute();

notebookFile.addEventListener("change", () => {
  if (notebookFile.files.length > 0) {
    clearUploadMessage();
  }
});

integratedDatasetFile.addEventListener("change", () => {
  if (integratedDatasetFile.files.length > 0) {
    clearIntegratedAnalysisSummary();
  }
});

uploadForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (uploadInProgress) {
    return;
  }

  const selectedFile = notebookFile.files[0];
  if (!selectedFile) {
    showUploadMessage("Choose a .ipynb file to upload.", "error");
    notebookFile.focus();
    return;
  }
  const selectedDataset = integratedDatasetFile.files[0];
  if (!selectedDataset) {
    showUploadMessage("Choose the CSV dataset used by the notebook.", "error");
    integratedDatasetFile.focus();
    return;
  }

  uploadInProgress = true;
  uploadBtn.disabled = true;
  uploadBtn.textContent = "Analyzing…";
  showUploadMessage("Validating notebook and dataset…", "loading");
  clearIntegratedAnalysisSummary();
  notebookSummary.classList.add("hidden");
  summaryBody.replaceChildren();

  try {
    const formData = new FormData();
    formData.append("notebook", selectedFile);
    formData.append("dataset", selectedDataset);
    formData.append(
      "research_objective",
      document.getElementById("research-objective").value
    );
    const response = await fetch(`${API_BASE_URL}/api/analyze-integrated`, {
      method: "POST",
      body: formData
    });

    let data;
    try {
      data = await response.json();
    } catch {
      throw new Error("The server returned a non-JSON response.");
    }

    if (!response.ok) {
      const message = response.status >= 500
        ? GENERIC_UPLOAD_ERROR
        : data && data.detail && typeof data.detail.message === "string"
          ? data.detail.message
          : "The upload could not be completed. Please check the file and try again.";
      showUploadMessage(message, "error");
      return;
    }

    if (
      !isNotebookSuccessResponse(data) ||
      typeof data.notebook_id !== "string" ||
      typeof data.access_token !== "string"
    ) {
      showUploadMessage("The server response did not contain a valid notebook summary or access token.", "error");
      return;
    }

    currentNotebook = data.notebook;
    currentNotebookFile = selectedFile;
    currentNotebookId = data.notebook_id;
    currentNotebookToken = data.access_token;
    renderIntegratedAnalysisSummary(data.integrated_analysis);
    if (data.integrated_analysis && data.integrated_analysis.dataset_profile) {
      renderDatasetAnalysis(data.integrated_analysis.dataset_profile);
    }
    correctedNotebookId = null;
    correctedNotebookAnalysis = null;
    currentTraceNotebook = null;
    currentExecutionId = null;
    stopPairedExperimentPolling();
    currentPairedExperimentId = null;
    delete startPairedExperimentButton.dataset.busy;
    currentVerificationId = null;
    verificationOriginalExecution.replaceChildren(new Option("Select an execution", ""));
    verificationCorrectedExecution.replaceChildren(new Option("Select an execution", ""));
    verificationResults.replaceChildren();
    showVerificationStatus("", "hidden");
    reportList.replaceChildren();
    reportArtifactList.replaceChildren();
    reportPreview.srcdoc = "";
    reportPreviewContainer.classList.add("hidden");
    showReportStatus("", "hidden");
    executionDatasetSelect.replaceChildren();
    executionDatasetList.replaceChildren();
    executionNotebookSelect.replaceChildren(
      new Option("Original notebook", "original")
    );
    executionResult.classList.add("hidden");
    executionStatusMessage.textContent = "";
    pairedExperimentList.replaceChildren();
    pairedExperimentResults.replaceChildren();
    showPairedExperimentStatus("", "hidden");
    showPairedLaunchStatus("", "hidden");
    pipelineVersionSelect.replaceChildren(new Option("Original notebook", "original"));
    document.getElementById("pipeline-version-status").textContent = "";
    updatePairedExperimentButtonState();
    resetRepairWorkflow();
    showNotebookSummary(data.notebook);
    if (!renderInvestigation(data.notebook)) {
      currentNotebook = null;
      currentNotebookFile = null;
      currentNotebookId = null;
      currentNotebookToken = null;
      repairDecisions = new Map();
      showUploadMessage("Notebook parsed, but the analysis response was incomplete.", "error");
      return;
    }
    uploadStage.classList.add("hidden");
    window.location.hash = "#summary";
    showRoute();
    resetAiWorkspace();
    loadAgentStatus();
    loadAgentProactive();
    loadExecutionEnvironment();
    const initialDataset = integratedDatasetFile.files[0];
    if (initialDataset) {
      autoAttachIntegratedDataset(initialDataset);
    }
  } catch {
    showUploadMessage(GENERIC_UPLOAD_ERROR, "error");
  } finally {
    uploadInProgress = false;
    uploadBtn.disabled = false;
    uploadBtn.textContent = "Analyze Notebook + Dataset";
  }
});

document.getElementById("choose-another-notebook").addEventListener("click", () => {
  if (executionPollTimer !== null) {
    window.clearTimeout(executionPollTimer);
    executionPollTimer = null;
  }
  currentNotebook = null;
  currentNotebookFile = null;
  currentNotebookId = null;
  currentNotebookToken = null;
  correctedNotebookId = null;
  correctedNotebookAnalysis = null;
  currentTraceNotebook = null;
  currentExecutionId = null;
  stopPairedExperimentPolling();
  currentPairedExperimentId = null;
  delete startPairedExperimentButton.dataset.busy;
  currentVerificationId = null;
  resetRepairWorkflow();
  verificationOriginalExecution.replaceChildren(new Option("Select an execution", ""));
  verificationCorrectedExecution.replaceChildren(new Option("Select an execution", ""));
  verificationResults.replaceChildren();
  showVerificationStatus("", "hidden");
  reportList.replaceChildren();
  reportArtifactList.replaceChildren();
  reportPreview.srcdoc = "";
  reportPreviewContainer.classList.add("hidden");
  showReportStatus("", "hidden");
  executionDatasetList.replaceChildren();
  executionDatasetSelect.replaceChildren();
  executionDatasetForm.reset();
  updatePairedExperimentButtonState();
  showExecutionDatasetMessage("", "hidden");
  executionNotebookSelect.replaceChildren(
    new Option("Original notebook", "original")
  );
  executionResult.classList.add("hidden");
  executionStatusMessage.textContent = "";
  pairedExperimentList.replaceChildren();
  pairedExperimentResults.replaceChildren();
  showPairedExperimentStatus("", "hidden");
  showPairedLaunchStatus("", "hidden");
  pipelineVersionSelect.replaceChildren(new Option("Original notebook", "original"));
  document.getElementById("pipeline-version-status").textContent = "";
  resetDatasetAnalysis();
  uploadForm.reset();
  clearUploadMessage();
  resetAiWorkspace();
  notebookSummary.classList.add("hidden");
  workspace.classList.add("hidden");
  uploadStage.classList.remove("hidden");
  window.location.hash = "#inspect";
  showRoute();
  notebookFile.focus();
});

function appendExecutionDatasetOption(dataset, selectByDefault = true) {
  if (!dataset || typeof dataset.dataset_id !== "string") {
    return;
  }
  const alreadyPresent = [...executionDatasetSelect.options].some(
    (opt) => opt.value === dataset.dataset_id
  );
  if (alreadyPresent) {
    return;
  }
  const option = new Option(dataset.filename, dataset.dataset_id);
  option.selected = selectByDefault;
  executionDatasetSelect.add(option);
  const item = document.createElement("li");
  item.textContent = `${dataset.filename} · mounted at /workspace/${dataset.filename} when selected`;
  executionDatasetList.appendChild(item);
  updatePairedExperimentButtonState();
}

async function autoAttachIntegratedDataset(file) {
  if (!currentNotebookId || !currentNotebookToken || !file) {
    return;
  }
  try {
    const formData = new FormData();
    formData.append("file", file);
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/datasets`,
      {
        method: "POST",
        headers: { Authorization: `Bearer ${currentNotebookToken}` },
        body: formData
      }
    );
    const data = await response.json();
    if (response.ok && data.dataset) {
      appendExecutionDatasetOption(data.dataset, true);
      showExecutionDatasetMessage(
        `Pre-attached ${data.dataset.filename} from initial upload and selected it for experiments.`,
        "success"
      );
    }
  } catch {
    // Keep Experiments usable via manual dataset attachment if auto-attach fails.
  }
}

async function loadExecutionEnvironment() {
  const statusEl = document.getElementById("execution-env-status");
  if (!statusEl) {
    return;
  }
  try {
    const response = await fetch(`${API_BASE_URL}/api/executions/environment`, {
      cache: "no-store"
    });
    if (!response.ok) {
      throw new Error("Could not check execution environment.");
    }
    const data = await response.json();
    if (data.available) {
      const limits = data.environment || {};
      statusEl.textContent =
        `Docker runner ready (${data.image}). Offline container limits: no network, ` +
        `${limits.memory_limit_mb ?? 1024} MB RAM, ${limits.timeout_seconds ?? 300}s timeout.`;
      statusEl.className = "graph-status success";
    } else {
      statusEl.textContent =
        `${data.message} "Record experiment history" below still works without Docker.`;
      statusEl.className = "graph-status error";
    }
  } catch {
    statusEl.textContent = "Could not verify Docker runner availability from the API.";
    statusEl.className = "graph-status error";
  }
}

executionDatasetForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentNotebookId || !currentNotebookToken) {
    showExecutionDatasetMessage("Upload a notebook before attaching a dataset.", "error");
    return;
  }
  const file = executionDatasetFile.files[0];
  if (!file) {
    showExecutionDatasetMessage("Choose a CSV dataset to attach.", "error");
    executionDatasetFile.focus();
    return;
  }
  const button = document.getElementById("execution-dataset-btn");
  button.disabled = true;
  button.textContent = "Adding…";
  showExecutionDatasetMessage("Validating and associating this CSV…", "loading");
  try {
    const formData = new FormData();
    formData.append("file", file);
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/datasets`,
      {
        method: "POST",
        headers: { Authorization: `Bearer ${currentNotebookToken}` },
        body: formData
      }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.detail?.message || "The dataset could not be attached.");
    }
    if (!data.dataset || typeof data.dataset.dataset_id !== "string") {
      throw new Error("The server did not return a valid dataset reference.");
    }
    appendExecutionDatasetOption(data.dataset, true);
    executionDatasetFile.value = "";
    showExecutionDatasetMessage("Dataset securely associated and selected for experiments.", "success");
  } catch (error) {
    showExecutionDatasetMessage(
      error instanceof Error ? error.message : "The dataset could not be attached.",
      "error"
    );
  } finally {
    button.disabled = false;
    button.textContent = "Add dataset for execution";
  }
});

executionForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentNotebookId || !currentNotebookToken) {
    showExecutionStatus("Upload a notebook before starting an experiment.", "error");
    return;
  }
  const notebookId = executionNotebookSelect.value === "corrected"
    ? correctedNotebookId
    : currentNotebookId;
  if (!notebookId) {
    showExecutionStatus("Generate an approved corrected notebook before selecting it.", "error");
    return;
  }

  startExecutionButton.disabled = true;
  startExecutionButton.textContent = "Starting…";
  executionResult.classList.add("hidden");
  showExecutionStatus("Requesting an isolated Docker execution…", "loading");
  const datasetIds = [...executionDatasetSelect.selectedOptions].map((option) => option.value);
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(notebookId)}/executions`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${currentNotebookToken}`,
          "Content-Type": "application/json"
        },
        body: JSON.stringify({ dataset_ids: datasetIds })
      }
    );
    const data = await response.json();
    const execution = data?.execution || data?.detail?.execution || data;
    if (execution && typeof execution.execution_id === "string") {
      currentExecutionId = execution.execution_id;
      renderExecution(execution);
    }
    if (!response.ok) {
      const message = data?.detail?.message || "The execution could not be started.";
      if (execution && execution.status === "unavailable") {
        showExecutionStatus(message, "error");
        return;
      }
      throw new Error(message);
    }
    if (!execution || typeof execution.execution_id !== "string") {
      throw new Error("The server did not return a valid execution record.");
    }
    showExecutionStatus(`Execution ${execution.status}.`, "loading");
    scheduleExecutionPoll();
  } catch (error) {
    currentExecutionId = null;
    showExecutionStatus(
      error instanceof Error ? error.message : "The execution could not be started.",
      "error"
    );
    startExecutionButton.disabled = false;
    startExecutionButton.textContent = "Start execution";
  }
});

executionDatasetSelect.addEventListener("change", updatePairedExperimentButtonState);

experimentHistoryForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (!currentNotebookId || !currentNotebookToken) {
    experimentHistoryStatus.textContent = "Upload a notebook before recording experiment history.";
    return;
  }
  const form = new FormData(experimentHistoryForm);
  let hyperparameters;
  try {
    hyperparameters = JSON.parse(String(form.get("hyperparameters") || "{}"));
    if (!hyperparameters || typeof hyperparameters !== "object" || Array.isArray(hyperparameters)) {
      throw new Error("Hyperparameters must be a JSON object.");
    }
  } catch (error) {
    experimentHistoryStatus.textContent =
      error instanceof Error ? error.message : "Hyperparameters must be valid JSON.";
    return;
  }
  const validationRef = String(form.get("validation_data_reference") || "").trim();
  const testRef = String(form.get("test_data_reference") || "").trim();
  const payload = {
    dataset_version: String(form.get("dataset_version") || "").trim(),
    model_name: String(form.get("model_name") || "").trim(),
    hyperparameters,
    training_data_reference: String(form.get("training_data_reference") || "").trim(),
    validation_data_reference: validationRef || null,
    test_data_reference: testRef || null,
    evaluation_metric: String(form.get("evaluation_metric") || "").trim(),
    metric_value: Number(form.get("metric_value")),
    model_selection_decision: String(form.get("model_selection_decision"))
  };
  experimentHistoryStatus.textContent = "Saving recorded experiment…";
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/experiment-history`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${currentNotebookToken}`,
          "Content-Type": "application/json"
        },
        body: JSON.stringify(payload)
      }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.detail?.message || "The experiment record could not be saved.");
    }
    renderExperimentHistory(data.experiments || [], data.analysis);
    experimentHistoryStatus.textContent =
      `Experiment ${data.experiment.experiment_id} saved with a dataset fingerprint.`;
  } catch (error) {
    experimentHistoryStatus.textContent =
      error instanceof Error ? error.message : "The experiment record could not be saved.";
  }
});

loadExperimentHistoryButton.addEventListener("click", async () => {
  if (!currentNotebookId || !currentNotebookToken) {
    experimentHistoryStatus.textContent = "Upload a notebook before loading experiment history.";
    return;
  }
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/experiment-history`,
      { headers: { Authorization: `Bearer ${currentNotebookToken}` }, cache: "no-store" }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.detail?.message || "Experiment history could not be loaded.");
    }
    renderExperimentHistory(data.experiments, data.analysis);
    experimentHistoryStatus.textContent = `${data.experiments.length} experiment record(s) loaded.`;
  } catch (error) {
    experimentHistoryStatus.textContent =
      error instanceof Error ? error.message : "Experiment history could not be loaded.";
  }
});

function renderExperimentHistory(records, analysis) {
  experimentHistoryRecords.replaceChildren();
  records.forEach((record) => {
    const item = document.createElement("li");
    item.textContent =
      `${record.timestamp} · ${record.model_name} · ${record.evaluation_metric}=${record.metric_value} · ` +
      `${record.model_selection_decision} · dataset ${record.dataset_fingerprint.slice(0, 12)}`;
    experimentHistoryRecords.appendChild(item);
  });
  experimentHistoryFindings.replaceChildren();
  (analysis?.findings || []).forEach((finding) => {
    const item = document.createElement("li");
    item.className = "finding-card";
    item.textContent = `${finding.severity} · ${finding.title} · ${finding.explanation}`;
    experimentHistoryFindings.appendChild(item);
  });
  if (currentNotebook?.analysis) {
    currentNotebook.analysis.experiment_history_findings = analysis?.findings || [];
    renderFindings(getCurrentFindings());
  }
}

startPairedExperimentButton.addEventListener("click", async () => {
  if (!currentNotebookId || !currentNotebookToken || !correctedNotebookId) {
    showPairedLaunchStatus(
      "Generate and approve a corrected notebook before starting paired runs.",
      "error"
    );
    return;
  }
  const datasetIds = [...executionDatasetSelect.selectedOptions].map((option) => option.value);
  if (!datasetIds.length) {
    showPairedLaunchStatus(
      "Select at least one associated dataset so both experiments use the same inputs.",
      "error"
    );
    return;
  }

  startPairedExperimentButton.disabled = true;
  startPairedExperimentButton.dataset.busy = "true";
  startPairedExperimentButton.textContent = "Starting paired runs…";
  showPairedLaunchStatus("Starting two independent isolated executions…", "loading");
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/paired-experiments`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${currentNotebookToken}`,
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          corrected_notebook_id: correctedNotebookId,
          dataset_ids: datasetIds
        })
      }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.detail?.message || "The paired experiments could not be started.");
    }
    if (!data.pair || typeof data.pair.pair_id !== "string") {
      throw new Error("The server did not return a valid paired-experiment record.");
    }
    currentPairedExperimentId = data.pair.pair_id;
    renderPairedExperiment(data);
    showPairedLaunchStatus("Both experiment records are saved; execution status is shown below.", "success");
    showPairedExperimentStatus(`Paired experiment ${data.pair.pair_id} is ${data.status}.`, "loading");
    window.location.hash = "#verification";
    schedulePairedExperimentPoll();
  } catch (error) {
    delete startPairedExperimentButton.dataset.busy;
    showPairedLaunchStatus(
      error instanceof Error ? error.message : "The paired experiments could not be started.",
      "error"
    );
  } finally {
    updatePairedExperimentButtonState();
  }
});

loadPairedExperimentsButton.addEventListener("click", async () => {
  if (!currentNotebookId || !currentNotebookToken) {
    showPairedExperimentStatus("Upload a notebook before loading paired experiments.", "error");
    return;
  }
  loadPairedExperimentsButton.disabled = true;
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/paired-experiments`,
      { headers: { Authorization: `Bearer ${currentNotebookToken}` }, cache: "no-store" }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.detail?.message || "Saved paired experiments could not be loaded.");
    }
    pairedExperimentList.replaceChildren();
    if (!data.paired_experiments?.length) {
      showPairedExperimentStatus("No paired experiments have been saved for this notebook.", "hidden");
      return;
    }
    data.paired_experiments.forEach((pair) => {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "text-button";
      button.textContent = `${new Date(pair.created_at).toLocaleString()} · Pair ${pair.pair_id.slice(0, 8)}`;
      button.addEventListener("click", () => loadPairedExperiment(pair.pair_id));
      item.appendChild(button);
      pairedExperimentList.appendChild(item);
    });
    await loadPairedExperiment(data.paired_experiments[0].pair_id);
  } catch (error) {
    showPairedExperimentStatus(
      error instanceof Error ? error.message : "Saved paired experiments could not be loaded.",
      "error"
    );
  } finally {
    loadPairedExperimentsButton.disabled = false;
  }
});

async function loadPairedExperiment(pairId) {
  currentPairedExperimentId = pairId;
  showPairedExperimentStatus("Loading saved experiment records…", "loading");
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/paired-experiments/${encodeURIComponent(pairId)}`,
      {
        headers: { Authorization: `Bearer ${currentNotebookToken}` },
        cache: "no-store"
      }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.detail?.message || "The paired experiment could not be loaded.");
    }
    renderPairedExperiment(data);
    if (data.verification) {
      if (currentVerificationId !== data.verification.verification_id) {
        verificationResults.replaceChildren();
        currentVerificationId = data.verification.verification_id;
        renderVerification(data.verification);
      }
    }
    if (["queued", "running"].includes(data.status)) {
      startPairedExperimentButton.dataset.busy = "true";
      updatePairedExperimentButtonState();
      showPairedExperimentStatus(`Paired experiment ${data.status}.`, "loading");
      schedulePairedExperimentPoll();
    } else {
      stopPairedExperimentPolling();
      delete startPairedExperimentButton.dataset.busy;
      updatePairedExperimentButtonState();
      showPairedExperimentStatus(
        `Paired experiment ${executionStatusLabel(data.status).toLowerCase()}.`,
        data.status === "completed" ? "success" : "error"
      );
    }
  } catch (error) {
    stopPairedExperimentPolling();
    showPairedExperimentStatus(
      error instanceof Error ? error.message : "The paired experiment could not be loaded.",
      "error"
    );
  }
}

function updatePairedExperimentButtonState() {
  const hasDatasets = executionDatasetSelect.selectedOptions.length > 0;
  const ready = Boolean(
    currentNotebookId &&
    currentNotebookToken &&
    correctedNotebookId &&
    hasDatasets &&
    !startPairedExperimentButton.dataset.busy
  );
  startPairedExperimentButton.disabled = !ready;
  startPairedExperimentButton.textContent = startPairedExperimentButton.dataset.busy
    ? "Paired runs in progress…"
    : "Start original + corrected runs";
}

function showPairedLaunchStatus(message, state) {
  pairedExperimentLaunchStatus.textContent = message;
  pairedExperimentLaunchStatus.className =
    state === "hidden" ? "graph-status hidden" : `graph-status ${state}`;
}

function showPairedExperimentStatus(message, state) {
  pairedExperimentStatus.textContent = message;
  pairedExperimentStatus.className =
    state === "hidden" ? "graph-status hidden" : `graph-status ${state}`;
}

function stopPairedExperimentPolling() {
  if (pairedExperimentPollTimer !== null) {
    window.clearTimeout(pairedExperimentPollTimer);
    pairedExperimentPollTimer = null;
  }
}

function schedulePairedExperimentPoll() {
  stopPairedExperimentPolling();
  pairedExperimentPollTimer = window.setTimeout(
    () => loadPairedExperiment(currentPairedExperimentId),
    1500
  );
}

function renderPairedExperiment(data) {
  pairedExperimentResults.replaceChildren();
  const pair = data.pair;
  const comparison = data.comparison || data.verification?.comparison;
  const cards = document.createElement("div");
  cards.className = "paired-experiment-cards";
  cards.append(
    renderPairedExecutionCard({
      label: "Experiment A · Original",
      badge: "Original",
      execution: data.original_execution,
      filename: data.notebooks?.original?.filename || currentNotebook?.filename,
      metrics: comparison?.original_metrics,
      setup: comparison?.original_setup
    }),
    renderPairedExecutionCard({
      label: "Experiment B · Corrected",
      badge: "Corrected",
      execution: data.corrected_execution,
      filename: data.notebooks?.corrected?.filename || "Corrected notebook",
      metrics: comparison?.corrected_metrics,
      setup: comparison?.corrected_setup
    })
  );
  pairedExperimentResults.appendChild(cards);

  const difference = document.createElement("section");
  difference.className = "paired-difference-panel";
  const heading = document.createElement("h4");
  heading.textContent = "Evaluation difference · corrected − original";
  difference.appendChild(heading);
  if (!comparison) {
    const pending = document.createElement("p");
    pending.textContent = "Comparison and repair verification will be generated after both executions reach terminal states.";
    difference.appendChild(pending);
  } else {
    const metrics = comparison.metric_comparisons || [];
    if (!metrics.length) {
      const unavailable = document.createElement("p");
      unavailable.textContent = "Unavailable — no supported labeled evaluation metrics were captured.";
      difference.appendChild(unavailable);
    }
    metrics.forEach((metric) => {
      const row = document.createElement("p");
      const score = metric.comparison_available
        ? metric.difference_percentage_points?.length
          ? `${formatMetricValues(metric.difference_percentage_points, "value")} percentage points`
          : formatMetricValues(metric.deltas, metric.unit) || "Unavailable"
        : "Unavailable";
      row.textContent = `${metric.name}: ${score}${metric.comparison_available ? "" : ` · ${metric.reason || "experiment settings are not comparable"}`}`;
      difference.appendChild(row);
    });
    if (!comparison.comparable && comparison.comparability_reasons?.length) {
      appendVerificationList(
        difference,
        "Why a delta is withheld",
        comparison.comparability_reasons,
        "paired-comparability"
      );
    }
    if (comparison.documented_changes?.length) {
      appendVerificationList(
        difference,
        "Documented experiment changes",
        comparison.documented_changes,
        "paired-documented-changes"
      );
    }
    const note = document.createElement("p");
    note.className = "finding-caveat";
    note.textContent = "A metric change is descriptive, not proof that the repair succeeded or that leakage alone caused the difference. Review the separate repair-verification evidence below.";
    difference.appendChild(note);
  }
  pairedExperimentResults.appendChild(difference);
}

function renderPairedExecutionCard({ label, badge, execution, filename, metrics, setup }) {
  const card = document.createElement("article");
  card.className = "paired-experiment-card workspace-card";
  const title = document.createElement("h4");
  title.textContent = label;
  const badgeLabel = document.createElement("span");
  badgeLabel.className = `experiment-badge experiment-badge-${badge.toLowerCase()}`;
  badgeLabel.textContent = badge;
  const notebook = document.createElement("p");
  notebook.textContent = filename || "Notebook name unavailable";
  const status = document.createElement("p");
  status.className = "finding-meta";
  status.textContent = `Status: ${executionStatusLabel(execution?.status || "unknown")} · Execution: ${execution?.execution_id || "Unavailable"}`;
  const details = document.createElement("dl");
  details.className = "execution-metadata";
  [
    ["Duration", formatExecutionDuration(execution?.duration_seconds)],
    ["Datasets", (execution?.dataset_references || []).map((item) => item.filename).join(", ") || "None attached"]
  ].forEach(([name, value]) => {
    const term = document.createElement("dt");
    term.textContent = name;
    const detail = document.createElement("dd");
    detail.textContent = value;
    details.append(term, detail);
  });
  const scores = document.createElement("div");
  scores.className = "paired-metric-scores";
  const metricHeading = document.createElement("strong");
  metricHeading.textContent = "Actual captured evaluation metrics";
  scores.appendChild(metricHeading);
  if (metrics?.length) {
    metrics.forEach((metric) => {
      const value = document.createElement("p");
      value.textContent = `${metric.name}: ${metric.value}${metric.unit === "percent" ? "%" : ""} · cell ${metric.cell_number ?? "unknown"}`;
      scores.appendChild(value);
    });
  } else {
    const unavailable = document.createElement("p");
    unavailable.textContent = execution?.status === "completed"
      ? "Unavailable — no supported labeled metric was captured."
      : execution?.error_details?.message || "Unavailable — execution has not produced a completed metric.";
    scores.appendChild(unavailable);
  }
  const summary = document.createElement("details");
  const summaryLabel = document.createElement("summary");
  summaryLabel.textContent = "Pipeline, split, and seed details";
  const summaryText = document.createElement("pre");
  summaryText.className = "execution-log";
  summaryText.textContent = JSON.stringify(setup || {}, null, 2);
  summary.append(summaryLabel, summaryText);
  const logs = document.createElement("details");
  const logLabel = document.createElement("summary");
  logLabel.textContent = "Execution logs";
  const logText = document.createElement("pre");
  logText.className = "execution-log";
  logText.textContent = execution?.logs || execution?.error_details?.message || "No execution logs were captured.";
  logs.append(logLabel, logText);
  card.append(title, badgeLabel, notebook, status, details, scores, summary, logs);
  return card;
}

cancelExecutionButton.addEventListener("click", async () => {
  if (!currentExecutionId || !currentNotebookToken) {
    return;
  }
  cancelExecutionButton.disabled = true;
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/executions/${encodeURIComponent(currentExecutionId)}/cancel`,
      {
        method: "POST",
        headers: { Authorization: `Bearer ${currentNotebookToken}` }
      }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.detail?.message || "The execution could not be cancelled.");
    }
    renderExecution(data);
    showExecutionStatus(
      data.status === "cancelled"
        ? "Execution cancelled."
        : `Cancellation ended with execution status ${executionStatusLabel(data.status).toLowerCase()}.`,
      data.status === "cancelled" ? "success" : "error"
    );
    stopExecutionPolling();
  } catch (error) {
    showExecutionStatus(
      error instanceof Error ? error.message : "The execution could not be cancelled.",
      "error"
    );
  } finally {
    cancelExecutionButton.disabled = false;
  }
});

document.getElementById("download-executed-notebook").addEventListener("click", async () => {
  if (!currentExecutionId || !currentNotebookToken) {
    return;
  }
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/executions/${encodeURIComponent(currentExecutionId)}/notebook`,
      { headers: { Authorization: `Bearer ${currentNotebookToken}` } }
    );
    if (!response.ok) {
      const data = await response.json();
      throw new Error(data?.detail?.message || "The executed notebook is not available.");
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${currentNotebook.filename.replace(/\.ipynb$/i, "")}-executed.ipynb`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  } catch (error) {
    showExecutionStatus(
      error instanceof Error ? error.message : "The executed notebook is not available.",
      "error"
    );
  }
});

function showExecutionDatasetMessage(message, state) {
  executionDatasetMessage.textContent = message;
  executionDatasetMessage.className = `upload-message ${state}`;
}

function showExecutionStatus(message, state) {
  executionStatusMessage.textContent = message;
  executionStatusMessage.className = `graph-status ${state}`;
}

function stopExecutionPolling() {
  if (executionPollTimer !== null) {
    window.clearTimeout(executionPollTimer);
    executionPollTimer = null;
  }
  startExecutionButton.disabled = false;
  startExecutionButton.textContent = "Start execution";
  cancelExecutionButton.classList.add("hidden");
}

function scheduleExecutionPoll() {
  if (executionPollTimer !== null) {
    window.clearTimeout(executionPollTimer);
  }
  executionPollTimer = window.setTimeout(pollExecution, 1500);
}

async function pollExecution() {
  if (!currentExecutionId || !currentNotebookToken) {
    stopExecutionPolling();
    return;
  }
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/executions/${encodeURIComponent(currentExecutionId)}`,
      {
        headers: { Authorization: `Bearer ${currentNotebookToken}` },
        cache: "no-store"
      }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.detail?.message || "Execution status could not be loaded.");
    }
    renderExecution(data);
    if (["queued", "running"].includes(data.status)) {
      showExecutionStatus(`Execution ${data.status}.`, "loading");
      scheduleExecutionPoll();
    } else {
      const label = executionStatusLabel(data.status);
      showExecutionStatus(`Execution ${label.toLowerCase()}.`, data.status === "completed" ? "success" : "error");
      stopExecutionPolling();
    }
  } catch (error) {
    showExecutionStatus(
      error instanceof Error ? error.message : "Execution status could not be loaded.",
      "error"
    );
    stopExecutionPolling();
  }
}

function executionStatusLabel(status) {
  return ({
    queued: "Queued",
    running: "Running",
    completed: "Completed",
    failed: "Failed",
    timed_out: "Timed out",
    cancelled: "Cancelled",
    unavailable: "Unavailable"
  })[status] || "Unknown";
}

function renderExecution(execution) {
  executionResult.classList.remove("hidden");
  document.getElementById("execution-id").textContent = execution.execution_id;
  document.getElementById("execution-state").textContent = executionStatusLabel(execution.status);
  document.getElementById("execution-duration").textContent =
    typeof execution.duration_seconds === "number"
      ? `${execution.duration_seconds.toFixed(2)} seconds`
      : "Not complete";
  document.getElementById("execution-cells").textContent = String(execution.executed_cell_count ?? 0);
  document.getElementById("execution-successful").textContent =
    String(execution.successful_cell_count ?? 0);
  document.getElementById("execution-failed-cell").textContent =
    execution.failed_cell_number === null || execution.failed_cell_number === undefined
      ? "None"
      : `Cell ${execution.failed_cell_number}`;
  const errorElement = document.getElementById("execution-error");
  if (execution.error_details) {
    errorElement.textContent = [
      execution.error_details.ename,
      execution.error_details.evalue,
      execution.error_details.traceback,
      execution.error_details.message
    ].filter(Boolean).join("\n");
    errorElement.classList.remove("hidden");
  } else {
    errorElement.textContent = "";
    errorElement.classList.add("hidden");
  }
  const downloadButton = document.getElementById("download-executed-notebook");
  downloadButton.classList.toggle(
    "hidden",
    !execution.artifact_available
  );
  cancelExecutionButton.classList.toggle(
    "hidden",
    !["queued", "running"].includes(execution.status)
  );
  startExecutionButton.disabled = ["queued", "running"].includes(execution.status);
  startExecutionButton.textContent = startExecutionButton.disabled
    ? "Execution in progress"
    : "Start execution";
  executionOutputs.replaceChildren();
  (execution.outputs || []).forEach((cell) => {
    const article = document.createElement("article");
    article.className = "execution-output";
    const heading = document.createElement("h4");
    heading.textContent = `Cell ${cell.cell_number}`;
    article.appendChild(heading);
    (cell.outputs || []).forEach((output) => {
      const pre = document.createElement("pre");
      pre.textContent = output.text || `[${output.output_type || "output"}]`;
      article.appendChild(pre);
    });
    executionOutputs.appendChild(article);
  });
  document.getElementById("execution-logs").textContent = execution.logs || "No runner logs.";
}

loadVerificationExecutionsButton.addEventListener("click", async () => {
  if (!currentNotebookId || !currentNotebookToken) {
    showVerificationStatus("Upload a notebook before loading its saved experiments.", "error");
    return;
  }
  loadVerificationExecutionsButton.disabled = true;
  showVerificationStatus("Loading saved execution records…", "loading");
  try {
    const headers = { Authorization: `Bearer ${currentNotebookToken}` };
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/executions`,
      { headers }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.detail?.message || "Saved executions could not be loaded.");
    }
    const executions = data.executions || [];
    const originalRuns = executions.filter(
      (item) => item.notebook_id === currentNotebookId && item.notebook_type === "original"
    );
    const correctedRuns = executions.filter(
      (item) => item.notebook_id === correctedNotebookId && item.notebook_type === "corrected"
    );
    populateExecutionOptions(verificationOriginalExecution, originalRuns);
    populateExecutionOptions(verificationCorrectedExecution, correctedRuns);
    updateVerificationButtonState();
    showVerificationStatus(
      `Loaded ${originalRuns.length} original and ${correctedRuns.length} corrected execution record(s).`,
      originalRuns.length && correctedRuns.length ? "success" : "loading"
    );
    const historyResponse = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/verifications`,
      { headers }
    );
    const history = await historyResponse.json();
    if (!historyResponse.ok) {
      throw new Error(history?.detail?.message || "Verification history could not be loaded.");
    }
    verificationResults.replaceChildren();
    (history.verifications || []).forEach(renderVerification);
    if (history.verifications?.length) {
      showVerificationStatus(
        `Loaded saved execution records and ${history.verifications.length} prior verification record(s).`,
        "success"
      );
    }
  } catch (error) {
    showVerificationStatus(
      error instanceof Error ? error.message : "Saved verification records could not be loaded.",
      "error"
    );
  } finally {
    loadVerificationExecutionsButton.disabled = false;
  }
});

verificationOriginalExecution.addEventListener("change", updateVerificationButtonState);
verificationCorrectedExecution.addEventListener("change", updateVerificationButtonState);

startVerificationButton.addEventListener("click", async () => {
  if (
    !currentNotebookId ||
    !correctedNotebookId ||
    !currentNotebookToken ||
    !verificationOriginalExecution.value ||
    !verificationCorrectedExecution.value
  ) {
    showVerificationStatus("Select saved executions for both notebook versions.", "error");
    return;
  }
  startVerificationButton.disabled = true;
  showVerificationStatus("Evaluating stored source and execution evidence…", "loading");
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/verifications`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${currentNotebookToken}`,
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          corrected_notebook_id: correctedNotebookId,
          original_execution_id: verificationOriginalExecution.value,
          corrected_execution_id: verificationCorrectedExecution.value
        })
      }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.detail?.message || "Repair verification could not be completed.");
    }
    currentVerificationId = data.verification_id;
    renderVerification(data);
    showVerificationStatus(
      `Verification ${data.verification_id} saved. Review each finding and the separate experiment comparison below.`,
      "success"
    );
  } catch (error) {
    showVerificationStatus(
      error instanceof Error ? error.message : "Repair verification could not be completed.",
      "error"
    );
  } finally {
    updateVerificationButtonState();
  }
});

function populateExecutionOptions(select, executions) {
  select.replaceChildren(new Option("Select an execution", ""));
  executions.forEach((execution) => {
    const started = execution.started_at
      ? new Date(execution.started_at).toLocaleString()
      : "start time unavailable";
    const label = `${executionStatusLabel(execution.status)} · ${started} · ${execution.execution_id.slice(0, 8)}`;
    select.add(new Option(label, execution.execution_id));
  });
}

function updateVerificationButtonState() {
  startVerificationButton.disabled = !(
    correctedNotebookId &&
    verificationOriginalExecution.value &&
    verificationCorrectedExecution.value
  );
}

function showVerificationStatus(message, state) {
  verificationStatusMessage.textContent = message;
  verificationStatusMessage.className =
    state === "hidden" ? "graph-status hidden" : `graph-status ${state}`;
}

function verificationStatusLabel(status) {
  return ({
    verified: "Verified",
    partially_verified: "Partially verified",
    not_verified: "Not verified",
    inconclusive: "Inconclusive",
    execution_failed: "Execution failed",
    not_applicable: "Not applicable"
  })[status] || "Unavailable";
}

function renderVerification(report) {
  const article = document.createElement("article");
  article.className = "verification-report workspace-card";
  article.dataset.verificationId = report.verification_id;
  const heading = document.createElement("h3");
  heading.textContent = `Verification · ${report.verified_at ? new Date(report.verified_at).toLocaleString() : "saved record"}`;
  const ids = document.createElement("p");
  ids.className = "finding-meta";
  ids.textContent =
    `Original run ${report.original_execution_id} · Corrected run ${report.corrected_execution_id}`;
  article.append(heading, ids);

  const statusHeading = document.createElement("h4");
  statusHeading.textContent =
    `Original execution: ${executionStatusLabel(report.original_execution_status)} · ` +
    `Corrected execution: ${executionStatusLabel(report.corrected_execution_status)}`;
  article.appendChild(statusHeading);
  (report.findings || []).forEach((item) => article.appendChild(renderVerifiedFinding(item)));
  if (report.comparison) {
    article.appendChild(renderExperimentComparison(report.comparison));
  }
  (report.limitations || []).forEach((limitation) => {
    const note = document.createElement("p");
    note.className = "finding-caveat";
    note.textContent = `Overall limitation: ${limitation}`;
    article.appendChild(note);
  });
  verificationResults.appendChild(article);
}

function renderVerifiedFinding(item) {
  const section = document.createElement("section");
  section.className = "verification-finding";
  const heading = document.createElement("h4");
  heading.textContent = `${item.finding_title} · ${item.finding_id}`;
  const status = document.createElement("span");
  status.className = "verification-status";
  status.dataset.status = item.verification_status;
  status.textContent = verificationStatusLabel(item.verification_status);
  const repair = document.createElement("p");
  repair.className = "finding-meta";
  repair.textContent = `Repair ${item.repair_id} · finding category ${String(item.finding_category || "unknown").replaceAll("_", " ")}`;
  section.append(heading, status, repair);

  const cellActions = document.createElement("div");
  cellActions.className = "verification-cell-links";
  (item.original_cell_references || []).forEach((reference) => {
    if (!Number.isInteger(reference.cell_index)) {
      return;
    }
    const button = document.createElement("button");
    button.type = "button";
    button.className = "text-button";
    button.textContent = `Open original cell ${reference.cell_index + 1}`;
    button.addEventListener("click", () => {
      showOriginalPipelineVersion();
      selectCell(reference.cell_index);
      window.location.hash = "#cells";
    });
    cellActions.appendChild(button);
  });
  const correctedCells = document.createElement("p");
  correctedCells.className = "finding-meta";
  correctedCells.textContent = `Corrected cell references: ${
    (item.corrected_cell_references || [])
      .map((reference) => Number.isInteger(reference.cell_index) ? reference.cell_index + 1 : "")
      .filter(Boolean)
      .map((index) => `Cell ${index}`)
      .join(", ") || "Not available"
  }`;
  section.append(cellActions, correctedCells);

  const finding = getCurrentFindings().find((candidate) => candidate.id === item.finding_id);
  if (finding) {
    const navigation = document.createElement("div");
    navigation.className = "finding-actions";
    const auditButton = document.createElement("button");
    auditButton.type = "button";
    auditButton.className = "text-button";
    auditButton.textContent = "View finding";
    auditButton.addEventListener("click", () => {
      window.location.hash = "#audit";
      window.requestAnimationFrame(() => {
        document.querySelectorAll(".finding-card").forEach((card) => {
          if (card.dataset.findingId === finding.id) {
            card.scrollIntoView({ behavior: "smooth", block: "center" });
            card.focus?.();
          }
        });
      });
    });
    navigation.appendChild(auditButton);
    const nodeId = finding.related_pipeline_node_ids?.[0];
    if (nodeId) {
      const graphButton = document.createElement("button");
      graphButton.type = "button";
      graphButton.className = "text-button";
      graphButton.textContent = "View pipeline evidence";
      graphButton.addEventListener("click", () => openFindingPipelineNode(finding, nodeId));
      navigation.appendChild(graphButton);
    }
    section.appendChild(navigation);
  }

  appendVerificationList(section, "Checks performed", item.checks_performed, "check");
  appendVerificationList(section, "Evidence", item.evidence, "evidence");
  appendVerificationList(section, "Reasons", item.reasons, "reason");
  appendVerificationList(section, "Remaining risks", item.remaining_risks, "risk");
  appendVerificationList(section, "Limitations", item.limitations, "limitation");
  return section;
}

function appendVerificationList(parent, title, values, className) {
  if (!values?.length) {
    return;
  }
  const heading = document.createElement("h5");
  heading.textContent = title;
  const list = document.createElement("ul");
  list.className = `verification-list verification-${className}`;
  values.forEach((value) => {
    const item = document.createElement("li");
    item.textContent = typeof value === "string" ? value : JSON.stringify(value);
    list.appendChild(item);
  });
  parent.append(heading, list);
}

function renderExperimentComparison(comparison) {
  const section = document.createElement("section");
  section.className = "verification-comparison";
  const heading = document.createElement("h4");
  heading.textContent = "Experiment comparison (separate from repair verification)";
  const comparability = document.createElement("p");
  comparability.className = comparison.comparable
    ? "verification-comparable"
    : "verification-incomparable";
  comparability.textContent = comparison.comparable
    ? "Experimental configurations are comparable based on the recorded checks."
    : "Metric deltas unavailable: comparability was not established.";
  section.append(heading, comparability);

  const executionTable = document.createElement("dl");
  executionTable.className = "execution-metadata";
  [
    ["Original status", comparison.original_execution?.status],
    ["Corrected status", comparison.corrected_execution?.status],
    ["Original duration", formatExecutionDuration(comparison.original_execution?.duration_seconds)],
    ["Corrected duration", formatExecutionDuration(comparison.corrected_execution?.duration_seconds)],
    ["Original cells", comparison.original_execution?.executed_cell_count],
    ["Corrected cells", comparison.corrected_execution?.executed_cell_count]
  ].forEach(([label, value]) => {
    const term = document.createElement("dt");
    term.textContent = label;
    const detail = document.createElement("dd");
    detail.textContent = value === undefined || value === null ? "Unavailable" : String(value);
    executionTable.append(term, detail);
  });
  section.appendChild(executionTable);
  appendVerificationList(
    section,
    "Original dataset references",
    comparison.original_execution?.dataset_references,
    "original-datasets"
  );
  appendVerificationList(
    section,
    "Corrected dataset references",
    comparison.corrected_execution?.dataset_references,
    "corrected-datasets"
  );
  appendVerificationList(
    section,
    "Original model, split, and random-seed settings",
    comparison.original_setup ? [comparison.original_setup] : [],
    "original-settings"
  );
  appendVerificationList(
    section,
    "Corrected model, split, and random-seed settings",
    comparison.corrected_setup ? [comparison.corrected_setup] : [],
    "corrected-settings"
  );

  const metrics = comparison.metric_comparisons || [];
  const metricTable = document.createElement("table");
  metricTable.className = "verification-metrics";
  const header = document.createElement("tr");
  ["Metric", "Original", "Corrected", "Corrected − original"].forEach((label) => {
    const cell = document.createElement("th");
    cell.scope = "col";
    cell.textContent = label;
    header.appendChild(cell);
  });
  const tableHead = document.createElement("thead");
  tableHead.appendChild(header);
  const tableBody = document.createElement("tbody");
  metrics.forEach((metric) => {
    const row = document.createElement("tr");
    [
      metric.name,
      formatMetricValues(metric.original_values, metric.unit) || "Not captured",
      formatMetricValues(metric.corrected_values, metric.unit) || "Not captured",
      metric.comparison_available
        ? metric.difference_percentage_points?.length
          ? `${formatMetricValues(metric.difference_percentage_points, "value")} pp`
          : formatMetricValues(metric.deltas, metric.unit)
        : "Unavailable"
    ].forEach((value) => {
      const cell = document.createElement("td");
      cell.textContent = String(value);
      row.appendChild(cell);
    });
    tableBody.appendChild(row);
  });
  metricTable.append(tableHead, tableBody);
  if (metrics.length) {
    section.appendChild(metricTable);
    const metricNote = document.createElement("p");
    metricNote.className = "finding-caveat";
    metricNote.textContent =
      "Metric differences are descriptive only; a higher value does not establish a successful repair or a more reliable model.";
    section.appendChild(metricNote);
  } else {
    const noMetrics = document.createElement("p");
    noMetrics.textContent = "No supported labeled evaluation metrics were captured.";
    section.appendChild(noMetrics);
  }
  appendVerificationList(
    section,
    "Comparability reasons and limitations",
    comparison.comparability_reasons,
    "comparison-reasons"
  );
  appendVerificationList(
    section,
    "Execution configuration differences",
    comparison.setup_differences,
    "configuration-differences"
  );
  appendVerificationList(
    section,
    "Documented experiment changes",
    comparison.documented_changes,
    "documented-changes"
  );
  return section;
}

function formatExecutionDuration(duration) {
  return typeof duration === "number" ? `${duration.toFixed(2)} seconds` : "Unavailable";
}

function formatMetricValues(values, unit) {
  return (values || [])
    .map((value) => `${value}${unit === "percent" ? "%" : ""}`)
    .join(", ");
}

overlapForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (overlapCheckInProgress) {
    return;
  }
  if (!overlapTrainFile.files[0] || !overlapTestFile.files[0]) {
    showOverlapMessage("Choose both the training and test CSV files.", "error");
    return;
  }

  overlapCheckInProgress = true;
  overlapSubmit.disabled = true;
  overlapSubmit.textContent = "Comparing…";
  overlapResults.replaceChildren();
  showOverlapMessage("Comparing the uploaded split files in memory…", "loading");

  try {
    const formData = new FormData(overlapForm);
    const response = await fetch(`${API_BASE_URL}/api/datasets/overlap`, {
      method: "POST",
      body: formData
    });
    let data;
    try {
      data = await response.json();
    } catch {
      throw new Error("The server returned a non-JSON response.");
    }

    if (!response.ok) {
      const message = response.status >= 500
        ? GENERIC_UPLOAD_ERROR
        : data && data.detail && typeof data.detail.message === "string"
          ? data.detail.message
          : "The uploaded CSV files could not be compared.";
      showOverlapMessage(message, "error");
      return;
    }
    if (!isOverlapSuccessResponse(data)) {
      showOverlapMessage("The server response did not contain valid overlap results.", "error");
      return;
    }

    if (!currentNotebook) {
      showOverlapMessage("Upload a notebook before adding overlap results to its audit.", "error");
      return;
    }
    currentNotebook.analysis.external_dataset_findings = data.overlap.findings;
    renderFindings(getCurrentFindings());
    renderRepairCenter(getCurrentRepairProposals());
    const objectiveReview = document.createElement("li");
    objectiveReview.className = "finding-card";
    objectiveReview.textContent =
      `Evaluation objective · ${data.overlap.objective_review.message}`;
    overlapResults.appendChild(objectiveReview);
    renderList(
      "overlap-entity-candidates",
      (data.overlap.entity_column_candidates || []).map((candidate) =>
        `${candidate.column} · ${candidate.value_shape} values · ${candidate.reason} User confirmation required.`
      ),
      "No identifier-like columns suggested. This does not rule out entity structure."
    );
    data.overlap.checks.forEach((check) => {
      const item = document.createElement("li");
      item.className = "finding-card";
      item.textContent = check.status === "completed"
        ? `${check.check.replaceAll("_", " ")} · ${check.overlap_count} overlapping value(s)`
        : `${check.check.replaceAll("_", " ")} · skipped: ${check.reason}`;
      overlapResults.appendChild(item);
    });
    if (data.overlap.group_partition_visualization) {
      overlapResults.appendChild(
        renderGroupPartitionVisualization(data.overlap.group_partition_visualization)
      );
    }
    const findingCount = data.overlap.findings.length;
    showOverlapMessage(
      findingCount
        ? `Comparison complete. Added ${findingCount} evidence-based dataset finding(s) to this audit.`
        : "Comparison complete. No overlap was detected by the completed checks.",
      "success"
    );
  } catch (error) {
    console.error("Train/test dataset comparison failed.", error);
    showOverlapMessage(GENERIC_UPLOAD_ERROR, "error");
  } finally {
    overlapCheckInProgress = false;
    overlapSubmit.disabled = false;
    overlapSubmit.textContent = "Compare splits";
  }
});

function showUploadMessage(message, state) {
  uploadMessage.textContent = message;
  uploadMessage.className = `upload-message ${state}`;
}

function renderGroupPartitionVisualization(visualization) {
  const section = document.createElement("li");
  section.className = "finding-card group-partition-visualization";
  const heading = document.createElement("h4");
  heading.textContent = "Uploaded split group-membership view";
  const note = document.createElement("p");
  note.textContent =
    "These are actual memberships from the two CSV files you uploaded, not assignments captured from a notebook execution. Entity labels are temporary aliases; source identifiers are not returned.";
  const partitions = document.createElement("div");
  partitions.className = "group-partition-columns";
  [
    ["Training partition", visualization.train_groups],
    ["Testing partition", visualization.test_groups]
  ].forEach(([label, groups]) => {
    const column = document.createElement("section");
    const title = document.createElement("strong");
    title.textContent = `${label} · ${groups.length} shown of ${
      label.startsWith("Training")
        ? visualization.train_group_count
        : visualization.test_group_count
    }`;
    const list = document.createElement("ul");
    (groups || []).forEach((group) => {
      const item = document.createElement("li");
      item.textContent = group;
      if (visualization.overlap_groups?.includes(group)) {
        item.className = "group-overlap-item";
        item.setAttribute("aria-label", `${group} appears in both partitions`);
      }
      list.appendChild(item);
    });
    if (!groups?.length) {
      const item = document.createElement("li");
      item.textContent = "No configured group values.";
      list.appendChild(item);
    }
    column.append(title, list);
    partitions.appendChild(column);
  });
  const overlap = document.createElement("p");
  overlap.className = visualization.overlap_count ? "verification-incomparable" : "verification-comparable";
  overlap.textContent = visualization.overlap_count
    ? `${visualization.overlap_count} group(s) overlap: ${visualization.overlap_groups.join(", ") || "some aliases are beyond the display limit"}.`
    : "No group overlap was found between the uploaded CSV partitions.";
  const correctionNote = document.createElement("p");
  correctionNote.className = "finding-caveat";
  correctionNote.textContent =
    "CodeTrace does not rewrite a notebook from external CSV overlap alone. A corrected group partition is unavailable unless reliable group identifiers are linked to the notebook split; review the recommended group-aware strategy before making that change.";
  section.append(heading, note, partitions, overlap);
  if (visualization.truncated) {
    const truncated = document.createElement("p");
    truncated.className = "finding-meta";
    truncated.textContent = "The visualization is limited to 30 anonymized group labels per partition.";
    section.appendChild(truncated);
  }
  section.appendChild(correctionNote);
  return section;
}

function showOverlapMessage(message, state) {
  overlapMessage.textContent = message;
  overlapMessage.className = `upload-message ${state}`;
}

function resetDatasetAnalysis() {
  if (datasetResults) {
    datasetResults.classList.add("hidden");
  }
  const summaryEl = document.getElementById("dataset-summary");
  if (summaryEl) {
    summaryEl.textContent = "";
  }
  if (datasetColumns) {
    datasetColumns.replaceChildren();
  }
}

function clearUploadMessage() {
  uploadMessage.textContent = "";
  uploadMessage.className = "upload-message hidden";
}

function clearIntegratedAnalysisSummary() {
  integratedAnalysisSummary.textContent = "";
  integratedAnalysisSummary.className = "upload-message hidden";
}

function renderIntegratedAnalysisSummary(analysis) {
  if (!analysis || !analysis.dataset_profile || !analysis.linkage) {
    clearIntegratedAnalysisSummary();
    integratedAnalysisDetails.textContent = "";
    integratedAnalysisFindings.replaceChildren();
    return;
  }
  const profile = analysis.dataset_profile;
  const linkage = analysis.linkage;
  const findingCount = Array.isArray(analysis.findings) ? analysis.findings.length : 0;
  integratedAnalysisSummary.textContent =
    `Dataset: ${profile.row_count} rows, ${profile.column_count} columns. ` +
    `Notebook linkage: ${linkage.status}. ${findingCount} integrated finding(s) require review.`;
  integratedAnalysisSummary.className =
    `upload-message ${linkage.status === "linked" && findingCount === 0 ? "success" : "loading"}`;
  integratedAnalysisDetails.textContent =
    `${linkage.message} Profiled ${profile.row_count} rows and ${profile.column_count} columns.`;
  integratedAnalysisFindings.replaceChildren();
  for (const finding of analysis.findings || []) {
    const item = document.createElement("li");
    item.className = "finding-item";
    const heading = document.createElement("strong");
    heading.textContent = `${finding.title} (${finding.severity})`;
    const explanation = document.createElement("p");
    explanation.textContent = finding.explanation || "";
    item.append(heading, explanation);
    integratedAnalysisFindings.append(item);
  }
}

function resetRepairWorkflow() {
  repairDecisions = new Map();
  const button = document.getElementById("download-repaired-notebook");
  button.disabled = true;
  button.textContent = "Generate corrected notebook";
  const message = document.getElementById("repair-download-message");
  message.textContent = "";
  message.className = "upload-message hidden";
}

function isNotebookSuccessResponse(data) {
  const notebook = data && data.notebook;
  if (
    !data ||
    data.status !== "success" ||
    !notebook ||
    typeof notebook.filename !== "string" ||
    !notebook.filename ||
    notebook.format_version !== 4 ||
    !["format_version", "total_cells", "code_cells", "markdown_cells", "raw_cells"]
      .every((key) => Number.isInteger(notebook[key]) && notebook[key] >= 0) ||
    !Array.isArray(notebook.cells) ||
    notebook.cells.length !== notebook.total_cells
  ) {
    return false;
  }

  const cellTypes = { code: 0, markdown: 0, raw: 0 };
  const validCells = notebook.cells.every((cell, index) => {
    if (
      !cell ||
      cell.index !== index ||
      !Object.hasOwn(cellTypes, cell.cell_type) ||
      typeof cell.source !== "string" ||
      typeof cell.has_outputs !== "boolean" ||
      (cell.execution_count !== null && !Number.isInteger(cell.execution_count)) ||
      (cell.cell_type !== "code" &&
        (cell.execution_count !== null || cell.has_outputs))
    ) {
      return false;
    }
    cellTypes[cell.cell_type] += 1;
    return true;
  });

  return validCells &&
    notebook.code_cells === cellTypes.code &&
    notebook.markdown_cells === cellTypes.markdown &&
    notebook.raw_cells === cellTypes.raw;
}

function isDatasetSuccessResponse(data) {
  const dataset = data && data.dataset;
  if (
    !data ||
    data.status !== "success" ||
    !dataset ||
    typeof dataset.filename !== "string" ||
    !dataset.filename ||
    !Number.isInteger(dataset.row_count) ||
    dataset.row_count < 0 ||
    !Number.isInteger(dataset.column_count) ||
    dataset.column_count < 0 ||
    !Array.isArray(dataset.columns) ||
    dataset.columns.length !== dataset.column_count
  ) {
    return false;
  }

  const inferredTypes = new Set(["boolean", "empty", "integer", "number", "text"]);
  return dataset.columns.every((column) =>
    column &&
    typeof column.name === "string" &&
    column.name.length > 0 &&
    inferredTypes.has(column.inferred_type) &&
    Number.isInteger(column.non_empty_values) &&
    Number.isInteger(column.missing_values) &&
    column.non_empty_values >= 0 &&
    column.missing_values >= 0 &&
    column.non_empty_values + column.missing_values === dataset.row_count &&
    Number.isFinite(column.missing_percentage) &&
    (column.numeric_summary === null ||
      (column.numeric_summary &&
        Number.isInteger(column.numeric_summary.count) &&
        typeof column.numeric_summary.minimum === "string" &&
        typeof column.numeric_summary.maximum === "string" &&
        typeof column.numeric_summary.mean === "string"))
  );
}

function isOverlapSuccessResponse(data) {
  const overlap = data && data.overlap;
  return Boolean(
    data &&
    data.status === "success" &&
    overlap &&
    Array.isArray(overlap.checks) &&
    Array.isArray(overlap.findings) &&
    overlap.objective_review &&
    typeof overlap.objective_review.message === "string" &&
    overlap.findings.every((finding) =>
      finding &&
      typeof finding.id === "string" &&
      typeof finding.title === "string" &&
      typeof finding.category === "string" &&
      typeof finding.severity === "string" &&
      Array.isArray(finding.evidence)
    )
  );
}

function renderDatasetAnalysis(dataset) {
  if (!dataset) {
    return;
  }
  const summaryEl = document.getElementById("dataset-summary");
  if (summaryEl) {
    summaryEl.textContent =
      `${dataset.filename || "Dataset"} · ${dataset.row_count} data row(s) · ${dataset.column_count} column(s)`;
  }
  if (datasetColumns) {
    datasetColumns.replaceChildren();

    (dataset.columns || []).forEach((column) => {
      const row = document.createElement("tr");
      const name = document.createElement("td");
      const type = document.createElement("td");
      const missing = document.createElement("td");
      const numeric = document.createElement("td");
      name.textContent = column.name;
      type.textContent = column.inferred_type;
      const missingPct = typeof column.missing_percentage === "number"
        ? column.missing_percentage
        : (dataset.row_count ? Math.round((column.missing_values / dataset.row_count) * 100 * 100) / 100 : 0);
      missing.textContent =
        `${column.missing_values} (${missingPct}% of rows)`;
      numeric.textContent = column.numeric_summary
        ? `n=${column.numeric_summary.count} · min=${column.numeric_summary.minimum} · max=${column.numeric_summary.maximum} · mean=${column.numeric_summary.mean}`
        : "Not applicable";
      row.append(name, type, missing, numeric);
      datasetColumns.appendChild(row);
    });
  }

  if (datasetResults) {
    datasetResults.classList.remove("hidden");
  }
}

function showNotebookSummary(notebook) {
  const rows = [
    ["Filename", notebook.filename],
    ["Format version", String(notebook.format_version)],
    ["Total cells", String(notebook.total_cells)],
    ["Code cells", String(notebook.code_cells)],
    ["Markdown cells", String(notebook.markdown_cells)],
    ["Raw cells", String(notebook.raw_cells)]
  ];

  rows.forEach(([key, value]) => {
    const row = document.createElement("tr");
    const label = document.createElement("td");
    const content = document.createElement("td");
    label.textContent = key;
    content.textContent = value;
    row.append(label, content);
    summaryBody.appendChild(row);
  });
}

function renderInvestigation(notebook) {
  const analysis = notebook.analysis;
  if (!analysis || !analysis.pipeline_graph || !Array.isArray(analysis.findings)) {
    return false;
  }

  document.getElementById("analysis-summary").textContent = analysis.analysis_summary;
  document.getElementById("overview-filename").textContent = notebook.filename;
  document.getElementById("overview-format-version").textContent = `nbformat ${notebook.format_version}`;
  const kernel = notebook.metadata?.kernelspec;
  const language = notebook.metadata?.language_info;
  const kernelLabel = kernel?.display_name || kernel?.name;
  const languageLabel = language?.name
    ? `${language.name}${language.version ? ` ${language.version}` : ""}`
    : kernel?.language;
  document.getElementById("overview-kernel-language").textContent =
    [kernelLabel, languageLabel].filter(Boolean).join(" · ") || "Not specified";
  document.getElementById("overview-total-cells").textContent = String(notebook.total_cells);
  document.getElementById("overview-cell-counts").textContent =
    `${notebook.code_cells} / ${notebook.markdown_cells} / ${notebook.raw_cells}`;
  renderLibraries(analysis.libraries || []);
  renderList("imports-list", (analysis.imports || []).map((item) =>
    `${item.module}${item.name !== item.module.split(".")[0] ? ` as ${item.name}` : ""} · cell ${item.cell_index + 1}:${item.line}`
  ), "No import statements recognized.");
  renderList("datasets-list", (analysis.dataset_references || []).map((item) =>
    `${item.operation}("${item.path}") · inferred · cell ${item.cell_index + 1}:${item.line}`
  ), "No recognizable dataset path references found.");

  const operationLabels = {
    data_source: "Data sources",
    feature_engineering: "Feature engineering",
    preprocessing: "Preprocessing",
    split: "Splits",
    model: "Model construction",
    training: "Training calls",
    prediction: "Prediction calls",
    evaluation: "Evaluation calls"
  };
  const operationItems = Object.entries(operationLabels).flatMap(([key, label]) => {
    const items = (analysis.operations && analysis.operations[key]) || [];
    return items.length ? [`${label}: ${items.map((item) => `${item.name} (cell ${item.cell_index + 1}:${item.line})`).join(", ")}`] : [];
  });
  renderList("operations-list", operationItems, "No supported ML operations were recognized.");
  document.getElementById("overview-limitations").textContent =
    (analysis.limitations || []).join(" ");

  analysis.external_dataset_findings = [];
  document.getElementById("finding-severity-filter").value = "all";
  document.getElementById("finding-category-filter").value = "all";
  overlapForm.reset();
  overlapResults.replaceChildren();
  overlapMessage.textContent = "";
  overlapMessage.className = "upload-message hidden";
  renderPipelineTrace(analysis.pipeline_trace);
  currentTraceNotebook = notebook;
  pipelineVersionSelect.value = "original";
  document.getElementById("pipeline-version-status").textContent =
    "Showing the uploaded original notebook. Findings and repair proposals remain anchored to this source.";
  renderFindings(getCurrentFindings());
  renderRepairCenter(getCurrentRepairProposals());
  renderOverviewCells(notebook.cells);
  renderCells(notebook.cells);
  return true;
}

function renderSelectedPipelineVersion() {
  const isCorrected = pipelineVersionSelect.value === "corrected";
  const notebook = isCorrected ? correctedNotebookAnalysis : currentNotebook;
  if (!notebook?.analysis?.pipeline_trace) {
    pipelineVersionSelect.value = "original";
    return;
  }
  currentTraceNotebook = notebook;
  renderPipelineTrace(notebook.analysis.pipeline_trace);
  renderCells(notebook.cells);
  document.getElementById("pipeline-version-status").textContent = isCorrected
    ? "Showing a fresh static analysis of the approved corrected notebook. The findings list remains anchored to the original upload."
    : "Showing the uploaded original notebook. Findings and repair proposals remain anchored to this source.";
}

function showOriginalPipelineVersion() {
  if (pipelineVersionSelect.value !== "original") {
    pipelineVersionSelect.value = "original";
    renderSelectedPipelineVersion();
  }
}

function renderLibraries(libraries) {
  const list = document.getElementById("libraries-list");
  list.replaceChildren();
  if (!libraries.length) {
    const empty = document.createElement("li");
    empty.className = "library-empty";
    empty.textContent = "No imported libraries recognized.";
    list.appendChild(empty);
    return;
  }

  libraries.forEach((library) => {
    const item = document.createElement("li");
    const chip = document.createElement("span");
    chip.className = "library-chip";
    chip.textContent = library;
    item.appendChild(chip);
    list.appendChild(item);
  });
}

function renderOverviewCells(cells) {
  const list = document.getElementById("overview-notebook-cells");
  list.replaceChildren();
  cells.forEach((cell) => {
    const item = document.createElement("li");
    item.className = `notebook-cell notebook-cell-${cell.cell_type}`;
    const header = document.createElement("div");
    header.className = "notebook-cell-header";
    const label = document.createElement("strong");
    label.textContent = `Cell ${cell.index + 1} · ${cell.cell_type}`;
    header.appendChild(label);

    if (cell.cell_type === "code") {
      const metadata = document.createElement("span");
      metadata.textContent =
        `Execution count: ${cell.execution_count ?? "not saved"} · Saved outputs: ${cell.has_outputs ? "yes" : "no"}`;
      header.appendChild(metadata);
    }

    const source = document.createElement("pre");
    source.className = "notebook-cell-source";
    source.textContent = cell.source || "(empty cell)";
    const inspect = document.createElement("button");
    inspect.type = "button";
    inspect.className = "text-button notebook-cell-inspect";
    inspect.textContent = "Open in Cell Explorer";
    inspect.addEventListener("click", () => {
      showOriginalPipelineVersion();
      selectCell(cell.index);
      window.location.hash = "#cells";
    });
    item.append(header, source, inspect);
    list.appendChild(item);
  });
}

function renderList(elementId, items, emptyMessage) {
  const list = document.getElementById(elementId);
  list.replaceChildren();
  const values = items.length ? items : [emptyMessage];
  values.forEach((value) => {
    const item = document.createElement("li");
    item.textContent = value;
    list.appendChild(item);
  });
}

const PIPELINE_TYPE_LABELS = {
  dataset_loading: "Dataset loading",
  data_cleaning: "Data cleaning",
  missing_value_handling: "Missing-value handling",
  data_encoding: "Data encoding",
  data_scaling: "Data scaling",
  feature_engineering: "Feature engineering",
  feature_selection: "Feature selection",
  train_test_split: "Train-test split",
  model_initialization: "Model initialization",
  model_training: "Model training",
  prediction: "Prediction",
  model_evaluation: "Model evaluation",
  preprocessing: "Preprocessing",
  unknown: "Unclassified operation"
};
const PIPELINE_STATUS_LABELS = {
  green: "No supported issue detected",
  amber: "Potential finding",
  red: "Confirmed finding",
  grey: "Insufficient evidence"
};

function isValidPipelineTrace(graph) {
  if (
    !graph ||
    !graph.metadata ||
    graph.metadata.trace_type !== "static_source_dependency_graph" ||
    !Array.isArray(graph.nodes) ||
    !Array.isArray(graph.edges) ||
    !Array.isArray(graph.findings) ||
    !Array.isArray(graph.unresolved_references)
  ) {
    return false;
  }
  const nodeIds = new Set();
  for (const node of graph.nodes) {
    if (
      !node ||
      typeof node.id !== "string" ||
      nodeIds.has(node.id) ||
      typeof node.operation_type !== "string" ||
      typeof node.display_label !== "string" ||
      typeof node.operation_name !== "string" ||
      !Number.isInteger(node.cell_index) ||
      !Number.isInteger(node.line) ||
      !Array.isArray(node.input_variables) ||
      !Array.isArray(node.output_variables) ||
      !Array.isArray(node.finding_ids) ||
      !Object.hasOwn(PIPELINE_STATUS_LABELS, node.status)
    ) {
      return false;
    }
    nodeIds.add(node.id);
  }
  const edgeIds = new Set();
  return graph.edges.every((edge) => {
    if (
      !edge ||
      typeof edge.id !== "string" ||
      edgeIds.has(edge.id) ||
      !nodeIds.has(edge.source) ||
      !nodeIds.has(edge.target) ||
      edge.source === edge.target ||
      !Array.isArray(edge.variables) ||
      typeof edge.relationship !== "string" ||
      typeof edge.explanation !== "string"
    ) {
      return false;
    }
    edgeIds.add(edge.id);
    return true;
  });
}

function renderPipelineTrace(graph) {
  const status = document.getElementById("pipeline-status");
  const error = document.getElementById("pipeline-error");
  const empty = document.getElementById("graph-empty");
  const viewport = document.getElementById("graph-viewport");
  const svg = document.getElementById("pipeline-graph");
  status.textContent = "Loading pipeline graph from notebook analysis…";
  error.classList.add("hidden");
  empty.classList.add("hidden");
  svg.replaceChildren();
  currentPipelineTrace = null;
  graphSelectedItem = null;
  graphSelectedFindingId = null;
  graphHighlightFindingPaths = false;
  pipelineGraphLayout = null;
  graphInitialViewBox = null;
  graphViewBox = null;
  document.getElementById("graph-highlight-findings").setAttribute("aria-pressed", "false");
  document.getElementById("graph-finding-filter").value = "all";

  if (!isValidPipelineTrace(graph)) {
    status.textContent = "Pipeline trace unavailable.";
    error.textContent =
      "The notebook analysis did not include a valid pipeline graph. The rest of the notebook analysis is still available.";
    error.classList.remove("hidden");
    viewport.classList.add("hidden");
    document.getElementById("graph-type-filters").replaceChildren();
    document.getElementById("graph-edges").replaceChildren();
    document.getElementById("graph-unresolved").replaceChildren();
    showGraphSelectionEmpty();
    return;
  }

  currentPipelineTrace = graph;
  document.getElementById("graph-type-filters").replaceChildren();
  const types = [...new Set(graph.nodes.map((node) => node.operation_type))].sort();
  types.forEach((type) => {
    const label = document.createElement("label");
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.value = type;
    checkbox.checked = true;
    const text = document.createElement("span");
    text.textContent = PIPELINE_TYPE_LABELS[type] || type;
    label.append(checkbox, text);
    document.getElementById("graph-type-filters").appendChild(label);
  });

  renderPipelineEdgeList(graph.edges);
  renderList(
    "graph-unresolved",
    graph.unresolved_references.map((reference) =>
      `${reference.variable}: ${reference.reason} Cell ${reference.source_ref.cell_index + 1}:${reference.source_ref.line}`
    ),
    "No unresolved input variables."
  );
  renderList(
    "lineage-nodes",
    (graph.lineage_nodes || []).map((node) =>
      `${node.variable} v${node.version} · ${node.operation_type} · ` +
      `${node.dataset_partition || "partition unknown"} · ` +
      `cell ${node.cell_index + 1}:${node.line} · ` +
      `parents: ${(node.parent_variables || []).join(", ") || "none"} · ` +
      `${node.confidence} confidence`
    ),
    "No top-level variable assignments were traced."
  );
  status.textContent = graph.nodes.length
    ? `${graph.nodes.length} recognized operation(s), ${graph.edges.length} source-supported dependency edge(s).`
    : "Analysis completed; no supported operation was detected.";
  renderPipelineSvg();
}

function renderPipelineEdgeList(edges) {
  const list = document.getElementById("graph-edges");
  list.replaceChildren();
  if (!edges.length) {
    const item = document.createElement("li");
    item.className = "empty-state";
    item.textContent = "No supported operation-to-operation dependencies were identified.";
    list.appendChild(item);
    return;
  }
  const nodes = new Map(currentPipelineTrace.nodes.map((node) => [node.id, node]));
  edges.forEach((edge) => {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.type = "button";
    button.className = "graph-edge-list-button";
    button.dataset.edgeId = edge.id;
    const source = nodes.get(edge.source);
    const target = nodes.get(edge.target);
    button.textContent =
      `${source ? source.operation_name : edge.source} → ${target ? target.operation_name : edge.target}` +
      (edge.variables.length ? ` · ${edge.variables.join(", ")}` : " · composed estimator");
    item.appendChild(button);
    list.appendChild(item);
  });
}

function visiblePipelineElements() {
  const enabledTypes = new Set(
    [...document.querySelectorAll("#graph-type-filters input:checked")]
      .map((checkbox) => checkbox.value)
  );
  const findingFilter = document.getElementById("graph-finding-filter").value;
  const nodes = currentPipelineTrace.nodes.filter((node) => {
    if (!enabledTypes.has(node.operation_type)) {
      return false;
    }
    if (findingFilter === "findings" && !node.finding_ids.length) {
      return false;
    }
    if (findingFilter === "no-findings" && node.finding_ids.length) {
      return false;
    }
    return true;
  });
  const visibleIds = new Set(nodes.map((node) => node.id));
  const edges = currentPipelineTrace.edges.filter(
    (edge) => visibleIds.has(edge.source) && visibleIds.has(edge.target)
  );
  return { nodes, edges };
}

function layoutPipelineGraph(nodes, edges) {
  const byId = new Map(nodes.map((node) => [node.id, node]));
  const incoming = new Map(nodes.map((node) => [node.id, 0]));
  const outgoing = new Map(nodes.map((node) => [node.id, []]));
  edges.forEach((edge) => {
    incoming.set(edge.target, incoming.get(edge.target) + 1);
    outgoing.get(edge.source).push(edge.target);
  });
  const sourceOrder = (leftId, rightId) => {
    const left = byId.get(leftId);
    const right = byId.get(rightId);
    return left.cell_index - right.cell_index || left.line - right.line || left.id.localeCompare(right.id);
  };
  const queue = [...nodes.filter((node) => incoming.get(node.id) === 0).map((node) => node.id)]
    .sort(sourceOrder);
  const ranks = new Map(nodes.map((node) => [node.id, 0]));
  const visited = new Set();
  while (queue.length) {
    const source = queue.shift();
    visited.add(source);
    outgoing.get(source).forEach((target) => {
      ranks.set(target, Math.max(ranks.get(target), ranks.get(source) + 1));
      incoming.set(target, incoming.get(target) - 1);
      if (incoming.get(target) === 0) {
        queue.push(target);
        queue.sort(sourceOrder);
      }
    });
  }
  nodes.filter((node) => !visited.has(node.id)).forEach((node) => {
    ranks.set(node.id, Math.max(0, node.cell_index));
  });

  const layers = new Map();
  nodes.forEach((node) => {
    const rank = ranks.get(node.id);
    if (!layers.has(rank)) {
      layers.set(rank, []);
    }
    layers.get(rank).push(node);
  });
  const positions = new Map();
  let maxLayerSize = 1;
  [...layers.keys()].sort((a, b) => a - b).forEach((rank) => {
    const layer = layers.get(rank).sort((a, b) =>
      a.cell_index - b.cell_index || a.line - b.line || a.id.localeCompare(b.id)
    );
    maxLayerSize = Math.max(maxLayerSize, layer.length);
    layer.forEach((node, index) => {
      positions.set(node.id, { x: 54 + rank * 250, y: 62 + index * 142 });
    });
  });
  const maxRank = Math.max(0, ...ranks.values());
  return {
    positions,
    width: Math.max(620, 108 + (maxRank + 1) * 250),
    height: Math.max(500, 124 + maxLayerSize * 142)
  };
}

function renderPipelineSvg() {
  if (!currentPipelineTrace) {
    return;
  }
  const svg = document.getElementById("pipeline-graph");
  const viewport = document.getElementById("graph-viewport");
  const empty = document.getElementById("graph-empty");
  const { nodes, edges } = visiblePipelineElements();
  if (!nodes.length) {
    svg.replaceChildren();
    viewport.classList.add("hidden");
    empty.textContent = currentPipelineTrace.nodes.length
      ? "No operations match the selected graph filters."
      : "No supported pipeline operations were identified in this notebook.";
    empty.classList.remove("hidden");
    pipelineGraphLayout = null;
    return;
  }

  viewport.classList.remove("hidden");
  empty.classList.add("hidden");
  pipelineGraphLayout = layoutPipelineGraph(nodes, edges);
  const { width, height, positions } = pipelineGraphLayout;
  const svgNamespace = "http://www.w3.org/2000/svg";
  svg.replaceChildren();
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);
  svg.setAttribute("preserveAspectRatio", "xMidYMid meet");

  const defs = document.createElementNS(svgNamespace, "defs");
  const marker = document.createElementNS(svgNamespace, "marker");
  marker.setAttribute("id", "pipeline-arrow");
  marker.setAttribute("viewBox", "0 0 10 10");
  marker.setAttribute("refX", "9");
  marker.setAttribute("refY", "5");
  marker.setAttribute("markerWidth", "7");
  marker.setAttribute("markerHeight", "7");
  marker.setAttribute("orient", "auto");
  const arrow = document.createElementNS(svgNamespace, "path");
  arrow.setAttribute("d", "M 0 0 L 10 5 L 0 10 z");
  arrow.setAttribute("class", "graph-arrow");
  marker.appendChild(arrow);
  defs.appendChild(marker);
  svg.appendChild(defs);

  const scene = document.createElementNS(svgNamespace, "g");
  scene.setAttribute("class", "graph-scene");
  const visibleIds = new Set(nodes.map((node) => node.id));
  const highlighted = graphHighlightedElements();
  edges.forEach((edge) => {
    const source = positions.get(edge.source);
    const target = positions.get(edge.target);
    const startX = source.x + 184;
    const startY = source.y + 42;
    const endX = target.x;
    const endY = target.y + 42;
    const controlX = startX + Math.max(38, (endX - startX) / 2);
    const path = document.createElementNS(svgNamespace, "path");
    path.setAttribute(
      "d",
      `M ${startX} ${startY} C ${controlX} ${startY}, ${controlX} ${endY}, ${endX} ${endY}`
    );
    path.setAttribute("class", "pipeline-edge");
    path.setAttribute("marker-end", "url(#pipeline-arrow)");
    path.setAttribute("tabindex", "0");
    path.setAttribute("role", "button");
    path.setAttribute(
      "aria-label",
      `Dependency from ${currentPipelineTrace.nodes.find((node) => node.id === edge.source).operation_name} to ${currentPipelineTrace.nodes.find((node) => node.id === edge.target).operation_name}`
    );
    path.dataset.edgeId = edge.id;
    path.dataset.sourceNode = edge.source;
    path.dataset.targetNode = edge.target;
    path.dataset.relationship = edge.relationship;
    path.dataset.highlighted = String(highlighted.edges.has(edge.id));
    path.dataset.selected = String(
      graphSelectedItem?.type === "edge" && graphSelectedItem.item.id === edge.id
    );
    path.dataset.dimmed = String(highlighted.active && !highlighted.edges.has(edge.id));
    path.addEventListener("click", (event) => {
      event.stopPropagation();
      selectPipelineEdge(edge.id);
    });
    path.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        selectPipelineEdge(edge.id);
      }
    });
    const title = document.createElementNS(svgNamespace, "title");
    title.textContent = edge.explanation;
    path.appendChild(title);
    scene.appendChild(path);

    if (edge.variables.length) {
      const label = document.createElementNS(svgNamespace, "text");
      label.setAttribute("x", String((startX + endX) / 2));
      label.setAttribute("y", String((startY + endY) / 2 - 7));
      label.setAttribute("class", "pipeline-edge-label");
      label.setAttribute("text-anchor", "middle");
      label.textContent = edge.variables.join(", ");
      scene.appendChild(label);
    }
  });

  nodes.forEach((node) => {
    const point = positions.get(node.id);
    const group = document.createElementNS(svgNamespace, "g");
    group.setAttribute("class", `pipeline-node node-${node.operation_type}`);
    group.setAttribute("role", "button");
    group.setAttribute("tabindex", "0");
    group.setAttribute("aria-pressed", String(
      graphSelectedItem?.type === "node" && graphSelectedItem.item.id === node.id
    ));
    group.setAttribute(
      "aria-label",
      `${node.operation_name}, ${node.display_label}, cell ${node.cell_index + 1}, line ${node.line}; ${PIPELINE_STATUS_LABELS[node.status]}`
    );
    group.dataset.nodeId = node.id;
    group.dataset.cellIndex = String(node.cell_index);
    group.dataset.status = node.status;
    group.dataset.highlighted = String(highlighted.nodes.has(node.id));
    group.dataset.dimmed = String(highlighted.active && !highlighted.nodes.has(node.id));
    group.dataset.selected = String(
      graphSelectedItem?.type === "node" && graphSelectedItem.item.id === node.id
    );
    group.addEventListener("click", () => selectPipelineNodeById(node.id));
    group.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        selectPipelineNodeById(node.id);
      }
    });
    const title = document.createElementNS(svgNamespace, "title");
    title.textContent = `${node.source}\n${PIPELINE_STATUS_LABELS[node.status]}`;
    group.appendChild(title);

    const shape = document.createElementNS(svgNamespace, "rect");
    shape.setAttribute("x", String(point.x));
    shape.setAttribute("y", String(point.y));
    shape.setAttribute("width", "184");
    shape.setAttribute("height", "84");
    shape.setAttribute("rx", "9");
    shape.setAttribute("class", "pipeline-node-shape");
    group.appendChild(shape);

    const label = document.createElementNS(svgNamespace, "text");
    label.setAttribute("x", String(point.x + 13));
    label.setAttribute("y", String(point.y + 21));
    label.setAttribute("class", "pipeline-node-label");
    label.textContent = node.display_label;
    group.appendChild(label);

    const name = document.createElementNS(svgNamespace, "text");
    name.setAttribute("x", String(point.x + 13));
    name.setAttribute("y", String(point.y + 43));
    name.setAttribute("class", "pipeline-node-name");
    name.textContent = truncateGraphLabel(node.operation_name, 25);
    group.appendChild(name);

    const location = document.createElementNS(svgNamespace, "text");
    location.setAttribute("x", String(point.x + 13));
    location.setAttribute("y", String(point.y + 66));
    location.setAttribute("class", "pipeline-node-location");
    location.textContent = `Cell ${node.cell_index + 1} · line ${node.line}`;
    group.appendChild(location);

    const statusMark = document.createElementNS(svgNamespace, "text");
    statusMark.setAttribute("x", String(point.x + 166));
    statusMark.setAttribute("y", String(point.y + 17));
    statusMark.setAttribute("class", `node-status-mark status-mark-${node.status}`);
    statusMark.textContent = { green: "✓", amber: "!", red: "✕", grey: "?" }[node.status];
    group.appendChild(statusMark);
    scene.appendChild(group);
  });
  svg.appendChild(scene);

  if (!graphInitialViewBox || graphInitialViewBox.width !== width || graphInitialViewBox.height !== height) {
    graphInitialViewBox = { x: 0, y: 0, width, height };
    graphViewBox = { ...graphInitialViewBox };
  } else if (graphViewBox) {
    graphViewBox = { ...graphViewBox };
  }
  updatePipelineViewBox();
  if (graphSelectedItem) {
    renderGraphItemDetails(graphSelectedItem);
  } else {
    showGraphSelectionEmpty();
  }
}

function truncateGraphLabel(label, maxLength) {
  return label.length > maxLength ? `${label.slice(0, maxLength - 1)}…` : label;
}

function graphHighlightedElements() {
  const nodes = new Set();
  const edges = new Set();
  if (graphSelectedItem?.type === "node") {
    const seed = graphSelectedItem.item.id;
    nodes.add(seed);
    traverseGraph(seed, "upstream").forEach((id) => nodes.add(id));
    traverseGraph(seed, "downstream").forEach((id) => nodes.add(id));
    currentPipelineTrace.edges.forEach((edge) => {
      if (nodes.has(edge.source) && nodes.has(edge.target)) {
        edges.add(edge.id);
      }
    });
  } else if (graphSelectedItem?.type === "edge") {
    nodes.add(graphSelectedItem.item.source);
    nodes.add(graphSelectedItem.item.target);
    edges.add(graphSelectedItem.item.id);
  }
  if (graphHighlightFindingPaths) {
    const findingNodes = currentPipelineTrace.nodes.filter((node) =>
      graphSelectedFindingId
        ? node.finding_ids.includes(graphSelectedFindingId)
        : node.finding_ids.length > 0
    );
    findingNodes.forEach((node) => {
      nodes.add(node.id);
      traverseGraph(node.id, "upstream").forEach((id) => nodes.add(id));
    });
    currentPipelineTrace.edges.forEach((edge) => {
      if (nodes.has(edge.source) && nodes.has(edge.target)) {
        edges.add(edge.id);
      }
    });
  }
  const active = Boolean(graphSelectedItem || graphHighlightFindingPaths);
  return { nodes, edges, active };
}

function traverseGraph(startId, direction) {
  const result = new Set();
  const queue = [startId];
  while (queue.length) {
    const current = queue.shift();
    const next = currentPipelineTrace.edges
      .filter((edge) => direction === "upstream" ? edge.target === current : edge.source === current)
      .map((edge) => direction === "upstream" ? edge.source : edge.target);
    next.forEach((id) => {
      if (!result.has(id)) {
        result.add(id);
        queue.push(id);
      }
    });
  }
  return result;
}

function selectPipelineNodeById(nodeId) {
  const node = currentPipelineTrace.nodes.find((candidate) => candidate.id === nodeId);
  if (!node) {
    return;
  }
  graphSelectedItem = { type: "node", item: node };
  renderPipelineSvg();
}

function selectPipelineEdge(edgeId) {
  const edge = currentPipelineTrace?.edges.find((candidate) => candidate.id === edgeId);
  if (!edge) {
    return;
  }
  graphSelectedItem = { type: "edge", item: edge };
  renderPipelineSvg();
}

function showGraphSelectionEmpty() {
  document.getElementById("graph-selection-empty").classList.remove("hidden");
  document.getElementById("graph-node-details").classList.add("hidden");
  document.getElementById("graph-edge-details").classList.add("hidden");
}

function renderGraphItemDetails(selection) {
  document.getElementById("graph-selection-empty").classList.add("hidden");
  const nodeDetails = document.getElementById("graph-node-details");
  const edgeDetails = document.getElementById("graph-edge-details");
  nodeDetails.classList.toggle("hidden", selection.type !== "node");
  edgeDetails.classList.toggle("hidden", selection.type !== "edge");
  if (selection.type === "node") {
    const node = selection.item;
    const edgeMap = currentPipelineTrace.edges;
    const upstream = edgeMap.filter((edge) => edge.target === node.id);
    const downstream = edgeMap.filter((edge) => edge.source === node.id);
    const byId = new Map(currentPipelineTrace.nodes.map((item) => [item.id, item]));
    document.getElementById("graph-node-heading").textContent = node.operation_name;
    document.getElementById("graph-node-type").textContent = node.display_label;
    document.getElementById("graph-node-location").textContent =
      `Cell ${node.cell_index + 1}, line ${node.line}`;
    document.getElementById("graph-node-execution").textContent =
      node.execution_count === null
        ? "No saved execution count"
        : `Saved execution count ${node.execution_count} (metadata only)`;
    document.getElementById("graph-node-evidence").textContent =
      `${PIPELINE_STATUS_LABELS[node.status]} · ${node.evidence_status}`;
    document.getElementById("graph-node-inputs").textContent =
      node.input_variables.join(", ") || "No inputs recognized";
    document.getElementById("graph-node-outputs").textContent =
      node.output_variables.join(", ") || "No outputs recognized";
    document.getElementById("graph-node-upstream").textContent = upstream.length
      ? upstream.map((edge) => byId.get(edge.source)?.operation_name || edge.source).join(", ")
      : "No connected upstream operation";
    document.getElementById("graph-node-downstream").textContent = downstream.length
      ? downstream.map((edge) => byId.get(edge.target)?.operation_name || edge.target).join(", ")
      : "No connected downstream operation";
    const findings = currentPipelineTrace.findings.filter((finding) =>
      node.finding_ids.includes(finding.id)
    );
    document.getElementById("graph-node-findings").textContent = findings.length
      ? findings.map((finding) => `${finding.title} (${finding.status})`).join("; ")
      : "No supported finding at this source location";
    document.getElementById("graph-node-source").textContent = node.source || "Source snippet unavailable.";
    document.getElementById("graph-inspect-source").disabled = !Number.isInteger(node.cell_index);
  } else {
    const edge = selection.item;
    const byId = new Map(currentPipelineTrace.nodes.map((item) => [item.id, item]));
    document.getElementById("graph-edge-source").textContent =
      byId.get(edge.source)?.operation_name || edge.source;
    document.getElementById("graph-edge-target").textContent =
      byId.get(edge.target)?.operation_name || edge.target;
    document.getElementById("graph-edge-variables").textContent =
      edge.variables.join(", ") || "No variable names (pipeline composition)";
    document.getElementById("graph-edge-relationship").textContent =
      edge.relationship.replaceAll("_", " ");
    document.getElementById("graph-edge-confidence").textContent =
      `${edge.dependency_confidence} · ${edge.evidence_status}`;
    document.getElementById("graph-edge-explanation").textContent = edge.explanation;
  }
}

function updatePipelineViewBox() {
  if (!graphViewBox) {
    return;
  }
  document.getElementById("pipeline-graph").setAttribute(
    "viewBox",
    `${graphViewBox.x} ${graphViewBox.y} ${graphViewBox.width} ${graphViewBox.height}`
  );
}

function fitPipelineGraph() {
  if (!pipelineGraphLayout) {
    return;
  }
  const viewport = document.getElementById("graph-viewport");
  const aspect = viewport.clientWidth && viewport.clientHeight
    ? viewport.clientWidth / viewport.clientHeight
    : pipelineGraphLayout.width / pipelineGraphLayout.height;
  const width = Math.max(
    pipelineGraphLayout.width,
    pipelineGraphLayout.height * aspect
  );
  const height = Math.max(
    pipelineGraphLayout.height,
    pipelineGraphLayout.width / aspect
  );
  graphViewBox = {
    x: (pipelineGraphLayout.width - width) / 2,
    y: (pipelineGraphLayout.height - height) / 2,
    width,
    height
  };
  updatePipelineViewBox();
}

function resetPipelineGraph() {
  if (!graphInitialViewBox) {
    return;
  }
  graphViewBox = { ...graphInitialViewBox };
  updatePipelineViewBox();
}

function zoomPipelineGraph(factor) {
  if (!graphViewBox) {
    return;
  }
  const width = graphViewBox.width * factor;
  const height = graphViewBox.height * factor;
  graphViewBox = {
    x: graphViewBox.x + (graphViewBox.width - width) / 2,
    y: graphViewBox.y + (graphViewBox.height - height) / 2,
    width,
    height
  };
  updatePipelineViewBox();
}

function highlightGraphForFinding(finding) {
  if (!currentPipelineTrace) {
    return;
  }
  graphSelectedItem = null;
  graphSelectedFindingId = finding.id;
  graphHighlightFindingPaths = true;
  document.getElementById("graph-highlight-findings").setAttribute("aria-pressed", "true");
  renderPipelineSvg();
  window.location.hash = "#pipeline";
}

function getCurrentFindings() {
  if (!currentNotebook || !currentNotebook.analysis) {
    return [];
  }
  return [
    ...(currentNotebook.analysis.findings || []),
    ...(currentNotebook.analysis.external_dataset_findings || []),
    ...(currentNotebook.analysis.experiment_history_findings || [])
  ];
}

function openFindingPipelineNode(finding, nodeId) {
  if (!currentPipelineTrace || !nodeId) {
    return;
  }
  const node = currentPipelineTrace.nodes.find((item) => item.id === nodeId);
  if (!node) {
    return;
  }
  document.querySelectorAll("#graph-type-filters input").forEach((checkbox) => {
    checkbox.checked = true;
  });
  document.getElementById("graph-finding-filter").value = "all";
  graphSelectedFindingId = finding.id;
  graphHighlightFindingPaths = true;
  document.getElementById("graph-highlight-findings").setAttribute("aria-pressed", "true");
  graphSelectedItem = { type: "node", item: node };
  renderPipelineSvg();
  window.location.hash = "#pipeline";
}

function renderFindings(findings) {
  const list = document.getElementById("findings-list");
  const severityFilter = document.getElementById("finding-severity-filter");
  const categoryFilter = document.getElementById("finding-category-filter");
  const previousCategory = categoryFilter.value;
  const categories = [...new Set(findings.map((finding) => finding.category || "other"))].sort();
  categoryFilter.replaceChildren(new Option("All categories", "all"));
  categories.forEach((category) => {
    categoryFilter.add(new Option(category.replaceAll("_", " "), category));
  });
  categoryFilter.value = categories.includes(previousCategory) ? previousCategory : "all";

  const counts = findings.reduce((totals, finding) => {
    totals[finding.severity] = (totals[finding.severity] || 0) + 1;
    return totals;
  }, {});
  const distribution = Object.entries(counts)
    .map(([severity, count]) => `${count} ${severity}`)
    .join(" · ");
  document.getElementById("findings-summary").textContent =
    `${findings.length} total finding(s)` + (distribution ? ` · ${distribution}` : "");

  const visibleFindings = findings.filter((finding) =>
    (severityFilter.value === "all" || finding.severity === severityFilter.value) &&
    (categoryFilter.value === "all" || finding.category === categoryFilter.value)
  );
  list.replaceChildren();
  document.getElementById("findings-empty").classList.toggle("hidden", visibleFindings.length > 0);

  visibleFindings.forEach((finding) => {
    const item = document.createElement("li");
    item.className = "finding-card";
    item.dataset.findingId = finding.id;
    const heading = document.createElement("h3");
    heading.className = "finding-heading";
    heading.textContent = finding.title;
    const meta = document.createElement("p");
    meta.className = "finding-meta";
    meta.textContent =
      `${finding.category.replaceAll("_", " ")} · ${finding.severity} severity · ` +
      `${finding.confidence} confidence · ${finding.classification.replaceAll("_", " ")}`;
    const description = document.createElement("p");
    description.className = "finding-description";
    description.textContent = finding.description;
    const variables = document.createElement("p");
    variables.className = "finding-meta";
    variables.textContent = `Relevant variables: ${
      (finding.related_variables || []).join(", ") || "Not identified"
    }`;
    const explanation = document.createElement("p");
    explanation.className = "finding-description";
    explanation.textContent = `${finding.risk_explanation || finding.explanation} Recommended correction: ${finding.recommendation}`;
    item.append(heading, meta, description, variables, explanation);
    if (finding.potential_impact) {
      const impact = document.createElement("p");
      impact.className = "finding-meta";
      impact.textContent = `Potential impact: ${finding.potential_impact}`;
      item.appendChild(impact);
    }

    const evidence = finding.source_code_evidence || finding.evidence || [];
    evidence.forEach((reference) => {
      const evidenceBlock = document.createElement("pre");
      evidenceBlock.className = "finding-evidence";
      if (reference.snippet) {
        evidenceBlock.textContent =
          `Cell ${Number.isInteger(reference.cell_index) ? reference.cell_index + 1 : "dataset"}` +
          `${Number.isInteger(reference.line) ? ` · line ${reference.line}` : ""}\n${reference.snippet}`;
      } else {
        evidenceBlock.textContent = Object.entries(reference)
          .map(([key, value]) => `${key.replaceAll("_", " ")}: ${String(value)}`)
          .join("\n");
      }
      item.appendChild(evidenceBlock);
    });

    const limitations = finding.limitations || (finding.caveat ? [finding.caveat] : []);
    limitations.forEach((limitation) => {
      const caveat = document.createElement("p");
      caveat.className = "finding-caveat";
      caveat.textContent = `Limitation: ${limitation}`;
      item.appendChild(caveat);
    });

    const actions = document.createElement("div");
    actions.className = "finding-actions";
    if ((finding.cell_indices || []).length) {
      const sourceButton = document.createElement("button");
      sourceButton.type = "button";
      sourceButton.className = "finding-select";
      sourceButton.dataset.findingAction = "source";
      sourceButton.dataset.findingId = finding.id;
      sourceButton.textContent =
        `Open source cell${finding.cell_indices.length === 1 ? "" : "s"} ` +
        finding.cell_indices.map((index) => index + 1).join(", ");
      actions.appendChild(sourceButton);
    }
    (finding.related_pipeline_node_ids || []).forEach((nodeId) => {
      const node = currentPipelineTrace?.nodes.find((candidate) => candidate.id === nodeId);
      if (!node) {
        return;
      }
      const nodeButton = document.createElement("button");
      nodeButton.type = "button";
      nodeButton.className = "finding-select";
      nodeButton.dataset.findingAction = "pipeline";
      nodeButton.dataset.findingId = finding.id;
      nodeButton.dataset.nodeId = nodeId;
      nodeButton.textContent = `Open pipeline node · ${node.operation_name}`;
      actions.appendChild(nodeButton);
    });
    if ((finding.related_pipeline_node_ids || []).length) {
      const pathButton = document.createElement("button");
      pathButton.type = "button";
      pathButton.className = "finding-select";
      pathButton.dataset.findingAction = "path";
      pathButton.dataset.findingId = finding.id;
      pathButton.textContent = "Highlight related pipeline path";
      actions.appendChild(pathButton);
    }
    const aiExplainBtn = document.createElement("button");
    aiExplainBtn.type = "button";
    aiExplainBtn.className = "finding-select ai-trigger-btn";
    aiExplainBtn.dataset.findingAction = "ai-explain";
    aiExplainBtn.dataset.findingId = finding.id;
    aiExplainBtn.textContent = "Ask AI about finding";
    actions.appendChild(aiExplainBtn);
    if (finding.cell_indices && finding.cell_indices.length) {
      const aiRepairBtn = document.createElement("button");
      aiRepairBtn.type = "button";
      aiRepairBtn.className = "finding-select ai-trigger-btn";
      aiRepairBtn.dataset.findingAction = "ai-repair";
      aiRepairBtn.dataset.findingId = finding.id;
      aiRepairBtn.textContent = "Propose AI fix";
      actions.appendChild(aiRepairBtn);
    }
    if (actions.childElementCount) {
      item.appendChild(actions);
    }
    list.appendChild(item);
  });
}

function renderRepairCenter(repairs) {
  const list = document.getElementById("repairs-list");
  list.replaceChildren();
  document.getElementById("repair-total-findings").textContent = String(repairs.length);
  document.getElementById("repairable-findings").textContent = String(
    repairs.filter((repair) => repair.repair_status === "automatically_repairable").length
  );
  document.getElementById("manual-findings").textContent = String(
    repairs.filter((repair) => repair.repair_status !== "automatically_repairable").length
  );
  document.getElementById("repairs-empty").classList.toggle("hidden", repairs.length > 0);
  document.getElementById("repairs-status").textContent = repairs.length
    ? "Every finding has a repair classification. Approve only proposals you have reviewed."
    : "No findings were returned by the source analysis.";

  repairs.forEach((repair) => {
    const card = document.createElement("article");
    card.className = "workspace-card repair-card";
    const heading = document.createElement("h3");
    heading.textContent = repair.finding_title || repair.finding_id;
    const status = document.createElement("p");
    status.className = "repair-status";
    status.textContent =
      `${(repair.repair_status || "unknown").replaceAll("_", " ")} · ` +
      `${(repair.validation_status || "not validated").replaceAll("_", " ")}`;
    const category = document.createElement("p");
    category.className = "finding-meta";
    category.textContent =
      `${(repair.finding_category || "other").replaceAll("_", " ")} · ` +
      `cell${repair.affected_cells.length === 1 ? "" : "s"} ` +
      (repair.affected_cells.length
        ? repair.affected_cells.map((index) => index + 1).join(", ")
        : "not identified");
    const explanation = document.createElement("p");
    explanation.className = "finding-description";
    explanation.textContent = repair.explanation || repair.reason || "";
    card.append(heading, status, category, explanation);

    const validation = document.createElement("p");
    validation.className = "finding-caveat";
    validation.textContent = `Validation: ${Object.entries(repair.validation || {})
      .map(([name, value]) => `${name.replaceAll("_", " ")} — ${String(value)}`)
      .join("; ") || "not available"}. Experiment verification was not performed.`;
    card.appendChild(validation);

    (repair.limitations || []).forEach((limitation) => {
      const note = document.createElement("p");
      note.className = "finding-caveat";
      note.textContent = `Limitation: ${limitation}`;
      card.appendChild(note);
    });

    (repair.cell_changes || []).forEach((change) => {
      const originalLabel = document.createElement("h4");
      originalLabel.textContent = `Original code · cell ${change.cell_index + 1}`;
      const original = document.createElement("pre");
      original.className = "repair-code";
      original.textContent = change.original_code;
      const correctedLabel = document.createElement("h4");
      correctedLabel.textContent = `Proposed code · cell ${change.cell_index + 1}`;
      const corrected = document.createElement("pre");
      corrected.className = "repair-code";
      corrected.textContent = change.corrected_code;
      const diffLabel = document.createElement("h4");
      diffLabel.textContent = "Code changes";
      const diff = document.createElement("pre");
      diff.className = "repair-diff";
      diff.textContent = formatRepairDiff(change.original_code, change.corrected_code);
      card.append(originalLabel, original, correctedLabel, corrected, diffLabel, diff);
    });

    if (repair.repair_status === "automatically_repairable") {
      const actions = document.createElement("div");
      actions.className = "finding-actions";
      const decision = repairDecisions.get(repair.repair_id);
      const approve = document.createElement("button");
      approve.type = "button";
      approve.className = "btn";
      approve.dataset.repairAction = "approved";
      approve.dataset.repairId = repair.repair_id;
      approve.textContent = decision === "approved" ? "Approved" : "Approve repair";
      approve.setAttribute("aria-pressed", String(decision === "approved"));
      const reject = document.createElement("button");
      reject.type = "button";
      reject.className = "text-button";
      reject.dataset.repairAction = "rejected";
      reject.dataset.repairId = repair.repair_id;
      reject.textContent = decision === "rejected" ? "Rejected" : "Reject repair";
      reject.setAttribute("aria-pressed", String(decision === "rejected"));
      actions.append(approve, reject);
      card.appendChild(actions);
    }
    list.appendChild(card);
  });

  const approvedCount = [...repairDecisions.values()].filter((item) => item === "approved").length;
  document.getElementById("download-repaired-notebook").disabled = approvedCount === 0;
}

function getCurrentRepairProposals() {
  if (!currentNotebook?.analysis) {
    return [];
  }
  const notebookRepairs = currentNotebook.analysis.repairs || [];
  const datasetRepairs = (currentNotebook.analysis.external_dataset_findings || []).map((finding) => ({
    repair_id: `dataset-${finding.id}`,
    finding_id: finding.id,
    finding_category: finding.category,
    finding_title: finding.title,
    repair_status: "requires_manual_intervention",
    validation_status: "not_applicable",
    affected_cells: [],
    cell_changes: [],
    explanation: "This dataset comparison result is not linked to a notebook split statement. Review the split and entity/group semantics manually.",
    reason: finding.recommendation,
    validation: {
      python_syntax: "not_run",
      variable_references: "not_run",
      finding_pattern: "not_addressed",
      experiment_verification: "not_performed"
    },
    limitations: finding.limitations || []
  }));
  return [...notebookRepairs, ...datasetRepairs];
}

function formatRepairDiff(original, corrected) {
  const before = original.split(/\r?\n/);
  const after = corrected.split(/\r?\n/);
  let prefix = 0;
  while (prefix < before.length && prefix < after.length && before[prefix] === after[prefix]) {
    prefix += 1;
  }
  let suffix = 0;
  while (
    suffix < before.length - prefix &&
    suffix < after.length - prefix &&
    before[before.length - 1 - suffix] === after[after.length - 1 - suffix]
  ) {
    suffix += 1;
  }
  const removed = before.slice(prefix, before.length - suffix);
  const added = after.slice(prefix, after.length - suffix);
  return [
    ...removed.map((line) => `- ${line}`),
    ...added.map((line) => `+ ${line}`)
  ].join("\n");
}

document.getElementById("download-repaired-notebook").addEventListener("click", async (event) => {
  const message = document.getElementById("repair-download-message");
  const approvedIds = [...repairDecisions.entries()]
    .filter(([, decision]) => decision === "approved")
    .map(([repairId]) => repairId);
  if (!currentNotebookFile || !currentNotebookId || !currentNotebookToken || !approvedIds.length) {
    message.textContent = "Approve at least one repair before generating a notebook.";
    message.className = "upload-message error";
    return;
  }

  const button = event.currentTarget;
  button.disabled = true;
  button.textContent = "Generating…";
  message.textContent = "Validating approved changes and generating a separate notebook…";
  message.className = "upload-message loading";
  try {
    const formData = new FormData();
    formData.append("file", currentNotebookFile);
    formData.append("repair_ids", JSON.stringify(approvedIds));
    formData.append("notebook_id", currentNotebookId);
    formData.append(
      "research_objective",
      currentNotebook.analysis?.temporal_analysis?.objective || "unspecified"
    );
    const response = await fetch(`${API_BASE_URL}/api/notebooks/repairs/generate`, {
      method: "POST",
      headers: { Authorization: `Bearer ${currentNotebookToken}` },
      body: formData
    });
    if (!response.ok) {
      let data = null;
      try {
        data = await response.json();
      } catch {
        data = null;
      }
      const errorMessage = data?.detail?.message || "The corrected notebook could not be generated.";
      throw new Error(errorMessage);
    }

    const blob = await response.blob();
    const generatedNotebookId = response.headers.get("X-CodeTrace-Notebook-ID");
    if (!generatedNotebookId) {
      throw new Error("The generated notebook could not be associated with this experiment.");
    }
    correctedNotebookId = generatedNotebookId;
    correctedNotebookAnalysis = null;
    pipelineVersionSelect.replaceChildren(new Option("Original notebook", "original"));
    pipelineVersionSelect.value = "original";
    renderSelectedPipelineVersion();
    let correctedOption = executionNotebookSelect.querySelector(
      'option[value="corrected"]'
    );
    if (!correctedOption) {
      correctedOption = new Option("", "corrected");
      executionNotebookSelect.add(correctedOption);
    }
    correctedOption.textContent = "Approved corrected notebook";
    updateVerificationButtonState();
    updatePairedExperimentButtonState();
    let traceWarning = null;
    try {
      const analysisResponse = await fetch(
        `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/versions/${encodeURIComponent(correctedNotebookId)}/analysis`,
        { headers: { Authorization: `Bearer ${currentNotebookToken}` }, cache: "no-store" }
      );
      const analysisData = await analysisResponse.json();
      if (!analysisResponse.ok) {
        throw new Error(
          analysisData?.detail?.message || "Corrected notebook analysis is unavailable."
        );
      }
      if (
        !analysisData.notebook?.analysis?.pipeline_trace ||
        !Array.isArray(analysisData.notebook.cells)
      ) {
        throw new Error("The corrected notebook analysis response was incomplete.");
      }
      correctedNotebookAnalysis = analysisData.notebook;
      pipelineVersionSelect.replaceChildren(
        new Option("Original notebook", "original"),
        new Option("Approved corrected notebook", "corrected")
      );
      pipelineVersionSelect.value = "corrected";
      renderSelectedPipelineVersion();
    } catch (error) {
      traceWarning = error instanceof Error
        ? error.message
        : "Corrected notebook analysis is unavailable.";
      document.getElementById("pipeline-version-status").textContent =
        `The corrected notebook was generated, but its source trace could not be loaded: ${traceWarning}`;
    }
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${currentNotebook.filename.replace(/\.ipynb$/i, "")}-repaired.ipynb`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    message.textContent = traceWarning
      ? `Approved corrected notebook generated and downloaded, but its pipeline trace could not be refreshed: ${traceWarning}`
      : "Approved corrected notebook generated and downloaded. Its trace now reflects the corrected source; starting paired experiments still requires an explicit action in Experiments.";
    message.className = traceWarning ? "upload-message error" : "upload-message success";
  } catch (error) {
    message.textContent = error instanceof Error ? error.message : "The corrected notebook could not be generated.";
    message.className = "upload-message error";
  } finally {
    button.textContent = "Generate corrected notebook";
    renderRepairCenter(getCurrentRepairProposals());
  }
});

function renderCells(cells) {
  cellSelector.replaceChildren();
  cells.forEach((cell) => {
    const option = document.createElement("option");
    option.value = String(cell.index);
    option.textContent = `Cell ${cell.index + 1} · ${cell.cell_type}`;
    cellSelector.appendChild(option);
  });
  if (cells.length) {
    selectCell(0);
  } else {
    cellMeta.textContent = "This notebook has no cells.";
    cellSource.textContent = "";
  }
}

function selectCell(index) {
  const notebook = currentTraceNotebook || currentNotebook;
  if (!notebook || !Number.isInteger(index) || !notebook.cells[index]) {
    return;
  }
  const cell = notebook.cells[index];
  cellSelector.value = String(index);
  cellMeta.textContent = `Cell ${cell.index + 1} · ${cell.cell_type}` +
    (cell.cell_type === "code"
      ? ` · execution count: ${cell.execution_count ?? "not saved"} · saved outputs: ${cell.has_outputs ? "yes" : "no"}`
      : "");
  cellSource.textContent = cell.source;
}

generateReportButton.addEventListener("click", async () => {
  if (!currentNotebookId || !currentNotebookToken) {
    showReportStatus("Upload a notebook before generating its report.", "error");
    return;
  }
  generateReportButton.disabled = true;
  generateReportButton.textContent = "Generating…";
  showReportStatus("Collecting saved analysis and workflow records…", "loading");
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/reports`,
      {
        method: "POST",
        headers: { Authorization: `Bearer ${currentNotebookToken}` }
      }
    );
    const report = await response.json();
    if (!response.ok) {
      throw new Error(report?.detail?.message || "The report could not be generated.");
    }
    renderReportCard(report);
    showReportStatus(
      `Report ${report.report_id} saved · ${new Date(report.generated_at).toLocaleString()} · ` +
      `${report.status === "completed" ? "Completed" : "Partially available"}.`,
      report.status === "completed" ? "success" : "loading"
    );
    await loadReportArtifacts();
  } catch (error) {
    showReportStatus(
      error instanceof Error ? error.message : "The report could not be generated.",
      "error"
    );
  } finally {
    generateReportButton.disabled = false;
    generateReportButton.textContent = "Generate report";
  }
});

loadReportsButton.addEventListener("click", async () => {
  await loadSavedReports();
  await loadReportArtifacts();
});

reportList.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-report-action]");
  if (!button || !currentNotebookToken) {
    return;
  }
  const reportId = button.dataset.reportId;
  const action = button.dataset.reportAction;
  const format = action === "preview" ? "html" : action;
  const url = `${API_BASE_URL}/api/reports/${encodeURIComponent(reportId)}/${format}`;
  if (action === "preview") {
    button.disabled = true;
    showReportStatus("Loading the saved HTML report preview…", "loading");
    try {
      const response = await fetch(url, {
        headers: { Authorization: `Bearer ${currentNotebookToken}` },
        cache: "no-store"
      });
      if (!response.ok) {
        throw new Error("The HTML report preview is unavailable.");
      }
      reportPreview.srcdoc = await response.text();
      reportPreviewContainer.classList.remove("hidden");
      showReportStatus(`Previewing report ${reportId}.`, "success");
    } catch (error) {
      showReportStatus(
        error instanceof Error ? error.message : "The HTML report preview is unavailable.",
        "error"
      );
    } finally {
      button.disabled = false;
    }
    return;
  }
  const extension = action === "json" ? "evidence.json" : `evidence.${action}`;
  await downloadAuthorizedArtifact(url, `${reportId}.${extension}`);
});

reportArtifactList.addEventListener("click", async (event) => {
  const button = event.target.closest("[data-artifact-url]");
  if (!button || !currentNotebookToken) {
    return;
  }
  await downloadAuthorizedArtifact(
    `${API_BASE_URL}${button.dataset.artifactUrl}`,
    button.dataset.filename || "codetrace-artifact.ipynb"
  );
});

async function loadSavedReports() {
  if (!currentNotebookId || !currentNotebookToken) {
    showReportStatus("Upload a notebook before loading its reports.", "error");
    return;
  }
  loadReportsButton.disabled = true;
  showReportStatus("Loading saved report records…", "loading");
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/reports`,
      { headers: { Authorization: `Bearer ${currentNotebookToken}` } }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.detail?.message || "Saved reports could not be loaded.");
    }
    reportList.replaceChildren();
    (data.reports || []).slice().reverse().forEach(renderReportCard);
    showReportStatus(
      `${data.reports?.length || 0} saved report(s) for ${currentNotebook.filename}.`,
      "success"
    );
  } catch (error) {
    showReportStatus(
      error instanceof Error ? error.message : "Saved reports could not be loaded.",
      "error"
    );
  } finally {
    loadReportsButton.disabled = false;
  }
}

function renderReportCard(report) {
  const article = document.createElement("article");
  article.className = "workspace-card report-card";
  article.dataset.reportId = report.report_id;
  const heading = document.createElement("h3");
  heading.textContent = `Report · ${report.report_id}`;
  article.appendChild(heading);
  const details = document.createElement("p");
  const notebookName = report.overview?.notebook_name || currentNotebook?.filename || "Notebook";
  const generatedAt = report.generated_at
    ? new Date(report.generated_at).toLocaleString()
    : "timestamp unavailable";
  const state = report.status === "completed" ? "Completed" : "Partially available";
  details.textContent = `${notebookName} · ${generatedAt} · ${state}`;
  article.appendChild(details);
  const actions = document.createElement("div");
  actions.className = "report-actions";
  [
    ["preview", "Preview HTML"],
    ["pdf", "Download PDF"],
    ["html", "Download HTML"],
    ["json", "Download JSON"]
  ].forEach(([action, label]) => {
    const button = document.createElement("button");
    button.className = "btn";
    button.type = "button";
    button.dataset.reportAction = action;
    button.dataset.reportId = report.report_id;
    button.textContent = label;
    actions.appendChild(button);
  });
  article.appendChild(actions);
  reportList.prepend(article);
}

async function loadReportArtifacts() {
  if (!currentNotebookId || !currentNotebookToken) {
    return;
  }
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/artifacts`,
      { headers: { Authorization: `Bearer ${currentNotebookToken}` } }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.detail?.message || "Notebook artifacts could not be loaded.");
    }
    reportArtifactList.replaceChildren();
    const artifacts = [
      ...(data.notebooks || []).map((item) => ({
        ...item,
        label: `${item.notebook_type === "original" ? "Original" : "Corrected"} notebook · ${item.filename}`
      })),
      ...(data.datasets || []).map((item) => ({
        ...item,
        label: `Associated dataset · ${item.filename}`
      })),
      ...(data.executed_notebooks || []).map((item) => ({
        ...item,
        label: `Executed notebook · ${item.filename} · ${item.execution_id.slice(0, 8)}`
      }))
    ];
    if (!artifacts.length) {
      reportArtifactList.textContent = "No notebook artifacts are available.";
      return;
    }
    artifacts.forEach((artifact) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "text-button";
      button.dataset.artifactUrl = artifact.download_path;
      button.dataset.filename = artifact.filename;
      button.textContent = `Download ${artifact.label}`;
      reportArtifactList.appendChild(button);
    });
  } catch (error) {
    reportArtifactList.textContent =
      error instanceof Error ? error.message : "Notebook artifacts could not be loaded.";
  }
}

async function downloadAuthorizedArtifact(url, filename) {
  if (!currentNotebookToken) {
    showReportStatus("The notebook access token is unavailable. Upload the notebook again.", "error");
    return;
  }
  showReportStatus(`Preparing ${filename}…`, "loading");
  try {
    const response = await fetch(url, {
      headers: { Authorization: `Bearer ${currentNotebookToken}` },
      cache: "no-store"
    });
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw new Error(data?.detail?.message || `Download failed (${response.status}).`);
    }
    const blob = await response.blob();
    const objectUrl = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = objectUrl;
    link.download = filename.replace(/[\\/:*?"<>|]/g, "_");
    document.body.appendChild(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    showReportStatus(`Downloaded ${filename}.`, "success");
  } catch (error) {
    showReportStatus(
      error instanceof Error ? error.message : `Download failed for ${filename}.`,
      "error"
    );
  }
}

function showReportStatus(message, state) {
  reportStatusMessage.textContent = message;
  reportStatusMessage.className =
    state === "hidden" ? "graph-status hidden" : `graph-status ${state}`;
}

/* ── CodeTrace AI Assistant Integration ───────────────────────────────── */

const aiAllowExternalCheckbox = document.getElementById("ai-allow-external");
const aiProviderBadge = document.getElementById("ai-provider-badge");
const aiAssistantBody = document.getElementById("ai-assistant-body");
const aiChatLauncher = document.getElementById("ai-chat-launcher");
const aiLauncherDot = document.getElementById("ai-launcher-dot");
const aiTogglePanelButton = document.getElementById("ai-toggle-panel");
const aiClearChatButton = document.getElementById("ai-clear-chat");
const aiChatMessages = document.getElementById("ai-chat-messages");
const aiChatWelcome = document.getElementById("ai-chat-welcome");
const aiChatHistory = document.getElementById("ai-chat-history");
const aiQuickPrompts = document.getElementById("ai-quick-prompts");
const aiAskForm = document.getElementById("ai-ask-form");
const aiQuestionInput = document.getElementById("ai-question-input");
const aiAskButton = document.getElementById("ai-ask-btn");
const aiStatusMessage = document.getElementById("ai-status");
const aiAnswerContainer = document.getElementById("ai-answer-container");
const aiProactiveStatus = document.getElementById("ai-proactive-status");
const aiProactiveList = document.getElementById("ai-proactive-list");
const aiProactiveCount = document.getElementById("ai-proactive-count");
const aiRepairPanel = document.getElementById("ai-repair-panel");
const aiRepairStatus = document.getElementById("ai-repair-status");
const aiRepairContent = document.getElementById("ai-repair-content");
const aiRepairDismissButton = document.getElementById("ai-repair-dismiss");

const SECTION_PROMPTS = {
  summary: [
    "Summarize the highest-priority leakage risks in this notebook",
    "What next step should I take first?"
  ],
  pipeline: [
    "Explain the traced ML pipeline and operation flow",
    "Which pipeline operations have potential findings?"
  ],
  audit: [
    "Why was the primary finding detected?",
    "Suggest a safer preprocessing and evaluation approach"
  ],
  repairs: [
    "Which findings can be repaired deterministically vs manually?",
    "Explain what the approved correction changes"
  ],
  execution: [
    "Explain the latest experiment run status or error",
    "What dataset inputs were associated with this execution?"
  ],
  verification: [
    "Compare original and corrected experiment results",
    "Why is a verification marked verified, partially verified, or inconclusive?"
  ],
  evidence: [
    "Summarize the evidence report readiness and missing sections"
  ],
  overview: [
    "What libraries and dataset columns are linked to this notebook?"
  ],
  cells: [
    "Explain what the selected notebook cell does in the ML workflow"
  ]
};

function clearAiChatThread() {
  if (aiStatusMessage) {
    aiStatusMessage.textContent = "";
    aiStatusMessage.className = "graph-status hidden";
  }
  if (aiChatHistory) {
    aiChatHistory.replaceChildren();
  }
  if (aiAnswerContainer) {
    aiAnswerContainer.replaceChildren();
    aiAnswerContainer.classList.add("hidden");
  }
  if (aiChatWelcome) {
    aiChatWelcome.classList.remove("hidden");
  }
  if (aiLauncherDot) {
    aiLauncherDot.classList.add("hidden");
  }
}

function resetAiWorkspace() {
  clearAiChatThread();
  if (aiProactiveList) {
    aiProactiveList.replaceChildren();
  }
  if (aiProactiveCount) {
    aiProactiveCount.textContent = "0 items";
  }
  if (aiProactiveStatus) {
    aiProactiveStatus.textContent = "Analyzing findings and pipeline context for prioritized recommendations…";
  }
  if (aiRepairPanel) {
    aiRepairPanel.classList.add("hidden");
  }
  if (aiRepairContent) {
    aiRepairContent.replaceChildren();
  }
  if (aiRepairStatus) {
    aiRepairStatus.textContent = "";
    aiRepairStatus.className = "graph-status";
  }
  if (aiQuestionInput) {
    aiQuestionInput.value = "";
  }
  setAiPanelExpanded(false);
  updateQuickPrompts("summary");
}

function setAiPanelExpanded(expanded) {
  const panel = aiAssistantPanelEl();
  if (panel) {
    panel.classList.toggle("hidden", !expanded);
  }
  if (aiChatLauncher) {
    aiChatLauncher.classList.toggle("hidden", expanded);
    aiChatLauncher.setAttribute("aria-expanded", String(expanded));
  }
  if (aiTogglePanelButton) {
    aiTogglePanelButton.setAttribute("aria-expanded", String(expanded));
  }
  if (expanded) {
    if (aiLauncherDot) {
      aiLauncherDot.classList.add("hidden");
    }
    scrollAiChatToBottom();
  }
}

function scrollAiChatToBottom() {
  if (aiChatMessages) {
    aiChatMessages.scrollTop = aiChatMessages.scrollHeight;
  }
}

function formatAiLabel(value) {
  const normalized = String(value || "").replaceAll("_", " ").trim();
  if (!normalized) {
    return "";
  }
  return normalized.charAt(0).toUpperCase() + normalized.slice(1);
}

function appendFormattedAiText(element, text) {
  const source = String(text || "");
  const tokenPattern = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let lastIndex = 0;
  let match;
  while ((match = tokenPattern.exec(source)) !== null) {
    if (match.index > lastIndex) {
      element.appendChild(document.createTextNode(source.slice(lastIndex, match.index)));
    }
    const token = match[0];
    if (token.startsWith("**") && token.endsWith("**")) {
      const strong = document.createElement("strong");
      strong.textContent = token.slice(2, -2);
      element.appendChild(strong);
    } else if (token.startsWith("`") && token.endsWith("`")) {
      const code = document.createElement("code");
      code.className = "ai-inline-code";
      code.textContent = token.slice(1, -1);
      element.appendChild(code);
    }
    lastIndex = tokenPattern.lastIndex;
  }
  if (lastIndex < source.length) {
    element.appendChild(document.createTextNode(source.slice(lastIndex)));
  }
}

function updateQuickPrompts(section) {
  if (!aiQuickPrompts) {
    return;
  }
  aiQuickPrompts.replaceChildren();
  const prompts = SECTION_PROMPTS[section] || SECTION_PROMPTS.summary;
  prompts.forEach((prompt) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "ai-prompt-chip";
    button.textContent = prompt;
    button.addEventListener("click", () => {
      askCodeTraceAgent(prompt, { section });
    });
    aiQuickPrompts.appendChild(button);
  });
}

function setAiStatus(message, state) {
  if (!aiStatusMessage) {
    return;
  }
  aiStatusMessage.textContent = message;
  aiStatusMessage.className = state === "hidden" ? "graph-status hidden" : `graph-status ${state}`;
}

async function loadAgentStatus() {
  if (!currentNotebookId || !currentNotebookToken || !aiProviderBadge) {
    return;
  }
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/agent/status`,
      { headers: { Authorization: `Bearer ${currentNotebookToken}` }, cache: "no-store" }
    );
    if (!response.ok) {
      return;
    }
    const data = await response.json();
    const ai = data.ai || {};
    if (aiAllowExternalCheckbox && typeof ai.allow_external_by_default === "boolean") {
      aiAllowExternalCheckbox.checked = ai.allow_external_by_default;
    }
    aiProviderBadge.textContent = ai.configured
      ? "External AI ready"
      : "Local mode";
    aiProviderBadge.title = ai.configured
      ? `External AI model ready (${ai.model})`
      : "Local evidence-grounded mode";
  } catch {
    // Keep UI functional if status endpoint is temporarily unreachable.
  }
}

async function loadAgentProactive() {
  if (!currentNotebookId || !currentNotebookToken || !aiProactiveList || !aiProactiveStatus) {
    return;
  }
  aiProactiveStatus.textContent = "Generating evidence-grounded recommendations…";
  aiProactiveList.replaceChildren();
  if (aiProactiveCount) {
    aiProactiveCount.textContent = "Loading…";
  }
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/agent/proactive`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${currentNotebookToken}`,
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          allow_external_inference: Boolean(aiAllowExternalCheckbox?.checked),
          max_recommendations: 5
        })
      }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.detail?.message || "Could not load proactive recommendations.");
    }
    const recommendations = data.recommendations || [];
    if (aiProactiveCount) {
      aiProactiveCount.textContent = `${recommendations.length} ${recommendations.length === 1 ? "item" : "items"}`;
    }
    aiProactiveStatus.textContent = `${data.summary}${data.notice ? ` (${data.notice})` : ""}`;
    if (!recommendations.length) {
      const empty = document.createElement("li");
      empty.className = "finding-card";
      empty.textContent = "No specific recommendations triggered from current static analysis.";
      aiProactiveList.appendChild(empty);
      return;
    }
    recommendations.forEach((rec) => {
      const item = document.createElement("li");
      item.className = "finding-card ai-rec-card";

      const header = document.createElement("div");
      header.className = "ai-rec-header";
      const heading = document.createElement("h3");
      heading.className = "finding-heading";
      heading.textContent = rec.title;
      const priorityKey = ["high", "critical", "medium", "low"].includes(String(rec.priority || "").toLowerCase())
        ? String(rec.priority).toLowerCase()
        : "low";
      const badge = document.createElement("span");
      badge.className = `ai-badge ai-badge-${priorityKey}`;
      badge.textContent = `${formatAiLabel(priorityKey)} priority`;
      header.append(heading, badge);

      const tags = document.createElement("div");
      tags.className = "ai-rec-tags";
      const catTag = document.createElement("span");
      catTag.className = "ai-tag";
      catTag.textContent = formatAiLabel(rec.category);
      const cellTag = document.createElement("span");
      cellTag.className = "ai-tag";
      cellTag.textContent = rec.affected_cells?.length
        ? `Cells ${rec.affected_cells.map((i) => i + 1).join(", ")}`
        : "Notebook / dataset scope";
      const basisTag = document.createElement("span");
      basisTag.className = "ai-tag";
      basisTag.textContent = formatAiLabel(rec.evidence_basis);
      tags.append(catTag, cellTag, basisTag);

      const explanation = document.createElement("p");
      explanation.className = "finding-description";
      appendFormattedAiText(explanation, rec.explanation);
      const actionText = document.createElement("p");
      actionText.className = "ai-next-step-callout";
      appendFormattedAiText(actionText, `Suggested action: ${rec.suggested_action}`);
      item.append(header, tags, explanation, actionText);
      if (rec.affected_cells?.length) {
        const actions = document.createElement("div");
        actions.className = "ai-cell-links";
        const cellBtn = document.createElement("button");
        cellBtn.type = "button";
        cellBtn.className = "ai-chip-btn";
        cellBtn.textContent = `Open Cell ${rec.affected_cells[0] + 1}`;
        cellBtn.addEventListener("click", () => {
          showOriginalPipelineVersion();
          selectCell(rec.affected_cells[0]);
          window.location.hash = "#cells";
        });
        actions.appendChild(cellBtn);
        if (rec.related_finding_id) {
          const fixBtn = document.createElement("button");
          fixBtn.type = "button";
          fixBtn.className = "ai-chip-btn ai-trigger-btn";
          fixBtn.textContent = "Propose fix in Repair Center";
          fixBtn.addEventListener("click", () => {
            proposeAiRepair(rec.related_finding_id, rec.affected_cells[0]);
          });
          actions.appendChild(fixBtn);
        }
        item.appendChild(actions);
      }
      aiProactiveList.appendChild(item);
    });
  } catch (error) {
    if (aiProactiveCount) {
      aiProactiveCount.textContent = "Unavailable";
    }
    aiProactiveStatus.textContent =
      error instanceof Error ? error.message : "Proactive review is unavailable right now.";
  }
}

async function askCodeTraceAgent(question, options = {}) {
  setAiPanelExpanded(true);
  if (!currentNotebookId || !currentNotebookToken) {
    setAiStatus("Upload a notebook before asking the assistant.", "error");
    return;
  }
  const activeRoute = options.section || window.location.hash.slice(1) || "summary";
  const section = SECTION_PROMPTS[activeRoute] ? activeRoute : "summary";
  if (aiChatWelcome) {
    aiChatWelcome.classList.add("hidden");
  }
  if (aiAnswerContainer && aiAnswerContainer.childElementCount > 0 && aiChatHistory) {
    const previousReply = document.createElement("div");
    previousReply.className = "ai-msg-assistant";
    previousReply.append(...aiAnswerContainer.childNodes);
    aiChatHistory.appendChild(previousReply);
    aiAnswerContainer.classList.add("hidden");
  }
  if (aiChatHistory && question) {
    const userBubble = document.createElement("div");
    userBubble.className = "ai-msg-user";
    userBubble.textContent = question;
    aiChatHistory.appendChild(userBubble);
  }
  if (aiQuestionInput) {
    aiQuestionInput.value = "";
  }
  if (aiAskButton) {
    aiAskButton.disabled = true;
    aiAskButton.textContent = "…";
  }
  setAiStatus("Gathering CodeTrace evidence…", "loading");
  scrollAiChatToBottom();
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/agent/ask`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${currentNotebookToken}`,
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          question,
          section,
          finding_id: options.findingId || null,
          cell_index: Number.isInteger(options.cellIndex) ? options.cellIndex : null,
          execution_id: options.executionId || currentExecutionId || null,
          pair_id: options.pairId || currentPairedExperimentId || null,
          allow_external_inference: Boolean(aiAllowExternalCheckbox?.checked)
        })
      }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.detail?.message || "Assistant request failed.");
    }
    renderAiAnswer(data);
    setAiStatus(
      data.notice || `Answered using ${data.provider_status === "deterministic_fallback" ? "local CodeTrace evidence" : data.model}.`,
      "success"
    );
    if (aiAssistantPanelEl()?.classList.contains("hidden") && aiLauncherDot) {
      aiLauncherDot.classList.remove("hidden");
    }
    scrollAiChatToBottom();
  } catch (error) {
    setAiStatus(
      error instanceof Error ? error.message : "Assistant request failed.",
      "error"
    );
  } finally {
    if (aiAskButton) {
      aiAskButton.disabled = false;
      aiAskButton.textContent = "Send";
    }
    scrollAiChatToBottom();
  }
}

function aiAssistantPanelEl() {
  return document.getElementById("ai-assistant-panel");
}

function renderAiAnswer(data) {
  if (!aiAnswerContainer) {
    return;
  }
  aiAnswerContainer.replaceChildren();
  const answer = document.createElement("p");
  answer.className = "ai-answer-text";
  appendFormattedAiText(answer, data.answer);
  aiAnswerContainer.appendChild(answer);

  if (data.referenced_cells?.length) {
    const cellLinks = document.createElement("div");
    cellLinks.className = "ai-cell-links";
    data.referenced_cells.forEach((cellIndex) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "ai-chip-btn";
      btn.textContent = `Open Cell ${cellIndex + 1}`;
      btn.addEventListener("click", () => {
        showOriginalPipelineVersion();
        selectCell(cellIndex);
        window.location.hash = "#cells";
      });
      cellLinks.appendChild(btn);
    });
    aiAnswerContainer.appendChild(cellLinks);
  }

  if (data.evidence_citations?.length) {
    const citBox = document.createElement("div");
    citBox.className = "ai-citations-box";
    const citHeading = document.createElement("strong");
    citHeading.className = "ai-citations-heading";
    citHeading.textContent = "Evidence citations";
    const citList = document.createElement("ul");
    citList.className = "ai-citations-list";
    data.evidence_citations.forEach((cit) => {
      const li = document.createElement("li");
      li.textContent = `${formatAiLabel(cit.source_type)} · ${cit.reference}${cit.snippet ? ` — ${cit.snippet}` : ""}`;
      citList.appendChild(li);
    });
    citBox.append(citHeading, citList);
    aiAnswerContainer.appendChild(citBox);
  }

  if (data.suggested_next_action) {
    const next = document.createElement("p");
    next.className = "ai-next-step-callout";
    appendFormattedAiText(next, `Next step: ${data.suggested_next_action}`);
    aiAnswerContainer.appendChild(next);
  }

  if (data.limitations?.length) {
    const lim = document.createElement("p");
    lim.className = "ai-limitations-note";
    appendFormattedAiText(lim, `Limitations: ${data.limitations.join(" ")}`);
    aiAnswerContainer.appendChild(lim);
  }

  aiAnswerContainer.classList.remove("hidden");
}

async function proposeAiRepair(findingId = null, cellIndex = null, instruction = null) {
  if (!currentNotebookId || !currentNotebookToken || !aiRepairPanel || !aiRepairStatus || !aiRepairContent) {
    return;
  }
  window.location.hash = "#repairs";
  showRoute();
  aiRepairPanel.classList.remove("hidden");
  aiRepairStatus.textContent = "Generating and validating candidate cell correction…";
  aiRepairStatus.className = "graph-status loading";
  aiRepairContent.replaceChildren();
  aiRepairPanel.scrollIntoView({ behavior: "smooth", block: "nearest" });

  try {
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/agent/propose-repair`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${currentNotebookToken}`,
          "Content-Type": "application/json"
        },
        body: JSON.stringify({
          finding_id: findingId,
          cell_index: Number.isInteger(cellIndex) ? cellIndex : null,
          instruction,
          allow_external_inference: Boolean(aiAllowExternalCheckbox?.checked)
        })
      }
    );
    const proposal = await response.json();
    if (!response.ok) {
      throw new Error(proposal?.detail?.message || "Could not generate an AI repair proposal.");
    }
    aiRepairStatus.textContent =
      `Proposal ${proposal.proposal_id} validated and awaiting your approval.` +
      (proposal.notice ? ` (${proposal.notice})` : "");
    aiRepairStatus.className = "graph-status success";
    renderAiRepairProposal(proposal);
  } catch (error) {
    aiRepairStatus.textContent =
      error instanceof Error ? error.message : "Could not generate an AI repair proposal.";
    aiRepairStatus.className = "graph-status error";
  }
}

function renderAiRepairProposal(proposal) {
  if (!aiRepairContent) {
    return;
  }
  aiRepairContent.replaceChildren();
  const explanation = document.createElement("p");
  explanation.className = "finding-description";
  appendFormattedAiText(explanation, `${proposal.explanation} (${proposal.modifications_summary})`);
  const effect = document.createElement("p");
  effect.className = "ai-next-step-callout";
  appendFormattedAiText(effect, `Expected effect: ${proposal.expected_leakage_effect}`);

  const validationChecks = [
    ["Python syntax", proposal.validation?.python_syntax],
    ["Notebook structure", proposal.validation?.notebook_structure],
    ["Finding pattern check", proposal.validation?.finding_pattern],
    ["Experiment verification", proposal.validation?.experiment_verification]
  ];
  const validationWrap = document.createElement("div");
  validationWrap.className = "ai-validation-pills";
  validationChecks.forEach(([label, statusValue]) => {
    const pill = document.createElement("span");
    const isBool = typeof statusValue === "boolean";
    const statusText = isBool ? (statusValue ? "Passed" : "Failed") : formatAiLabel(statusValue || "pending");
    pill.className = `ai-validation-pill${isBool ? (statusValue ? " is-pass" : " is-fail") : ""}`;
    pill.textContent = `${label}: ${statusText}`;
    validationWrap.appendChild(pill);
  });

  aiRepairContent.append(explanation, effect, validationWrap);

  (proposal.cell_changes || []).forEach((change) => {
    const compareGrid = document.createElement("div");
    compareGrid.className = "ai-code-compare";

    const origPane = document.createElement("div");
    origPane.className = "ai-code-pane";
    const origLabel = document.createElement("h4");
    origLabel.textContent = `Original code · Cell ${change.cell_index + 1}`;
    const origPre = document.createElement("pre");
    origPre.className = "repair-code";
    origPre.textContent = change.original_code;
    origPane.append(origLabel, origPre);

    const propPane = document.createElement("div");
    propPane.className = "ai-code-pane";
    const propLabel = document.createElement("h4");
    propLabel.textContent = `Proposed code · Cell ${change.cell_index + 1}`;
    const propPre = document.createElement("pre");
    propPre.className = "repair-code";
    propPre.textContent = change.corrected_code;
    propPane.append(propLabel, propPre);

    compareGrid.append(origPane, propPane);

    const diffDetails = document.createElement("details");
    diffDetails.className = "ai-diff-details";
    diffDetails.open = true;
    const diffSummary = document.createElement("summary");
    diffSummary.textContent = `Unified code diff · Cell ${change.cell_index + 1}`;
    const diffPre = document.createElement("pre");
    diffPre.className = "repair-diff";
    diffPre.textContent = formatRepairDiff(change.original_code, change.corrected_code);
    diffDetails.append(diffSummary, diffPre);

    aiRepairContent.append(compareGrid, diffDetails);
  });

  if (proposal.remaining_risks?.length) {
    const risks = document.createElement("p");
    risks.className = "ai-limitations-note";
    risks.textContent = `Remaining risks: ${proposal.remaining_risks.join(" ")}`;
    aiRepairContent.appendChild(risks);
  }

  const actions = document.createElement("div");
  actions.className = "ai-repair-actions";
  const approveBtn = document.createElement("button");
  approveBtn.type = "button";
  approveBtn.className = "btn";
  approveBtn.textContent = "Approve AI repair & generate notebook";
  approveBtn.addEventListener("click", () => decideAiProposal(proposal.proposal_id, "approved", approveBtn, rejectBtn));
  const rejectBtn = document.createElement("button");
  rejectBtn.type = "button";
  rejectBtn.className = "btn-secondary";
  rejectBtn.textContent = "Reject proposal";
  rejectBtn.addEventListener("click", () => decideAiProposal(proposal.proposal_id, "rejected", approveBtn, rejectBtn));
  actions.append(approveBtn, rejectBtn);
  aiRepairContent.appendChild(actions);
}

async function decideAiProposal(proposalId, decision, approveBtn, rejectBtn) {
  if (!currentNotebookId || !currentNotebookToken) {
    return;
  }
  approveBtn.disabled = true;
  rejectBtn.disabled = true;
  aiRepairStatus.textContent = decision === "approved"
    ? "Validating and generating separate corrected notebook…"
    : "Recording rejection…";
  aiRepairStatus.className = "graph-status loading";
  try {
    const response = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/agent/proposals/${encodeURIComponent(proposalId)}/decide`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${currentNotebookToken}`,
          "Content-Type": "application/json"
        },
        body: JSON.stringify({ decision })
      }
    );
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data?.detail?.message || "Could not apply proposal decision.");
    }
    if (decision === "rejected") {
      aiRepairStatus.textContent = "Proposal rejected. No notebook files were modified.";
      aiRepairStatus.className = "graph-status";
      return;
    }

    correctedNotebookId = data.corrected_notebook_id;
    let correctedOption = executionNotebookSelect.querySelector('option[value="corrected"]');
    if (!correctedOption) {
      correctedOption = new Option("", "corrected");
      executionNotebookSelect.add(correctedOption);
    }
    correctedOption.textContent = "Approved corrected notebook";
    updateVerificationButtonState();
    updatePairedExperimentButtonState();

    const analysisResponse = await fetch(
      `${API_BASE_URL}/api/notebooks/${encodeURIComponent(currentNotebookId)}/versions/${encodeURIComponent(correctedNotebookId)}/analysis`,
      { headers: { Authorization: `Bearer ${currentNotebookToken}` }, cache: "no-store" }
    );
    if (analysisResponse.ok) {
      const analysisData = await analysisResponse.json();
      if (analysisData.notebook?.analysis?.pipeline_trace) {
        correctedNotebookAnalysis = analysisData.notebook;
        pipelineVersionSelect.replaceChildren(
          new Option("Original notebook", "original"),
          new Option("Approved corrected notebook", "corrected")
        );
        pipelineVersionSelect.value = "corrected";
        renderSelectedPipelineVersion();
      }
    }
    if (data.download_path && data.corrected_filename) {
      await downloadAuthorizedArtifact(`${API_BASE_URL}${data.download_path}`, data.corrected_filename);
    }
    aiRepairStatus.textContent =
      `Approved corrected notebook (${data.corrected_filename}) generated without overwriting the original. You can now run paired experiments in Experiments.`;
    aiRepairStatus.className = "graph-status success";
  } catch (error) {
    approveBtn.disabled = false;
    rejectBtn.disabled = false;
    aiRepairStatus.textContent = error instanceof Error ? error.message : "Proposal decision failed.";
    aiRepairStatus.className = "graph-status error";
  }
}

document.getElementById("ai-refresh-proactive")?.addEventListener("click", loadAgentProactive);
aiChatLauncher?.addEventListener("click", () => {
  setAiPanelExpanded(true);
  aiQuestionInput?.focus();
});
aiTogglePanelButton?.addEventListener("click", () => {
  setAiPanelExpanded(false);
  aiChatLauncher?.focus();
});
aiClearChatButton?.addEventListener("click", () => {
  clearAiChatThread();
  aiQuestionInput?.focus();
});
aiAssistantPanelEl()?.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    setAiPanelExpanded(false);
    aiChatLauncher?.focus();
  }
});
aiRepairDismissButton?.addEventListener("click", () => {
  aiRepairPanel?.classList.add("hidden");
});
document.getElementById("ai-explain-pipeline")?.addEventListener("click", () => {
  askCodeTraceAgent("Explain the traced ML pipeline, its connections, and any highlighted issues.", { section: "pipeline" });
});
document.getElementById("ai-explain-pipeline-node")?.addEventListener("click", () => {
  if (graphSelectedItem?.type === "node") {
    const node = graphSelectedItem.item;
    askCodeTraceAgent(
      `Explain the "${node.operation_name}" operation in Cell ${node.cell_index + 1} and its dependencies.`,
      { section: "pipeline", cellIndex: node.cell_index, findingId: node.finding_ids?.[0] || null }
    );
  }
});
document.getElementById("ai-explain-execution")?.addEventListener("click", () => {
  askCodeTraceAgent("Explain this experiment run, including any errors or captured outputs.", {
    section: "execution",
    executionId: currentExecutionId
  });
});
document.getElementById("ai-compare-experiments")?.addEventListener("click", () => {
  askCodeTraceAgent("Compare the original and corrected experiment results and verification evidence.", {
    section: "verification",
    pairId: currentPairedExperimentId
  });
});
aiAskForm?.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = aiQuestionInput?.value.trim();
  if (!question) {
    return;
  }
  askCodeTraceAgent(question);
});

"""CodeTrace AI Agent package: orchestration, inference provider, context builder, and controlled tools."""

from backend.app.agents.agent_tools import CodeTraceToolset
from backend.app.agents.ai_agent import (
    AgentProposalError,
    AgentRateLimitError,
    CodeTraceAgent,
)
from backend.app.agents.ai_provider import (
    AIConfig,
    AIProviderUnavailableError,
    AIResponseValidationError,
    AgentInferenceProvider,
    HuggingFaceInferenceProvider,
    load_ai_config,
)
from backend.app.agents.notebook_context_builder import build_notebook_context

__all__ = [
    "AIConfig",
    "AIProviderUnavailableError",
    "AIResponseValidationError",
    "AgentInferenceProvider",
    "AgentProposalError",
    "AgentRateLimitError",
    "CodeTraceAgent",
    "CodeTraceToolset",
    "HuggingFaceInferenceProvider",
    "build_notebook_context",
    "load_ai_config",
]

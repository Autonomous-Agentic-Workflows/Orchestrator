"""Vertex-backed implementation of the A2A agent brain interface."""
from __future__ import annotations

import os
import threading
from typing import Any, Optional

from vertex_orchestrator.agent_brain import AgentContext, BrainAdapter, BrainResult
from vertex_orchestrator.a2a_router import A2AMessage
from vertex_orchestrator.config import VertexAIConfig
from vertex_orchestrator.orchestrator import Orchestrator, TaskType
from vertex_orchestrator import paths


class VertexBrain:
    """Execute inbound A2A requests through the existing Vertex runners."""

    def __init__(
        self,
        config: VertexAIConfig,
        orchestrator: Optional[Orchestrator] = None,
        default_task_type: TaskType = TaskType.CONVERSATION,
    ) -> None:
        self.orchestrator = orchestrator or Orchestrator(config=config)
        self.default_task_type = default_task_type

    def handle(self, message: A2AMessage, context: AgentContext) -> BrainResult:
        task_type = self._task_type(message)
        kwargs: dict[str, Any] = {}
        if "system_message" in message.metadata:
            kwargs["system_message"] = message.metadata["system_message"]
        if task_type == TaskType.EDIT:
            file_path = message.metadata.get("file_path", "")
            allowed_base = paths.allowed_base()
            if not file_path or not paths.is_within(allowed_base, file_path):
                return BrainResult(
                    success=False,
                    error=f"file_path must be within {allowed_base}",
                )
            kwargs["file_path"] = file_path

        result = self.orchestrator.execute(
            task_type=task_type,
            task=message.content,
            **kwargs,
        )
        return BrainResult(
            success=result.success,
            output=result.output or "",
            error=result.error,
            metadata={
                "runner": result.runner_used,
                "task_type": task_type.value,
                "model": result.model_used,
                "fallback_used": result.fallback_used,
                "execution_latency_ms": result.execution_latency_ms,
            },
        )

    def _task_type(self, message: A2AMessage) -> TaskType:
        value = message.task_type or message.metadata.get("task_type")
        if value is None or value == "":
            return self.default_task_type
        if isinstance(value, TaskType):
            return value
        try:
            return TaskType(str(value).strip().lower())
        except ValueError as exc:
            raise ValueError(
                f"Unknown task_type {value!r}; expected analysis, conversation, or edit"
            ) from exc


def create_vertex_brain() -> BrainAdapter:
    """Build the server's Vertex brain from its normal environment settings."""
    config = VertexAIConfig(
        project_id=os.environ.get("GOOGLE_CLOUD_PROJECT", ""),
        location=os.environ.get("VERTEXAI_LOCATION", "us-central1"),
        model=os.environ.get("VERTEXAI_MODEL", "gemini-2.5-pro"),
        fallback_enabled=os.environ.get("ORCHESTRATOR_FALLBACK", "true").lower()
        in ("true", "1", "yes"),
    )
    return BrainAdapter(
        "vertex-orchestrator",
        VertexBrain(config=config),
        capabilities=["analysis", "conversation", "edit", "a2a"],
    )


_vertex_brain: Optional[BrainAdapter] = None
_vertex_brain_lock = threading.Lock()


def get_vertex_brain() -> BrainAdapter:
    """Return the process-local Vertex brain, preserving its lifecycle."""
    global _vertex_brain
    if _vertex_brain is None:
        with _vertex_brain_lock:
            if _vertex_brain is None:
                _vertex_brain = create_vertex_brain()
    return _vertex_brain

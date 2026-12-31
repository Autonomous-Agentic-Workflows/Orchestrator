"""Brain interface and request/response adapter for A2A-connected agents."""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Protocol, runtime_checkable

from vertex_orchestrator.a2a_router import A2AMessage

logger = logging.getLogger(__name__)


@dataclass
class BrainResult:
    """Framework-neutral result returned by an agent brain."""

    success: bool
    output: str = ""
    error: Optional[str] = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": self.success,
            "output": self.output,
            "error": self.error,
            "metadata": self.metadata,
        }


@dataclass(frozen=True)
class AgentContext:
    """Identity and per-request capabilities supplied to a brain."""

    agent_id: str
    correlation_id: str
    capabilities: tuple[str, ...] = ()
    send: Optional[Callable[..., dict[str, Any]]] = None

    def send_message(
        self,
        recipient: str,
        content: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Send a correlated peer request through the bound A2A transport."""
        if self.send is None:
            raise RuntimeError("No A2A transport is attached to this brain")
        return self.send(
            recipient=recipient,
            content=content,
            correlation_id=self.correlation_id,
            **kwargs,
        )


@runtime_checkable
class AgentBrain(Protocol):
    """Runtime interface implemented by any executable agent brain."""

    def handle(self, message: A2AMessage, context: AgentContext) -> BrainResult:
        """Process one inbound request without performing transport I/O."""
        ...


class BrainAdapter:
    """Bind a brain to an A2A identity and convert results into envelopes."""

    def __init__(
        self,
        agent_id: str,
        brain: AgentBrain,
        capabilities: Optional[list[str]] = None,
    ) -> None:
        if not agent_id:
            raise ValueError("agent_id is required")
        self.agent_id = agent_id
        self.brain = brain
        self.capabilities = tuple(capabilities or ())

    def receive(self, message: A2AMessage, transport: Any = None) -> dict[str, Any]:
        """Execute a request and return a correlated A2A response envelope."""
        correlation_id = message.correlation_id or message.id
        context = AgentContext(
            agent_id=self.agent_id,
            correlation_id=correlation_id,
            capabilities=self.capabilities,
            send=self._sender(message, transport),
        )
        try:
            result = self.brain.handle(message, context)
            if not isinstance(result, BrainResult):
                raise TypeError("AgentBrain.handle() must return BrainResult")
        except Exception as exc:
            logger.exception("Brain execution failed for %s", self.agent_id)
            result = BrainResult(success=False, error=str(exc))

        response = A2AMessage(
            sender=self.agent_id,
            recipient=message.sender,
            content=result.output if result.success else (result.error or "Brain execution failed"),
            msg_type="response",
            keywords=list(message.keywords),
            metadata={
                "success": result.success,
                "brain": self.agent_id,
                **result.metadata,
            },
            correlation_id=correlation_id,
            hop_count=message.hop_count + 1,
            max_hops=message.max_hops,
            id=f"a2a-response-{uuid.uuid4().hex}",
        )
        return {
            "status": "delivered" if result.success else "failed",
            "success": result.success,
            "agent_id": self.agent_id,
            "response": response.to_dict(),
            "result": result.to_dict(),
        }

    def _sender(self, message: A2AMessage, transport: Any) -> Optional[Callable[..., dict[str, Any]]]:
        if transport is None or not hasattr(transport, "send_from"):
            return None

        def send(recipient: str, content: str, **kwargs: Any) -> dict[str, Any]:
            return transport.send_from(
                self.agent_id,
                recipient,
                content,
                hop_count=message.hop_count + 1,
                max_hops=message.max_hops,
                **kwargs,
            )

        return send


def wire_brain(router: Any, adapter: BrainAdapter) -> None:
    """Register the adapter on a router using its public transport API."""
    router.register_handler(adapter.agent_id, adapter.receive)

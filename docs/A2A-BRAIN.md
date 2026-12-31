# A2A brain integration

`POST /a2a/inbox` accepts a request from another orchestrator, executes the
Vertex brain through the existing `Orchestrator`, and returns an A2A response
envelope. `conversation` is the default task type. `analysis` and `edit` are
also supported. Edit requests still require an allowed `file_path` in
`metadata`.

## Request

```json
{
  "sender": "remote-orchestrator",
  "recipient": "vertex-orchestrator",
  "content": "Summarize the current state",
  "task_type": "conversation",
  "message_id": "request-123",
  "correlation_id": "job-456",
  "metadata": {"system_message": "Be concise"},
  "hop_count": 0,
  "max_hops": 8
}
```

The response contains `result.response`, with `correlation_id=job-456` and
`recipient=remote-orchestrator`. `result.response.content` contains the brain's
answer. `result.response.metadata` includes the runner and fallback metadata.

The endpoint uses `ORCHESTRATOR_API_KEY` for authentication, consistent with
other task endpoints. A caller may send `Authorization: Bearer <key>` or
`X-API-Key: <key>`.

## Connect a peer

Register the peer using its complete inbox URL:

```json
{
  "id": "vertex-orchestrator",
  "name": "Vertex Orchestrator",
  "agent_type": "external",
  "endpoint": "http://vertex-host:8000/a2a/inbox"
}
```

Set `ORCHESTRATOR_A2A_API_KEY` on the sending orchestrator when the peer
requires a bearer token. Other HTTP endpoints retain their original delivery
behavior. An explicit `/a2a/inbox` suffix enables A2A response-envelope
normalization.

## Attach another brain

Implement `AgentBrain.handle(message, context)`, bind it with `BrainAdapter`,
and register its handler on the router:

```python
from vertex_orchestrator.agent_brain import BrainAdapter, wire_brain

adapter = BrainAdapter("my-orchestrator", my_brain, ["conversation", "a2a"])
wire_brain(router, adapter)
```

Inside `handle`, `context.send_message(recipient, content)` sends a correlated
request through the same router. Responses are terminal and do not execute the
receiving brain again. The default hop limit is eight.

Requests are synchronous and share one process-local Vertex brain adapter.
Duplicate suppression uses the message ID and is
held in memory, so it does not survive a restart. Repeated concurrent requests
wait for the same in-process execution. Agents without a handler retain the
existing `queued` behavior. This implementation does not include a durable
work queue or asynchronous worker.

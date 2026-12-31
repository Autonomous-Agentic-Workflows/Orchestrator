"""End-to-end A2A transport, inbox, and Vertex brain adapter tests."""
from __future__ import annotations

import http.client
import json
import threading
import time
import unittest
from unittest.mock import MagicMock, patch

from vertex_orchestrator.a2a_router import A2AMessage, A2ARouter, Agent
from vertex_orchestrator.agent_brain import BrainAdapter, BrainResult
from vertex_orchestrator.config import VertexAIConfig
from vertex_orchestrator.orchestrator import TaskType
from vertex_orchestrator.vertex_brain import VertexBrain


class RecordingBrain:
    def __init__(self, prefix="response", fail=False):
        self.prefix = prefix
        self.fail = fail
        self.messages = []
        self.contexts = []

    def handle(self, message, context):
        self.messages.append(message)
        self.contexts.append(context)
        if self.fail:
            raise RuntimeError("brain unavailable")
        return BrainResult(success=True, output=f"{self.prefix}: {message.content}")


class TestBrainAdapter(unittest.TestCase):
    def test_in_process_request_returns_correlated_response(self):
        router = A2ARouter()
        router.register_agent(Agent("peer", "Peer", "service"))
        peer_brain = RecordingBrain(prefix="peer-answer")
        adapter = BrainAdapter("peer", peer_brain, ["conversation"])
        router.register_handler("peer", adapter.receive)

        request = A2AMessage(
            sender="client", recipient="peer", content="analyze this", id="req-1"
        )
        result = router.receive_inbox(request)

        self.assertTrue(result["success"])
        response = result["result"]["response"]
        self.assertEqual(response["msg_type"], "response")
        self.assertEqual(response["recipient"], "client")
        self.assertEqual(response["correlation_id"], "req-1")
        self.assertEqual(response["content"], "peer-answer: analyze this")
        self.assertEqual(peer_brain.contexts[0].agent_id, "peer")
        self.assertEqual(peer_brain.contexts[0].capabilities, ("conversation",))

    def test_duplicate_inbox_request_executes_brain_once(self):
        router = A2ARouter()
        brain = RecordingBrain()
        router.register_agent(Agent("peer", "Peer", "service"))
        router.register_handler("peer", BrainAdapter("peer", brain).receive)
        message = A2AMessage("client", "peer", "work", id="same-request")

        first = router.receive_inbox(message)
        second = router.receive_inbox(message)

        self.assertTrue(first["success"])
        self.assertTrue(second["success"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(len(brain.messages), 1)

    def test_brain_exception_becomes_failed_correlated_response(self):
        router = A2ARouter()
        router.register_agent(Agent("peer", "Peer", "service"))
        router.register_handler("peer", BrainAdapter("peer", RecordingBrain(fail=True)).receive)

        result = router.receive_inbox(A2AMessage("client", "peer", "work", id="req-fail"))

        self.assertFalse(result["success"])
        response = result["result"]["response"]
        self.assertEqual(response["correlation_id"], "req-fail")
        self.assertEqual(response["content"], "brain unavailable")
        self.assertFalse(response["metadata"]["success"])

    def test_brain_can_make_correlated_peer_request(self):
        router = A2ARouter()
        for agent_id in ("orchestrator-a", "orchestrator-b"):
            router.register_agent(Agent(agent_id, agent_id, "service"))
        router.register_handler("orchestrator-b", BrainAdapter("orchestrator-b", RecordingBrain("b")).receive)

        class DelegatingBrain:
            def handle(self, message, context):
                peer = context.send_message("orchestrator-b", message.content)
                return BrainResult(True, peer["result"]["response"]["content"])

        router.register_handler("orchestrator-a", BrainAdapter("orchestrator-a", DelegatingBrain()).receive)
        result = router.receive_inbox(A2AMessage("client", "orchestrator-a", "hello", id="chain-1"))

        self.assertEqual(result["result"]["response"]["content"], "b: hello")
        self.assertEqual(result["correlation_id"], "chain-1")

    def test_hop_limit_prevents_brain_execution(self):
        router = A2ARouter()
        brain = RecordingBrain()
        router.register_agent(Agent("peer", "Peer", "service"))
        router.register_handler("peer", BrainAdapter("peer", brain).receive)

        result = router.receive_inbox(A2AMessage(
            "client", "peer", "loop", id="loop-1", hop_count=3, max_hops=3
        ))

        self.assertFalse(result["success"])
        self.assertIn("hop limit", result["error"])
        self.assertEqual(brain.messages, [])

    def test_response_envelope_does_not_reexecute_brain(self):
        router = A2ARouter()
        brain = RecordingBrain()
        router.register_agent(Agent("peer", "Peer", "service"))
        router.register_handler("peer", BrainAdapter("peer", brain).receive)

        result = router.receive_inbox(A2AMessage(
            "client", "peer", "done", msg_type="response", id="response-1"
        ))

        self.assertEqual(result["status"], "accepted_response")
        self.assertEqual(brain.messages, [])


class TestVertexBrain(unittest.TestCase):
    def test_routes_to_existing_orchestrator_and_preserves_metadata(self):
        config = VertexAIConfig("project", "location")
        orchestrator = MagicMock()
        orchestrator.execute.return_value.success = True
        orchestrator.execute.return_value.output = "conversation response"
        orchestrator.execute.return_value.error = None
        orchestrator.execute.return_value.runner_used = "autogen"
        orchestrator.execute.return_value.model_used = None
        orchestrator.execute.return_value.fallback_used = False
        orchestrator.execute.return_value.execution_latency_ms = 0.0
        brain = VertexBrain(config, orchestrator=orchestrator)
        message = A2AMessage(
            "caller", "vertex-orchestrator", "Hello", id="vertex-1",
            metadata={"system_message": "Be concise"},
        )

        result = BrainAdapter("vertex-orchestrator", brain).receive(message)

        orchestrator.execute.assert_called_once_with(
            task_type=TaskType.CONVERSATION,
            task="Hello",
            system_message="Be concise",
        )
        response = result["response"]
        self.assertEqual(response["correlation_id"], "vertex-1")
        self.assertEqual(response["metadata"]["runner"], "autogen")

    def test_rejects_edit_outside_allowed_base(self):
        config = VertexAIConfig("project", "location")
        orchestrator = MagicMock()
        brain = VertexBrain(config, orchestrator=orchestrator)
        with patch("vertex_orchestrator.vertex_brain.paths.allowed_base", return_value="C:/allowed"), patch(
            "vertex_orchestrator.vertex_brain.paths.is_within", return_value=False
        ):
            result = brain.handle(
                A2AMessage("caller", "vertex", "edit", task_type="edit", metadata={"file_path": "C:/other/file.py"}),
                MagicMock(),
            )

        self.assertFalse(result.success)
        orchestrator.execute.assert_not_called()


class TestA2AInboxHTTP(unittest.TestCase):
    def setUp(self):
        from vertex_orchestrator.server import OrchestratorHandler, ThreadingHTTPServer

        self.router = A2ARouter()
        self.router.register_agent(Agent(
            "vertex-orchestrator", "Vertex", "service", endpoint="http://localhost:8000"
        ))
        self.brain = RecordingBrain(prefix="http-answer")
        self.adapter = BrainAdapter("vertex-orchestrator", self.brain)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), OrchestratorHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]
        self.patches = [
            patch("vertex_orchestrator.a2a_router.get_router", return_value=self.router),
            patch("vertex_orchestrator.vertex_brain.get_vertex_brain", return_value=self.adapter),
        ]
        for patcher in self.patches:
            patcher.start()

    def tearDown(self):
        for patcher in reversed(self.patches):
            patcher.stop()
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)

    def request(self, body, api_key=None, path="/a2a/inbox"):
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        connection.request("POST", path, json.dumps(body), headers)
        response = connection.getresponse()
        payload = json.loads(response.read().decode("utf-8"))
        connection.close()
        return response.status, payload

    def test_http_inbox_executes_brain_and_returns_correlated_response(self):
        status, payload = self.request({
            "sender": "remote-orchestrator",
            "recipient": "vertex-orchestrator",
            "content": "Summarize the job",
            "task_type": "conversation",
            "message_id": "http-request-1",
            "correlation_id": "job-42",
        })

        self.assertEqual(status, 200)
        self.assertTrue(payload["success"])
        response = payload["result"]["response"]
        self.assertEqual(response["correlation_id"], "job-42")
        self.assertEqual(response["recipient"], "remote-orchestrator")
        self.assertEqual(response["content"], "http-answer: Summarize the job")
        self.assertEqual(self.brain.messages[0].task_type, "conversation")

    def test_concurrent_duplicate_executes_once(self):
        release = threading.Event()
        original_handle = self.brain.handle

        def slow_handle(message, context):
            release.wait(timeout=5)
            return original_handle(message, context)

        self.brain.handle = slow_handle
        body = {"sender": "caller", "content": "work", "message_id": "http-concurrent"}
        results = []
        workers = [threading.Thread(target=lambda: results.append(self.request(body))) for _ in range(2)]
        for worker in workers:
            worker.start()
        time.sleep(0.1)
        release.set()
        for worker in workers:
            worker.join(timeout=10)

        self.assertEqual([result[0] for result in results], [200, 200])
        self.assertEqual(sum(result[1].get("duplicate", False) for result in results), 1)
        self.assertEqual(len(self.brain.messages), 1)

    def test_http_duplicate_executes_once(self):
        body = {"sender": "caller", "content": "work", "message_id": "http-dup"}
        first_status, _ = self.request(body)
        second_status, second = self.request(body)

        self.assertEqual(first_status, 200)
        self.assertEqual(second_status, 200)
        self.assertTrue(second["duplicate"])
        self.assertEqual(len(self.brain.messages), 1)

    def test_http_inbox_requires_api_key(self):
        with patch.dict("os.environ", {"ORCHESTRATOR_API_KEY": "secret"}):
            unauthorized, _ = self.request({"sender": "caller", "content": "work"})
            authorized, payload = self.request(
                {"sender": "caller", "content": "work"}, api_key="secret"
            )

        self.assertEqual(unauthorized, 401)
        self.assertEqual(authorized, 200)
        self.assertTrue(payload["success"])

    def test_remote_endpoint_uses_inbox_and_returns_correlated_response(self):
        remote = A2ARouter()
        remote.register_agent(Agent(
            "vertex-orchestrator", "Vertex", "external",
            endpoint=f"http://127.0.0.1:{self.port}/a2a/inbox",
        ))

        result = remote.route_message(A2AMessage(
            "remote-orchestrator", "vertex-orchestrator", "remote work", id="remote-1"
        ))

        self.assertTrue(result["success"])
        self.assertEqual(result["correlation_id"], "remote-1")
        self.assertEqual(result["result"]["response"]["correlation_id"], "remote-1")
        self.assertEqual(result["result"]["response"]["content"], "http-answer: remote work")

    def test_remote_endpoint_sends_peer_credential(self):
        with patch.dict("os.environ", {
            "ORCHESTRATOR_API_KEY": "receiver-secret",
            "ORCHESTRATOR_A2A_API_KEY": "receiver-secret",
        }):
            remote = A2ARouter()
            remote.register_agent(Agent(
                "vertex-orchestrator", "Vertex", "external",
                endpoint=f"http://127.0.0.1:{self.port}/a2a/inbox",
            ))
            result = remote.route_message(A2AMessage(
                "remote-orchestrator", "vertex-orchestrator", "authenticated", id="auth-1"
            ))

        self.assertTrue(result["success"])
        self.assertEqual(len(self.brain.messages), 1)


if __name__ == "__main__":
    unittest.main()

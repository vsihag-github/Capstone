"""Scripted in-process OpenAI-compatible stand-in; never touches live credentials."""

import json
from collections import deque

import httpx


class FakeLLM:
    def __init__(self, *responses):
        self.responses = deque(responses)
        self.requests = []
        self.active = 0
        self.maximum_active = 0

    def transport(self):
        return httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "Qwen/Qwen3-8B"}]})
        self.requests.append(json.loads(request.content))
        scripted = self.responses.popleft()
        if isinstance(scripted, int):
            return httpx.Response(scripted, json={"error": "scripted failure"})
        if isinstance(scripted, Exception):
            raise scripted
        if isinstance(scripted, dict):
            text, finish = scripted.get("text", ""), scripted.get("finish_reason", "stop")
        else:
            text, finish = str(scripted), "stop"
        if self.requests[-1].get("stream"):
            data = {"choices": [{"delta": {"content": text}, "finish_reason": finish}]}
            return httpx.Response(
                200, text=f"data: {json.dumps(data)}\n\ndata: [DONE]\n\n", headers={"content-type": "text/event-stream"}
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": text}, "finish_reason": finish}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5},
            },
        )

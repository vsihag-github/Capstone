#!/usr/bin/env python3
"""Live check of the two upGrad Track B endpoints, through this repo's own client code. Keys are never printed.

Run it from a machine that can reach the endpoints (a raw IP and a non-443 port, which a locked-down cloud sandbox cannot):

    set -a; source .env; set +a          # or: --env path/to/.env
    uv run python tools/smoke_endpoints.py
    uv run python tools/smoke_endpoints.py --context-probe     # also spends ~7k tokens to calibrate the token estimator

Variables (see .env.example): LLM_BASE_URL, LLM_API_KEY, LLM_MODEL, LLM_CA_CERT for chat (Qwen3-8B), and
EMBEDDINGS_BASE_URL, EMBEDDINGS_API_KEY, EMBEDDINGS_MODEL, EMBEDDINGS_CA_CERT for embeddings. The two services use different
CA certificates (chat vm04, embeddings vm02), so each has its own variable.

Exit code 0 when every configured endpoint passes, 1 otherwise. Paste the output (not your .env) into the team channel.
"""

import argparse
import asyncio
import json
import os
import statistics
import sys
import time
from pathlib import Path

from pydantic import BaseModel

from rca.core.config import Settings
from rca.llm.client import ModelClient
from rca.llm.gateway import CallBudget, Gateway, ModelOutputInvalid, ModelUnavailable
from rca.llm.tokens import exact_available, request_tokens
from rca.rag.embed import DIMENSIONS, BGEEncoder, RemoteEncoder
from rca.rag.index import estimate_tokens

OK, BAD, NOTE = "  ✓", "  ✗", "  !"
ROOT = Path(__file__).resolve().parents[1]


def load_env(path: Path) -> None:
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if "=" in line:
            name, value = line.split("=", 1)
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


class Reply(BaseModel):
    ok: bool


def check_certificate(label: str, path: str) -> bool:
    if not path:
        print(f"{NOTE} {label}: no CA certificate set; using the system's (the upGrad services need their own)")
        return True
    if not Path(path).is_file():
        print(f"{BAD} {label}: certificate file not found: {path}")
        return False
    print(f"{OK} {label}: certificate file found")
    return True


async def chat(settings: Settings, context_probe: bool) -> bool:
    print("\n[Chat: Qwen3-8B]")
    if settings.missing_llm_variables():
        print(f"{BAD} not configured, missing: {', '.join(settings.missing_llm_variables())}")
        return False
    print(f"  base={settings.llm_base_url} model={settings.llm_model} key=set")
    passed = check_certificate("chat", settings.llm_ca_cert)
    client = ModelClient(settings)
    try:
        code = await client.models()
        print(f"{OK if code == 200 else NOTE} GET /models -> HTTP {code}")
        if code in (401, 403):
            print(f"{BAD} key rejected. Check the key and that the URL is the one assigned to your group")
            return False
    except Exception as error:  # noqa: BLE001  (TLS, DNS or routing: say which kind, never the key)
        print(f"{BAD} cannot reach the endpoint: {type(error).__name__}: {error}")
        return False

    # 1. the exact request the gateway sends (temperature 0, seed, thinking off, max_tokens)
    system, user = "You are a terse assistant.", "Reply with the single word: ready"
    payload = client.payload(system, user, "extra_checks", "smoke", 1)
    started = time.perf_counter()
    try:
        reply = await client.complete(payload, 90)
    except Exception as error:  # noqa: BLE001
        print(f"{BAD} chat completion failed: {type(error).__name__}: {str(error)[:200]}")
        print("    If this is HTTP 400, the next lines show which optional parameter the server dislikes.")
        reply = None
    else:
        took = (time.perf_counter() - started) * 1000
        print(f"{OK} completion in {took:.0f} ms, prompt_tokens={reply.prompt_tokens}, completion={reply.completion_tokens}")
        print(f"{OK if '<think>' not in reply.text else BAD} no thinking text in the reply (content={reply.text[:60]!r})")
        passed &= "<think>" not in reply.text

    # 2. which optional parameters does the server accept? (a 400 from one of them would be misread as a context error)
    base = {"model": settings.llm_model, "messages": [{"role": "user", "content": "Say ok"}], "max_tokens": 8}
    for name, extra in (
        ("temperature=0", {"temperature": 0}),
        ("seed", {"seed": 7}),
        ("chat_template_kwargs.enable_thinking=false", {"chat_template_kwargs": {"enable_thinking": False}}),
        ("response_format=json_object", {"response_format": {"type": "json_object"}}),
    ):
        try:
            async with client._client(60) as http:
                response = await http.post(settings.llm_base_url + "/chat/completions", json={**base, **extra})
            accepted = response.status_code == 200
            print(f"{OK if accepted else NOTE} parameter {name}: {'accepted' if accepted else f'HTTP {response.status_code}'}")
            if not accepted and name.startswith(("temperature", "seed")):
                passed = False
        except Exception as error:  # noqa: BLE001
            print(f"{BAD} parameter {name}: {type(error).__name__}")
            passed = False

    # 3. the gateway paths: guided JSON with validation, then streaming
    gateway = Gateway(settings)
    budget = CallBudget(limit=6)
    try:
        question = "Is the service up?"
        answer = await gateway.chat_json('Return JSON only: {"ok": true}', question, "extra_checks", "smoke", budget, Reply)
        print(f"{OK} Gateway.chat_json -> {answer!r}, attempts used: {budget.used}")
    except (ModelUnavailable, ModelOutputInvalid) as error:
        print(f"{BAD} Gateway.chat_json: {error}")
        passed = False
    pieces: list[str] = []
    try:
        text = await gateway.chat_stream("You are terse.", "Count from 1 to 3.", "smoke", budget, on_chunk=pieces.append)
        print(f"{OK} Gateway.chat_stream -> {text[:50]!r} ({len(pieces)} callback(s); the final text is delivered once)")
    except (ModelUnavailable, ModelOutputInvalid) as error:
        print(f"{BAD} Gateway.chat_stream: {error}")
        passed = False

    # 4. optional: compare the token counters with the real tokenizer. The text must be realistic: numeric JSON is where the old
    #    character estimate undercounts by almost half, and repetitive prose (the previous probe) is where it overcounts.
    if context_probe:
        rows = [
            json.dumps(
                {
                    "tool": "funnel_stage_rates",
                    "as_of": "2026-11-20T14:16:00Z",
                    "numbers": {f"rate_{n}": round(((i * 7919 + n * 104729) % 90001) / 9.7, 4) for n in range(5)},
                    "summary": f"checkout success fell from {90 + i % 7}.{i % 10}% to {60 + i % 25}.{i % 9}% on mobile",
                }
            )
            for i in range(8)
        ]
        past = "Similar incident: checkout payment gateway timeouts after a deploy; mobile affected."
        prompt = "Evidence:\n" + "\n".join(rows) + "\n\n" + past
        system = "Answer in one word."
        probe = client.payload(system, prompt + "\nWhat is the first word above?", "extra_checks", "smoke", 1)
        try:
            reply = await client.complete(probe, 90)
            user = prompt + "\nWhat is the first word above?"
            old = estimate_tokens(system + user)
            counted = request_tokens(system, user)
            exact = exact_available()
            real = reply.prompt_tokens or 0
            kind = "exact tokenizer" if exact else "fallback over-count"
            print(
                f"  prompt_tokens={real}: old character estimate {old} (x{old / max(real, 1):.2f}), "
                f"count_tokens {counted} (x{counted / max(real, 1):.2f}, {kind})"
            )
            good = counted >= real and (not exact or counted == real)
            verdict = "matches the server" if exact else "is at or above the server"
            print(f"{OK} the prompt counter {verdict}" if good else f"{BAD} the prompt counter is BELOW the server's count")
            passed &= good
        except Exception as error:  # noqa: BLE001
            print(f"{BAD} context probe failed: {type(error).__name__}: {str(error)[:200]}")
            passed = False
    print("  Limits to remember (learner guide): 1 active request per key across the whole team, 60 requests/minute,")
    print("  8192 tokens input + output, max_tokens 1..1024 (default 512 if omitted). A 429 means a teammate is mid-request.")
    return passed


def embeddings(settings: Settings) -> bool:
    print("\n[Embeddings: bge-small-en-v1.5]")
    if settings.missing_embeddings_variables():
        print(f"{BAD} not configured, missing: {', '.join(settings.missing_embeddings_variables())}")
        return False
    print(f"  base={settings.embeddings_base_url} model={settings.embeddings_model} key=set")
    passed = check_certificate("embeddings", settings.embeddings_ca_cert)
    try:
        remote = RemoteEncoder.from_settings(settings)
        started = time.perf_counter()
        vectors = remote.embed(["Example document chunk", "Example search query"])
        took = (time.perf_counter() - started) * 1000
        print(f"{OK} 2 texts -> shape {vectors.shape} in {took:.0f} ms (expect (2, {DIMENSIONS}))")
        passed &= vectors.shape == (2, DIMENSIONS)
        before = remote.requests
        started = time.perf_counter()
        many = remote.embed([f"batch item {n}" for n in range(40)])
        took = (time.perf_counter() - started) * 1000
        print(f"{OK} 40 texts -> {many.shape}, {remote.requests - before} requests of at most 16, {took:.0f} ms")
        passed &= many.shape == (40, DIMENSIONS) and remote.requests - before == 3
        times = []
        for _ in range(5):
            started = time.perf_counter()
            remote.embed(["latency probe"])
            times.append((time.perf_counter() - started) * 1000)
        print(f"{OK} median latency of a one-text call: {statistics.median(times):.0f} ms")
    except RuntimeError as error:
        print(f"{BAD} {error}")
        return False

    # same model, so the hosted vectors should agree with the pinned local ones (queries use the BGE prefix on both sides)
    try:
        local = BGEEncoder()
    except RuntimeError as error:
        print(f"{NOTE} local model not available, parity check skipped ({error}); run `rca setup-model`")
        return passed
    passages = []
    for path in sorted((ROOT / "corpus" / "reference").glob("*.md"))[:6]:
        passages.append(path.read_text(encoding="utf-8").split("+++", 2)[-1].strip()[:900])
    queries = ["the checkout payment gateway is timing out", "items unavailable after the feed sync", "search results look worse"]
    for label, texts, is_query in (("documents", passages, False), ("queries", queries, True)):
        if not texts:
            continue
        a, b = local.embed(texts, query=is_query), remote.embed(texts, query=is_query)
        cosine = (a * b).sum(axis=1)
        good = float(cosine.min()) >= 0.98
        mark = OK if good else BAD
        print(f"{mark} parity with local model, {label}: min cosine {cosine.min():.4f}, mean {cosine.mean():.4f} (need >= 0.98)")
        passed &= good
    long_text = "stock unavailable checkout " * 220  # about 660 tokens, over the 512-token limit
    try:
        sent = remote.embed([long_text])
    except RuntimeError as error:
        print(f"{BAD} a ~660-token chunk was not embedded: {error}")
        return False
    if remote.truncated:
        cosine = float((sent[0] * local.embed([long_text])[0]).sum())
        good = cosine >= 0.98
        mark = OK if good else BAD
        print(f"{mark} a ~660-token chunk was cut to 512 tokens by the client guard; cosine with local {cosine:.4f}")
        passed &= good
    else:
        print(f"{NOTE} a ~660-token chunk went through uncut: tokenizer file missing, length guard off; run `rca setup-model`")
    return passed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--env", default=str(ROOT / ".env"), help="a .env file to read first (default: ./.env if present)")
    parser.add_argument("--context-probe", action="store_true", help="spend ~7k tokens to calibrate the token estimator")
    parser.add_argument("--skip-chat", action="store_true")
    parser.add_argument("--skip-embeddings", action="store_true")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # the check marks must not crash a Windows console
    load_env(Path(args.env))
    settings = Settings.from_env()
    print("Track B endpoint smoke test (keys are never printed)")
    results = {}
    if not args.skip_chat:
        results["chat"] = asyncio.run(chat(settings, args.context_probe))
    if not args.skip_embeddings:
        results["embeddings"] = embeddings(settings)
    print("\nRESULT:", ", ".join(f"{name} {'PASS' if ok else 'FAIL'}" for name, ok in results.items()))
    return 0 if results and all(results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())

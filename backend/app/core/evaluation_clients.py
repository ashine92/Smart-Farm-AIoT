"""Independent judge/task factories; opt-in accounting at the HTTP boundary.

All SDK retries are disabled. A retry must obtain a new durable reservation.
"""
from __future__ import annotations

import json
from pathlib import Path

import httpx

from app.core.evaluation_budget import BudgetBlocked, BudgetLedger


class IncompleteOutput(RuntimeError):
    pass


def load_pricing(settings, category, deployment):
    path = getattr(settings, "ragas_pricing_snapshot", "")
    if not path or not Path(path).is_file():
        raise BudgetBlocked("Verified subscription pricing snapshot is required before Azure requests")
    try:
        pricing = json.loads(Path(path).read_text(encoding="utf-8"))[category]
    except (OSError, ValueError, KeyError, TypeError):
        raise BudgetBlocked("Pricing snapshot is invalid or missing this category") from None
    expected = "gpt-5-mini" if category == "judge" else "gpt-5"
    if pricing["deployment"] != deployment or pricing["model"] != expected:
        raise BudgetBlocked("Deployment/pricing identity mismatch")
    return pricing


class AccountedStream(httpx.AsyncByteStream):
    def __init__(self, stream, ledger, reservation, pricing):
        self.stream, self.ledger, self.reservation, self.pricing = stream, ledger, reservation, pricing
        self.pending = b""
        self.usage = None
        self.incomplete = False

    def observe(self, line):
        if not line.startswith(b"data:"):
            return
        raw = line[5:].strip()
        if raw == b"[DONE]":
            return
        try:
            event = json.loads(raw)
        except (ValueError, UnicodeDecodeError):
            return
        if event.get("usage"):
            self.usage = event["usage"]
        if any(c.get("finish_reason") in ("length", "content_filter") for c in event.get("choices", [])):
            self.incomplete = True

    async def __aiter__(self):
        async for chunk in self.stream:
            self.pending += chunk
            while b"\n" in self.pending:
                line, self.pending = self.pending.split(b"\n", 1)
                self.observe(line)
            yield chunk
        if self.pending:
            self.observe(self.pending)
        if self.usage:
            self.ledger.reconcile(self.reservation, self.usage, self.pricing)
        if self.incomplete:
            raise IncompleteOutput("Provider output incomplete; no valid decision or score")

    async def aclose(self):
        await self.stream.aclose()


class BudgetTransport(httpx.AsyncBaseTransport):
    def __init__(self, settings, category, deployment, transport=None):
        self.settings, self.category, self.deployment = settings, category, deployment
        self.inner = transport or httpx.AsyncHTTPTransport(retries=0)

    async def handle_async_request(self, request):
        if request.method != "POST":
            raise BudgetBlocked("Evaluation clients only support accounted completion requests")
        payload = json.loads(request.content)
        if self.category in ('judge', 'audit'):
            from app.core.public_data import redact
            payload = redact(payload)
        if self.category in ("judge", "audit") and (payload.get("tools") or payload.get("functions")):
            raise BudgetBlocked("Judge/audit client has no business tool capability")
        pricing = load_pricing(self.settings, self.category, self.deployment)
        # Byte count is a conservative token upper bound; never truncate evidence.
        # Include schemas and envelopes; 256 covers fixed protocol framing.
        input_bound = len(json.dumps({k: v for k, v in payload.items() if k not in ("max_tokens", "max_completion_tokens")}, ensure_ascii=False).encode()) + 256
        input_cap = int(getattr(self.settings, 'ragas_judge_input_token_cap', 10_000)) if self.category == 'judge' else 10_000
        if not 1 <= input_cap <= 100_000:
            raise BudgetBlocked('Invalid judge input token cap')
        if input_bound > input_cap:
            # Use the model tokenizer when present. Otherwise stop safely.
            try:
                import tiktoken
                encoder = tiktoken.encoding_for_model(pricing["model"])
                input_bound = sum(len(encoder.encode(json.dumps(m, ensure_ascii=False))) + 8 for m in payload.get("messages", []))
                input_bound += len(encoder.encode(json.dumps(payload.get("tools", []), ensure_ascii=False))) + 256
            except (ImportError, KeyError):
                raise BudgetBlocked(f"Cannot safely bound input under {input_cap:,} tokens") from None
        if input_bound > input_cap:
            raise BudgetBlocked(f"Input exceeds {input_cap:,}-token cap; select relevant context without truncating evidence")
        maximum = 4096 if self.category != "task" or not payload.get("tools") else 2048
        output_bound = min(int(payload.get("max_completion_tokens", payload.get("max_tokens", maximum))), maximum)
        payload.pop("max_tokens", None)
        payload.pop("temperature", None)
        payload["max_completion_tokens"] = output_bound
        payload["reasoning_effort"] = "low"
        if payload.get("stream"):
            payload["stream_options"] = {**payload.get("stream_options", {}), "include_usage": True}
        ledger = BudgetLedger(self.settings.ragas_ledger_path)
        from app.mcp.core.context import current_tool_context
        ctx = current_tool_context.get()
        case_key = getattr(ctx, "conversation_id", None)
        reservation = ledger.reserve(self.category, input_bound, output_bound, pricing, case_key=case_key)
        content = json.dumps(payload, ensure_ascii=False).encode()
        headers = dict(request.headers)
        headers["content-length"] = str(len(content))
        accounted = httpx.Request(request.method, request.url, headers=headers, content=content, extensions=request.extensions)
        # Any error/timeout without usage keeps the reservation. Never assume free.
        response = await self.inner.handle_async_request(accounted)
        if payload.get("stream") and response.status_code < 400:
            response.stream = AccountedStream(response.stream, ledger, reservation, pricing)
        else:
            await response.aread()
            if response.status_code >= 400:
                ledger.record_http_failure(reservation, response.status_code)
            else:
                body = response.json()
                if body.get("usage"):
                    ledger.reconcile(reservation, body["usage"], pricing)
                if any(c.get("finish_reason") != "stop" for c in body.get("choices", [])):
                    raise IncompleteOutput("Provider output incomplete; no valid score")
        return response

    async def aclose(self):
        await self.inner.aclose()


def azure_task_client(settings):
    from openai import AsyncAzureOpenAI
    kwargs = dict(azure_endpoint=settings.azure_openai_endpoint, api_key=settings.azure_openai_api_key,
                  api_version=settings.azure_openai_api_version)
    if getattr(settings, "evaluation_budget_enabled", False):
        kwargs["max_retries"] = 0
        kwargs["http_client"] = httpx.AsyncClient(transport=BudgetTransport(settings, "task", settings.azure_openai_model), timeout=120)
    return AsyncAzureOpenAI(**kwargs)


def azure_judge_client(settings, *, audit=False):
    if not getattr(settings, "ragas_judge_enabled", False):
        raise BudgetBlocked("Judge service disabled or blocked; no fallback to Agent")
    from openai import AsyncAzureOpenAI
    category = "audit" if audit else "judge"
    deployment = settings.azure_openai_model if audit else settings.ragas_azure_deployment
    if not audit and (settings.ragas_judge_provider != "azure" or settings.ragas_judge_model != "gpt-5-mini" or not deployment or not settings.ragas_azure_endpoint):
        raise BudgetBlocked("Judge configuration missing; no fallback to Agent")
    endpoint = settings.azure_openai_endpoint if audit else settings.ragas_azure_endpoint
    key = settings.ragas_azure_api_key or settings.azure_openai_api_key
    return AsyncAzureOpenAI(azure_endpoint=endpoint, api_key=key,
        api_version=settings.ragas_azure_api_version, max_retries=0,
        http_client=httpx.AsyncClient(transport=BudgetTransport(settings, category, deployment), timeout=120))

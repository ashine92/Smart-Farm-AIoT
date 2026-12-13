"""RAGAS 0.4.3 metrics over real structured Web captures.

Uses the pinned, public legacy API (deprecated by RAGAS, still supported in 0.4.3).
No custom grading prompt, combined metric prompt or business tool access.
"""
from __future__ import annotations

import asyncio
import copy
import hashlib
import importlib.metadata
import json
import math
import random
from uuid import uuid4
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from dataclasses import dataclass, field

from langchain_core.outputs import Generation, LLMResult
from ragas import MultiTurnSample, SingleTurnSample
from ragas.embeddings import BaseRagasEmbeddings
from ragas.llms import BaseRagasLLM
from ragas.messages import AIMessage, HumanMessage, ToolCall, ToolMessage
from ragas.metrics import (
    AgentGoalAccuracyWithReference, Faithfulness, LLMContextPrecisionWithReference,
    LLMContextRecall, ResponseRelevancy, ToolCallAccuracy, ToolCallF1,
    TopicAdherenceScore,
)
from ragas.run_config import RunConfig

from app.core.evaluation_budget import BudgetBlocked, BudgetLedger, cache_key
from app.core.evaluation_clients import IncompleteOutput, azure_judge_client, load_pricing

THRESHOLDS = {"CP": .80, "CR": .90, "F": .95, "RR": .85, "TA": 1., "TCA": 1., "TCF1": 1., "AGA": 1.}
CONFIG = {"ragas": "0.4.3", "tool_mode": "strict_order; ExactMatch arguments", "topic_mode": "f1", "response_relevancy_strictness": 3, "reasoning": "low", "output_cap": 4096, "retries": 0}


def retry_429_delay(headers, attempt):
    """Honor Azure's minimum delay, then apply exponential backoff plus jitter."""
    headers = {k.lower():v for k,v in headers.items()}
    minimum = 0.0
    for key,scale in (('retry-after',1),('retry-after-ms',0.001),('x-ms-retry-after-ms',0.001)):
        if key not in headers:continue
        try:delay=float(headers[key])*scale
        except (TypeError,ValueError):
            if key!='retry-after':continue
            try:delay=(parsedate_to_datetime(headers[key])-datetime.now(timezone.utc)).total_seconds()
            except (TypeError,ValueError):continue
        if math.isfinite(delay):minimum=max(minimum,delay)
    delay=max(minimum,min(120,15*(2**attempt)))+random.uniform(0,1)
    if delay>900:raise BudgetBlocked('Retry-After exceeds 15-minute retry waiting budget')
    return delay


@dataclass
class AzureRagasJudge(BaseRagasLLM):
    settings: object = None
    audit: bool = False
    semaphore: object = field(default=None, repr=False)
    _client: object = field(default=None, init=False, repr=False)
    calls: list = field(default_factory=list, init=False, repr=False)
    retry_events: list = field(default_factory=list, init=False, repr=False)

    def generate_text(self, *args, **kwargs):
        raise RuntimeError("Use asynchronous judge evaluation")

    async def agenerate_text(self, prompt, n=1, temperature=None, stop=None, callbacks=None):
        if self._client is None:
            self._client = azure_judge_client(self.settings, audit=self.audit)
        generations = []
        for _ in range(n):
            from app.core.public_data import redact
            from app.evaluation.audit import append, structured
            prompt_text = redact(prompt.to_string())
            retries=0 if self.audit else int(getattr(self.settings,'ragas_judge_429_retries',0))
            for attempt in range(retries+1):
                audit_id = str(uuid4())
                append('judge-requests', {'audit_id':audit_id,'attempt':attempt,
                    'deployment':self.settings.azure_openai_model if self.audit else self.settings.ragas_azure_deployment,
                    'messages':[{'role':'user','content':prompt_text}]})
                try:
                    async with self.semaphore:
                        completion = await self._client.chat.completions.create(
                            model=self.settings.azure_openai_model if self.audit else self.settings.ragas_azure_deployment,
                            messages=[{"role":"user","content":prompt_text}],
                            max_completion_tokens=4096,reasoning_effort='low')
                    break
                except Exception as exc:
                    append('judge-responses', {'audit_id':audit_id,'status':'error',
                        'error_type':type(exc).__name__,'http_status':getattr(exc,'status_code',None)})
                    if getattr(exc,'status_code',None)!=429 or attempt>=retries:raise
                    response=getattr(exc,'response',None)
                    delay=retry_429_delay(response.headers if response is not None else {},attempt)
                    self.retry_events.append({'status':429,'retry_number':attempt+1,'wait_seconds':delay,
                        'retry_after':response.headers.get('retry-after') if response is not None else None})
                    print(f'Judge HTTP 429: retry {attempt+1}/{retries} after {delay:.1f}s',flush=True)
                    # Every new SDK invocation obtains its own durable reservation.
                    while delay>0:
                        interval=min(delay,30)
                        await asyncio.sleep(interval)
                        delay-=interval
            choice = completion.choices[0]
            expected_model = "gpt-5" if self.audit else "gpt-5-mini"
            returned_model = str(completion.model or "")
            usage = getattr(completion,"usage",None)
            output = structured(choice.message.content)
            append('judge-responses', {'audit_id':audit_id,'model':returned_model,
                'completion_id':getattr(completion,'id',None),'finish_reason':choice.finish_reason,
                'structured':output,'usage':usage.model_dump() if usage is not None else None})
            append('metric-intermediates', {'audit_id':audit_id,'output':output})
            self.calls.append({"model":returned_model,"completion_id":getattr(completion,"id",None),
                "finish_reason":choice.finish_reason,
                "usage":usage.model_dump() if usage is not None else None})
            if returned_model != expected_model and not returned_model.startswith(expected_model + "-"):
                raise BudgetBlocked("Judge response model identity mismatch")
            if choice.finish_reason != "stop" or not choice.message.content:
                raise IncompleteOutput("Incomplete judge output cannot become a score")
            generations.append(Generation(text=choice.message.content, generation_info={"finish_reason": choice.finish_reason}))
        return LLMResult(generations=[generations])

    async def generate(self, prompt, n=1, temperature=None, stop=None, callbacks=None):
        # Disable RAGAS/Tenacity retry wrapping. All API attempts must be explicit.
        return await self.agenerate_text(prompt, n, temperature, stop, callbacks)

    def is_finished(self, response):
        return all(g.generation_info.get("finish_reason") == "stop" for row in response.generations for g in row)

    async def close(self):
        if self._client:
            await self._client.close()


class LocalBGEEmbeddings(BaseRagasEmbeddings):
    def __init__(self):
        super().__init__()
        self.run_config = RunConfig(max_retries=1)

    def embed_documents(self, texts):
        from app.rag.embeddings.bge_m3 import EmbeddingService
        service = EmbeddingService.get_instance()
        service._load_model()
        if not service._initialized or service._model is None:
            raise BudgetBlocked("Real local BGE-M3 weights unavailable; mock vectors forbidden")
        return [v.dense for v in service._encode_hybrid_sync(texts)]

    def embed_query(self, text):
        return self.embed_documents([text])[0]

    async def aembed_documents(self, texts):
        return await asyncio.to_thread(self.embed_documents, texts)

    async def aembed_query(self, text):
        return (await self.aembed_documents([text]))[0]


def samples(record, *, redact_calls=True):
    # A capture must supply chronological messages. Do not invent a transcript
    # by appending tool calls after an already-final assistant response.
    from app.core.public_data import redact
    raw_record = record
    record = redact(record)
    messages = []
    for index, item in enumerate(record["messages"]):
        if item["role"] == "user":
            messages.append(HumanMessage(content=item["content"]))
        elif item["role"] == "tool":
            messages.append(ToolMessage(content=item["content"]))
        elif item["role"] == "assistant":
            call_item = item if redact_calls else raw_record['messages'][index]
            calls = [ToolCall(name=c["name"], args=c["args"]) for c in call_item.get("tool_calls", [])]
            messages.append(AIMessage(content=item.get("content", ""), tool_calls=calls or None))
    refs = (record if redact_calls else raw_record).get("reference_tool_calls")
    multi = MultiTurnSample(user_input=messages, reference=record.get("reference_goal"),
        reference_topics=record.get("reference_topics"), reference_tool_calls=None if refs is None else [ToolCall(**x) for x in refs])
    single = SingleTurnSample(user_input=record["query"], response=record.get("response"),
        retrieved_contexts=record.get("retrieved_contexts"), reference=record.get("reference_answer"))
    return single, multi


class RagasScorer:
    def __init__(self, settings, *, audit=False, metric_names=None, cache_context=None):
        if importlib.metadata.version("ragas") != "0.4.3":
            raise BudgetBlocked("RAGAS version differs from the frozen config")
        self.settings, self.audit = settings, audit
        # Freeze caller-owned benchmark configuration so later mutation cannot
        # silently move this scorer into another cache namespace.
        self.cache_context = copy.deepcopy(cache_context)
        self.ledger = BudgetLedger(settings.ragas_ledger_path)
        self.llm = AzureRagasJudge(settings=settings, audit=audit,
            semaphore=asyncio.Semaphore(settings.ragas_judge_concurrency), run_config=RunConfig(max_retries=1))
        self.metrics = {
            "CP": LLMContextPrecisionWithReference(llm=self.llm),
            "CR": LLMContextRecall(llm=self.llm),
            "F": Faithfulness(llm=self.llm),
            "RR": ResponseRelevancy(llm=self.llm, embeddings=LocalBGEEmbeddings(), strictness=3),
            "TA": TopicAdherenceScore(llm=self.llm, mode="f1"),
            "TCA": ToolCallAccuracy(strict_order=True),
            "TCF1": ToolCallF1(),
            "AGA": AgentGoalAccuracyWithReference(llm=self.llm),
        }
        if metric_names is not None:
            if not metric_names or set(metric_names)-set(self.metrics):
                raise ValueError("Unknown or empty RAGAS metric selection")
            self.metrics = {name:self.metrics[name] for name in metric_names}

    async def score(self, record):
        single, multi = samples(record)
        raw_multi = samples(record,redact_calls=False)[1]
        results = {}
        impl = hashlib.sha256(open(__file__, "rb").read()).hexdigest()
        for name, metric in self.metrics.items():
            reason = None
            if name in {"CP", "CR", "F", "RR"} and not record.get("rag_applicable"):
                reason = "RAG không áp dụng cho ca này"
            elif name in {"CP", "CR", "F"} and not record.get("retrieved_contexts"):
                reason = "Thiếu retrieved contexts hợp lệ"
            elif name in {"CP", "CR"} and not record.get("reference_answer"):
                reason = "Reference answer chưa được kiểm chứng"
            elif name in {"TCA", "TCF1"} and record.get("reference_tool_calls") is None:
                reason = "Chưa chốt reference tool calls theo fixture"
            elif name == "TCF1" and not record.get("reference_tool_calls") and not any(m.get("tool_calls") for m in record["messages"]):
                reason = "Tập tool rỗng cả hai phía: F1 không có positive support (RAGAS trả 0 mặc định)"
            elif name == "AGA" and not record.get("reference_goal"):
                reason = "Thiếu reference goal đã chốt"
            if reason:
                results[name] = {"status": "N/A", "score": None, "reason": reason}
                continue
            category = "audit" if self.audit else "judge"
            model = "gpt-5" if self.audit else self.settings.ragas_judge_model
            prompt_config = CONFIG | {"audit": self.audit}
            from app.core import public_data
            prompt_config['redaction_version']=public_data.VERSION
            prompt_config['redaction_implementation_sha256']=hashlib.sha256(open(public_data.__file__,'rb').read()).hexdigest()
            if self.cache_context is not None:
                prompt_config["cache_context"] = self.cache_context
            prompt_config['judge_429_retries']=getattr(self.settings,'ragas_judge_429_retries',0)
            key = cache_key(sample=record, reference={k: v for k, v in record.items() if k.startswith("reference")}, metric=name,
                model=model, version="2025-08-07", prompt_config=prompt_config, implementation=impl)
            cached = self.ledger.cache_get(key)
            if cached is not None:
                results[name] = dict(cached, cache_hit=True)
                continue
            try:
                if name in {'TA','AGA'} and record.get('judge_evidence_complete') is False:
                    raise BudgetBlocked('Full redacted execution evidence required by v2; do not reconstruct missing legacy output')
                if name not in {"TCA", "TCF1"}:
                    if not getattr(self.settings, "ragas_judge_enabled", False):
                        raise BudgetBlocked("Azure subscription disabled; judge service BLOCKED")
                    load_pricing(self.settings, category, self.settings.azure_openai_model if self.audit else self.settings.ragas_azure_deployment)
                from app.evaluation.audit import scope
                current = scope.get()
                audit_token = scope.set({**current, 'metric':name}) if current else None
                try:
                    metric_sample = raw_multi if name in {'TCA','TCF1'} else multi
                    value = await (metric.multi_turn_ascore(metric_sample) if name in {"TA", "TCA", "TCF1", "AGA"} else metric.single_turn_ascore(single))
                finally:
                    if audit_token is not None:
                        scope.reset(audit_token)
                if not math.isfinite(value) or not 0 <= value <= 1:
                    raise ValueError("Metric did not return a finite score in [0,1]")
                result = {"status": "SCORED", "score": float(value), "threshold": THRESHOLDS[name], "cache_hit": False}
                self.ledger.cache_put(key, result)
                results[name] = result
            except BudgetBlocked as exc:
                results[name] = {"status": "BLOCKED", "score": None, "reason": str(exc)}
            except Exception as exc:
                # Exception bodies from HTTP clients may include sensitive inputs.
                results[name] = {"status": "ERROR", "score": None, "reason": type(exc).__name__}
        return {"case_id": record["case_id"], "run_id": record["run_id"], "provider": record["provider"], "audit": self.audit,
                "config": CONFIG, "metrics": results}

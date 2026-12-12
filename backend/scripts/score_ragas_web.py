"""Score captured Web runs only. Never starts an Agent or a business tool."""
import asyncio
import json
from pathlib import Path


async def main():
    from app.core.config import get_settings
    from app.evaluation.ragas_adapter import RagasScorer
    root = Path("reports/ragas-web-20261210")
    scorer = RagasScorer(get_settings())
    records = json.loads((root / "web-captures.json").read_text(encoding="utf-8"))
    results = []
    try:
        for record in records:
            # A partial run still has valid tool-call evidence. LLM goal grading
            # is BLOCKED while judge unavailable; never synthesize a final answer.
            result = await scorer.score(record)
            results.append(result)
        (root / "ragas-scores.json").write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps([{"case": r["case_id"], "provider": r["provider"], "metrics": {k: v["status"] for k, v in r["metrics"].items()}} for r in results]))
    finally:
        await scorer.llm.close()


if __name__ == "__main__":
    asyncio.run(main())

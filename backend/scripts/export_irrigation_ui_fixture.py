"""Export SIMULATED presentation through the production projector; no DB/API/RPC."""
import json
from pathlib import Path
from app.agents.irrigation_presentation import irrigation_presentation

root = Path(__file__).resolve().parents[1]
data = json.loads((root / 'tests/fixtures/irrigation_analysis.json').read_text())
target = root / 'reports/irrigation-chat-ui/presentation_fixture.json'
target.parent.mkdir(parents=True, exist_ok=True)
target.write_text(json.dumps(irrigation_presentation(data), ensure_ascii=False), encoding='utf-8')
print(str(target))

"""Decision-support 65 (DS01..DS65) deterministic fixture-replay benchmark.

Separate from the legacy AG01..AG65 pipeline (``app.agent_benchmark.dataset``),
which stays unchanged. The source dataset is read-only input; every derived
interpretation (turn/order constraints, expected denials, raw-contract mapping)
lives in versioned adapters here and is labelled as an unreviewed draft.
"""

DATASET_RELATIVE_PATH = 'data/decision_support65.json'
ORACLE_VERSION = 'ds65-oracle-adapter-v2'
FIXTURE_ADAPTER_VERSION = 'ds65-fixture-contract-adapter-v10'
EVALUATOR_VERSION = 'ds65-evaluator-v8'
SCORING_PROTOCOL_VERSION = 'ds65-scoring-protocol-v6'

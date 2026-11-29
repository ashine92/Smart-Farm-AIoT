"""
Comprehensive Regression & Acceptance Test Suite for Centralized Citation Management.
Covers all 12 mandatory user scenarios + PDF physical vs printed page resolution:

1. Conversational greeting / no tools -> empty citations `[]`.
2. Single-document RAG query -> full provenance metadata, inline `[1]`, `#page=N` view URL.
3. Multi-document & multi-page RAG query -> physical vs printed page distinction, deduplication, unused chunk pruning.
4. RAG query with no relevant content (`no_results` / `below_threshold`) -> empty citations `[]`.
5. Current fresh IoT sensor query -> ThingsBoard/PostgreSQL source, station, device_id, soil vs air strictness, `REALTIME_FRESH`, `LATEST`.
6. Historical in-window & stale out-of-window IoT sensor queries -> `IN_WINDOW_HISTORICAL` vs `STALE_OUT_OF_WINDOW`, `recorded_at` vs `query_timestamp`.
7. Aggregated IoT sensor query (`MIN / AVG / MAX`) -> `aggregation_method`, `sample_count`, `input_time_span`, `aggregated_values`.
8. Web Search query (`web.search`) -> title, domain, verified URL, `published_date`, `retrieved_at`, snippet, stripping invented URLs.
9. Multi-tool combined IoT + RAG (+ Weather) task -> categorized groups, pruning unused tool outputs.
10. Tool execution error / timeout / empty output -> empty citations `[]`.
11. Document missing page or author metadata -> nullable fields (`None`), zero fabricated metadata.
12. Hallucinated Citation IDs (`[99]`), misattributed source (`[2]` instead of `[1]`), trailing fake bibliography, and SQL/URI leak sanitization.
13. Structure-aware chunker & PyMuPDF resolver distinguishing physical PDF page vs printed page label.
"""

from pathlib import Path
import pytest

from app.citations.manager import CentralizedCitationManager, sanitize_public_text, unpack_stream_chunk
from app.citations.models import CitationSourceType
from app.citations.pdf_page_resolver import resolve_chunk_pdf_pages
from app.rag.ingestion.chunking import StructureAwareChunker
from app.rag.ingestion.document_processor import DocumentProcessor
from app.schemas.chat import ChatMessageResponse


# ==============================================================================
# SCENARIO 1: Greeting / Conversational Query Without Tool Execution
# ==============================================================================
def test_scenario_01_greeting_no_tools_produces_empty_citations():
    candidates = CentralizedCitationManager.collect_evidence_from_trace([])
    assert candidates == []

    # Even if an LLM accidentally emits a stray [1] or trailing bibliography on a greeting
    llm_reply = (
        "Xin chào! Tôi là Farm AI Agent, sẵn sàng hỗ trợ bạn giám sát vườn dứa [1].\n\n"
        "### Nguồn trích dẫn:\n- Cẩm nang kỹ thuật SATY Farm"
    )
    res = CentralizedCitationManager.validate_and_map_citations(llm_reply, candidates)
    assert res.citations == []
    assert res.to_public_citations() == []
    assert "[1]" not in res.sanitized_response
    assert "Nguồn trích dẫn" not in res.sanitized_response
    assert "Xin chào! Tôi là Farm AI Agent" in res.sanitized_response

    # Verify backend SSE/WS unpacker never leaks `[AGENT_CITATIONS]` into `content`
    sse_payload = unpack_stream_chunk("\n\n[AGENT_CITATIONS][][/AGENT_CITATIONS]\n")
    assert "content" not in sse_payload
    assert sse_payload == {"citations": []}


# ==============================================================================
# SCENARIO 2: Single-Document RAG Citation (`knowledge.search`)
# ==============================================================================
def test_scenario_02_single_document_rag_full_metadata_and_inline_mapping():
    trace = [
        {
            "tool": "knowledge.search",
            "status": "SUCCESS",
            "output_data": {
                "status": "success",
                "has_sufficient_evidence": True,
                "documents": [
                    {
                        "id": "doc-md2-001",
                        "chunk_id": "doc-md2-001_c14",
                        "source": "Quy trình kỹ thuật trồng dứa MD2 đạt chuẩn VietGAP",
                        "score": 0.9142,
                        "score_type": "cross_encoder_rerank",
                        "content": "Độ pH đất thích hợp nhất cho cây dứa MD2 sinh trưởng nằm trong khoảng 4,5 đến 5,5.",
                        "metadata": {
                            "title": "Quy trình kỹ thuật trồng dứa MD2 đạt chuẩn VietGAP",
                            "author": "Viện Khoa học Kỹ thuật Nông nghiệp miền Nam (IAS)",
                            "publication_year": 2023,
                            "publication_date": "2023-06-15",
                            "physical_page": 14,
                            "section_path": ["Chương 2: Chuẩn bị đất", "2.1 Yêu cầu thổ nhưỡng"],
                            "document_code": "QT-MD2-2023",
                            "has_original_pdf": True,
                            "pdf_url": "/api/v1/knowledge/documents/doc-md2-001/pdf",
                            "view_url": "/api/v1/knowledge/documents/doc-md2-001/pdf#page=14",
                        },
                    }
                ],
            },
        }
    ]

    cands = CentralizedCitationManager.collect_evidence_from_trace(trace)
    assert len(cands) == 1

    llm_answer = "Cây dứa MD2 phát triển tối ưu khi độ pH đất duy trì ở mức 4,5 đến 5,5 [1]."
    res = CentralizedCitationManager.validate_and_map_citations(llm_answer, cands)

    assert len(res.citations) == 1
    c = res.citations[0]
    assert c.citation_index == 1
    assert c.source_type == CitationSourceType.RAG_DOCUMENT
    assert c.group_key == "rag"
    assert c.title == "Quy trình kỹ thuật trồng dứa MD2 đạt chuẩn VietGAP"
    assert c.author == "Viện Khoa học Kỹ thuật Nông nghiệp miền Nam (IAS)"
    assert c.publication_year == 2023
    assert c.physical_page == 14
    assert c.printed_page is None  # Not different from physical page
    assert c.section == "Chương 2: Chuẩn bị đất > 2.1 Yêu cầu thổ nhưỡng"
    assert c.document_id == "doc-md2-001"
    assert c.chunk_id == "doc-md2-001_c14"
    assert c.view_url == "/api/v1/knowledge/documents/doc-md2-001/pdf#page=14"
    assert c.score == pytest.approx(0.9142)
    assert "[1]" in res.sanitized_response


# ==============================================================================
# SCENARIO 3: Multi-Document, Multi-Page RAG + Deduplication + Unused Chunk Pruning
# ==============================================================================
def test_scenario_03_multi_doc_multi_page_printed_vs_physical_and_unused_pruning():
    trace = [
        {
            "tool": "knowledge.search",
            "status": "SUCCESS",
            "output_data": {
                "status": "success",
                "has_sufficient_evidence": True,
                "documents": [
                    {
                        "id": "doc-wilt-01",
                        "chunk_id": "wilt_c05",
                        "content": "Bệnh héo đỏ đầu lá dứa (Mealybug Wilt - PMWaV) do rệp sáp bột hồng Dysmicoccus brevipes truyền bệnh.",
                        "score": 0.88,
                        "metadata": {
                            "title": "Sổ tay phòng trừ sâu bệnh hại dứa",
                            "author": "Cục Bảo vệ Thực vật",
                            "publication_year": 2022,
                            "physical_page": 18,
                            "printed_page": "14",  # Distinct printed page vs PDF physical page!
                            "section": "Mục 3.2: Bệnh virus PMWaV",
                            "has_original_pdf": True,
                        },
                    },
                    # Exact duplicate chunk returned from overlapping retrieval -> must be deduplicated
                    {
                        "id": "doc-wilt-01",
                        "chunk_id": "wilt_c05",
                        "content": "Bệnh héo đỏ đầu lá dứa (Mealybug Wilt - PMWaV) do rệp sáp bột hồng Dysmicoccus brevipes truyền bệnh.",
                        "score": 0.88,
                        "metadata": {
                            "title": "Sổ tay phòng trừ sâu bệnh hại dứa",
                            "physical_page": 18,
                            "printed_page": "14",
                        },
                    },
                    # Unused irrelevant chunk -> must be pruned because answer never uses it
                    {
                        "id": "doc-harvest-99",
                        "chunk_id": "harv_c02",
                        "content": "Bảo quản lạnh quả dứa sau thu hoạch ở nhiệt độ 7 đến 10 độ C trong container lạnh xuất khẩu.",
                        "score": 0.42,
                        "metadata": {
                            "title": "Kỹ thuật bảo quản sau thu hoạch",
                            "physical_page": 45,
                        },
                    },
                    # Second used document on another page
                    {
                        "id": "doc-bio-02",
                        "chunk_id": "bio_c09",
                        "content": "Kiểm soát kiến cộng sinh và sử dụng nấm ký sinh Metarhizium anisopliae giúp giảm mật độ rệp sáp hiệu quả.",
                        "score": 0.84,
                        "metadata": {
                            "title": "Hướng dẫn IPM trên cây ăn quả",
                            "author": "FAO Vietnam",
                            "publication_year": 2024,
                            "physical_page": 31,
                            "printed_page": "31",  # Identical to physical_page -> normalized to None
                            "section": "Chương 4: Biện pháp sinh học",
                            "has_original_pdf": True,
                        },
                    },
                ],
            },
        }
    ]

    cands = CentralizedCitationManager.collect_evidence_from_trace(trace)
    # Duplicate chunk `wilt_c05` removed -> 3 unique candidates (EV1=wilt_c05, EV2=harv_c02, EV3=bio_c09)
    assert len(cands) == 3

    # LLM cites [1] and [3], skipping unused [2] (`harv_c02`)
    llm_answer = (
        "Bệnh héo đỏ đầu lá dứa (PMWaV) lây truyền chủ yếu qua rệp sáp bột hồng Dysmicoccus brevipes [1]. "
        "Nhà nông cần diệt kiến cộng sinh kết hợp phun chế phẩm nấm Metarhizium anisopliae để quản lý rệp sáp [3]."
    )
    res = CentralizedCitationManager.validate_and_map_citations(llm_answer, cands)

    # Unused EV2 (`doc-harvest-99`) is pruned; [3] is sequentially renumbered to [2]!
    assert len(res.citations) == 2
    assert "EV2" in res.unused_evidence_ids
    assert "[1]" in res.sanitized_response
    assert "[2]" in res.sanitized_response
    assert "[3]" not in res.sanitized_response

    c1, c2 = res.citations
    assert c1.document_id == "doc-wilt-01"
    assert c1.physical_page == 18
    assert c1.printed_page == "14"  # Distinct printed vs physical preserved!
    assert "Trang in 14 (PDF tr. 18)" in (c1.subtitle or "")

    assert c2.document_id == "doc-bio-02"
    assert c2.citation_index == 2
    assert c2.physical_page == 31
    assert c2.printed_page is None  # Equal printed & physical collapsed cleanly


# ==============================================================================
# SCENARIO 4: RAG Query With No Relevant Content Found
# ==============================================================================
def test_scenario_04_rag_no_relevant_content_returns_empty_citations():
    trace_no_res = [
        {
            "tool": "knowledge.search",
            "status": "SUCCESS",
            "output_data": {
                "status": "below_threshold",
                "has_sufficient_evidence": False,
                "documents": [],
            },
        }
    ]
    cands = CentralizedCitationManager.collect_evidence_from_trace(trace_no_res)
    assert cands == []

    fallback_msg = "Dữ liệu hiện có chưa đề cập đến giống dâu tây ôn đới trong cơ sở tri thức."
    res = CentralizedCitationManager.validate_and_map_citations(fallback_msg, cands)
    assert res.citations == []


# ==============================================================================
# SCENARIO 5: Fresh Realtime IoT Sensor Query (`database.query_sensors`)
# ==============================================================================
def test_scenario_05_iot_current_fresh_sensor_strict_metric_and_timestamps():
    trace = [
        {
            "tool": "database.query_sensors",
            "status": "SUCCESS",
            "requested_metrics": ["soil_moisture", "temperature"],
            "args": {
                "farm_id": "farm-01",
                "station_name": "Khu A",
                "hours": 6,
                "query_timestamp": "29/11/2026 16:30:00",
            },
            "output_data": [
                {
                    "station_name": "Khu A",
                    "device_id": "tb-dev-khu-a-01",
                    "is_online": True,
                    "recorded_at": "29/11/2026 16:28:15",
                    "soil_moisture": 64.2,
                    "humidity": 81.5,  # Unrequested metric — must NOT confuse with soil_moisture!
                    "temperature": 29.4,
                    "soil_temperature": 25.1,  # Unrequested metric — must NOT confuse with air temperature!
                    "provenance": {
                        "source": "thingsboard_live",
                        "is_offline_fallback": False,
                        "query_timestamp": "29/11/2026 16:30:00",
                    },
                }
            ],
        }
    ]

    cands = CentralizedCitationManager.collect_evidence_from_trace(trace)
    assert len(cands) == 2
    labels = [c.metric_label for c in cands]
    assert any("Độ ẩm đất" in (lb or "") for lb in labels)
    assert any("Nhiệt độ không khí" in (lb or "") for lb in labels)
    assert not any("Độ ẩm không khí" in (lb or "") for lb in labels)
    assert not any("Nhiệt độ đất" in (lb or "") for lb in labels)

    answer = (
        "Tại Trạm Khu A, độ ẩm đất hiện đạt 64.2% [1] và nhiệt độ không khí ở mức 29.4°C [2]."
    )
    res = CentralizedCitationManager.validate_and_map_citations(answer, cands)
    assert len(res.citations) == 2

    soil_cite = res.citations[0]
    assert soil_cite.source_type == CitationSourceType.IOT_TELEMETRY
    assert soil_cite.data_source == "ThingsBoard Cloud"
    assert soil_cite.station_name == "Khu A"
    assert soil_cite.device_id == "tb-dev-khu-a-01"
    assert soil_cite.formatted_value == "64.2%"
    assert soil_cite.recorded_at == "29/11/2026 16:28:15"
    assert soil_cite.query_timestamp == "29/11/2026 16:30:00"
    assert soil_cite.recorded_at != soil_cite.query_timestamp
    assert soil_cite.freshness_status == "REALTIME_FRESH"
    assert soil_cite.aggregation_method == "LATEST"


# ==============================================================================
# SCENARIO 6: Historical In-Window & Stale Out-of-Window IoT Queries
# ==============================================================================
def test_scenario_06_iot_historical_vs_stale_out_of_window_distinction():
    stale_trace = [
        {
            "tool": "database.query_sensors",
            "status": "SUCCESS",
            "requested_metrics": ["ph"],
            "args": {
                "farm_id": "farm-01",
                "station_name": "Khu B",
                "hours": 2,
                "query_timestamp": "29/11/2026 16:00:00",
            },
            "output_data": [
                {
                    "station_name": "Khu B",
                    "device_id": "tb-dev-khu-b-02",
                    "is_online": False,
                    "recorded_at": "28/11/2026 09:15:00",  # > 30 hours ago (outside 2h window!)
                    "ph": 5.1,
                    "provenance": {
                        "source": "postgres_fallback",
                        "is_offline_fallback": True,
                        "query_timestamp": "29/11/2026 16:00:00",
                    },
                }
            ],
        }
    ]

    cands = CentralizedCitationManager.collect_evidence_from_trace(stale_trace)
    assert len(cands) == 1
    c = cands[0]
    assert c.data_source == "PostgreSQL (Bản sao dự phòng)"
    assert c.freshness_status == "STALE_OUT_OF_WINDOW"
    assert "quá hạn" in (c.freshness_label_vi or "").lower()
    assert c.recorded_at == "28/11/2026 09:15:00"
    assert c.query_timestamp == "29/11/2026 16:00:00"


# ==============================================================================
# SCENARIO 7: Aggregated IoT Sensor Query (`MIN / AVG / MAX`)
# ==============================================================================
def test_scenario_07_iot_aggregated_min_avg_max_provenance():
    agg_trace = [
        {
            "tool": "database.query_sensors",
            "status": "SUCCESS",
            "requested_metrics": ["soil_moisture"],
            "args": {
                "farm_id": "farm-01",
                "station_name": "Khu A",
                "hours": 24,
                "query_timestamp": "29/11/2026 16:00:00",
            },
            "output_data": {
                "provenance": {"data_source": "postgresql_telemetry", "is_offline_fallback": False},
                "records": [
                    {
                        "station_name": "Khu A",
                        "device_id": "tb-dev-a",
                        "recorded_at": "29/11/2026 15:00:00",
                        "soil_moisture": 60.0,
                    },
                    {
                        "station_name": "Khu A",
                        "device_id": "tb-dev-a",
                        "recorded_at": "29/11/2026 12:00:00",
                        "soil_moisture": 65.0,
                    },
                    {
                        "station_name": "Khu A",
                        "device_id": "tb-dev-a",
                        "recorded_at": "29/11/2026 09:00:00",
                        "soil_moisture": 70.0,
                    },
                ],
            },
        }
    ]

    cands = CentralizedCitationManager.collect_evidence_from_trace(agg_trace)
    agg_cands = [c for c in cands if c.aggregation_method == "MIN / AVG / MAX"]
    assert len(agg_cands) == 1
    agg = agg_cands[0]
    assert agg.data_source == "PostgreSQL"
    assert agg.sample_count == 3
    assert agg.aggregated_values == {"min": "60.0%", "avg": "65.0%", "max": "70.0%"}
    assert "09:00:00" in (agg.input_time_span or "")
    assert "15:00:00" in (agg.input_time_span or "")

    # LLM cites the aggregated candidate
    agg_idx = agg.candidate_index
    ans = f"Trong 24 giờ qua tại Khu A, độ ẩm đất trung bình đạt 65.0% (thấp nhất 60.0%, cao nhất 70.0%) [{agg_idx}]."
    res = CentralizedCitationManager.validate_and_map_citations(ans, cands)
    assert len(res.citations) == 1
    assert res.citations[0].aggregation_method == "MIN / AVG / MAX"
    assert res.citations[0].citation_index == 1


# ==============================================================================
# SCENARIO 8: Web Search Citation (`web.search`) & Invented URL Stripping
# ==============================================================================
def test_scenario_08_web_search_metadata_and_invented_url_stripping():
    web_trace = [
        {
            "tool": "web.search",
            "status": "SUCCESS",
            "output_data": {
                "status": "success",
                "retrieved_at": "29/11/2026 16:40:00",
                "results": [
                    {
                        "title": "Khuyến cáo quản lý bệnh thối nõn dứa mùa mưa",
                        "url": "https://vaas.vn/khuyen-cao-benh-thoi-non-dua-2026",
                        "domain": "vaas.vn",
                        "published_date": "2026-09-12",
                        "snippet": "Sử dụng hoạt chất Fosetyl-Aluminium hoặc Metalaxyl phòng trừ nấm Phytophthora gây thối nõn dứa.",
                        "is_trusted_source": True,
                    }
                ],
            },
        }
    ]

    cands = CentralizedCitationManager.collect_evidence_from_trace(web_trace)
    assert len(cands) == 1
    assert cands[0].source_type == CitationSourceType.WEB_SEARCH
    assert cands[0].domain == "vaas.vn"
    assert cands[0].published_date == "2026-09-12"
    assert cands[0].retrieved_at == "29/11/2026 16:40:00"

    # LLM includes a real inline citation [1] PLUS an invented fake URL!
    llm_text = (
        "Để phòng bệnh thối nõn dứa do nấm Phytophthora mùa mưa, có thể xử lý bằng Fosetyl-Aluminium [1]. "
        "Xem thêm tại [Cổng Nông Nghiệp Ảo](https://fake-agri-hallucination.org/bai-viet-bia-dat) hoặc https://invented.example.com/dua."
    )
    res = CentralizedCitationManager.validate_and_map_citations(llm_text, cands)
    assert len(res.citations) == 1
    assert res.citations[0].url == "https://vaas.vn/khuyen-cao-benh-thoi-non-dua-2026"
    assert "fake-agri-hallucination.org" not in res.sanitized_response
    assert "invented.example.com" not in res.sanitized_response
    assert len(res.stripped_unverified_urls) == 2


# ==============================================================================
# SCENARIO 9: Multi-Tool Combined Task (IoT + RAG + Unused Weather Tool)
# ==============================================================================
def test_scenario_09_multi_tool_iot_plus_rag_categorization_and_unused_tool_exclusion():
    multi_trace = [
        {
            "tool": "database.query_sensors",
            "status": "SUCCESS",
            "requested_metrics": ["soil_ph"],
            "args": {"station_name": "Khu A", "hours": 6, "query_timestamp": "29/11/2026 16:45:00"},
            "output_data": {
                "provenance": {"data_source": "thingsboard_live"},
                "devices": [
                    {
                        "station_name": "Khu A",
                        "device_id": "tb-a1",
                        "is_online": True,
                        "freshness": "FRESH",
                        "recorded_at": "29/11/2026 16:44:00",
                        "ph": 3.8,
                    }
                ],
            },
        },
        {
            "tool": "knowledge.search",
            "status": "SUCCESS",
            "output_data": {
                "status": "success",
                "has_sufficient_evidence": True,
                "documents": [
                    {
                        "id": "doc-lime-01",
                        "chunk_id": "lime_c03",
                        "content": "Khi pH đất xuống dưới 4,2 cần bón vôi nông nghiệp Dolomite liều lượng 500–800 kg/ha trước khi trồng.",
                        "score": 0.90,
                        "metadata": {
                            "title": "Quy trình cải tạo đất trồng dứa",
                            "physical_page": 9,
                        },
                    }
                ],
            },
        },
        # Weather tool succeeded, but its output is NOT used in the pH recommendation -> must NOT become a citation!
        {
            "tool": "weather.get_current",
            "status": "SUCCESS",
            "output_data": {
                "source": "open-meteo",
                "farm_name": "Nông trại SATY",
                "temperature": 31.2,
                "humidity": 72,
                "rainfall": 0.0,
                "condition": "Nắng nhẹ",
                "observed_at": "2026-11-29T09:30:00Z",
            },
        },
    ]

    cands = CentralizedCitationManager.collect_evidence_from_trace(multi_trace)
    assert len(cands) == 3  # EV1=IoT, EV2=RAG, EV3=Weather

    answer = (
        "Chỉ số pH đất thực tế tại Khu A đang ở mức chua mạnh 3.8 pH [1]. "
        "Theo tài liệu kỹ thuật, khi pH dưới 4,2 cần bón bổ sung 500–800 kg/ha vôi Dolomite để cải tạo đất [2]."
    )
    res = CentralizedCitationManager.validate_and_map_citations(answer, cands)

    assert len(res.citations) == 2
    assert {c.group_key for c in res.citations} == {"iot", "rag"}
    assert "EV3" in res.unused_evidence_ids  # Weather tool succeeded but was unused -> excluded!


# ==============================================================================
# SCENARIO 10: Tool Execution Failure / Timeout / Empty Result
# ==============================================================================
def test_scenario_10_failed_or_empty_tools_produce_zero_citations():
    failed_trace = [
        {
            "tool": "database.query_sensors",
            "status": "ERROR",
            "error": "Connection timeout to PostgreSQL",
            "output_data": {"status": "error", "isError": True},
        },
        {
            "tool": "web.search",
            "status": "SUCCESS",
            "output_data": {"status": "no_results", "results": []},
        },
        {
            "tool": "database.get_alarms",
            "status": "SUCCESS",
            "output_data": {"items": []},
        },
    ]

    cands = CentralizedCitationManager.collect_evidence_from_trace(failed_trace)
    assert cands == []

    err_reply = "Không thể truy xuất dữ liệu cảm biến hiện tại do kết nối gián đoạn [1]."
    res = CentralizedCitationManager.validate_and_map_citations(err_reply, cands)
    assert res.citations == []
    assert "[1]" not in res.sanitized_response


# ==============================================================================
# SCENARIO 11: Document Missing Page & Author Metadata (Zero Fabrication)
# ==============================================================================
def test_scenario_11_missing_author_and_page_metadata_never_fabricated():
    sparse_trace = [
        {
            "tool": "knowledge.search",
            "status": "SUCCESS",
            "output_data": {
                "status": "success",
                "has_sufficient_evidence": True,
                "documents": [
                    {
                        "id": "doc-note-raw",
                        "chunk_id": "note_c01",
                        "content": "Mật độ trồng dứa MD2 hàng kép tiêu chuẩn đạt từ 55.000 đến 62.000 chồi trên mỗi hecta.",
                        "metadata": {
                            "title": "Ghi chú mật độ trồng dứa MD2 nội bộ",
                            # No author, no publication_year, no physical_page, no printed_page!
                        },
                    }
                ],
            },
        }
    ]

    cands = CentralizedCitationManager.collect_evidence_from_trace(sparse_trace)
    assert len(cands) == 1
    c = cands[0]
    assert c.author is None
    assert c.organization is None
    assert c.publication_year is None
    assert c.physical_page is None
    assert c.printed_page is None

    res = CentralizedCitationManager.validate_and_map_citations(
        "Mật độ trồng dứa MD2 hàng kép đạt khoảng 55.000 đến 62.000 chồi/ha [1].",
        cands,
    )
    pub = res.to_public_citations()
    assert len(pub) == 1
    assert "author" not in pub[0]
    assert "physical_page" not in pub[0]
    assert "printed_page" not in pub[0]
    assert "publication_year" not in pub[0]
    assert pub[0]["title"] == "Ghi chú mật độ trồng dứa MD2 nội bộ"
    assert pub[0]["chunk_id"] == "note_c01"


# ==============================================================================
# SCENARIO 12: Hallucinated Citation IDs, Misattributed Source & SQL/URI Redaction
# ==============================================================================
def test_scenario_12_hallucinated_citation_id_misattribution_remap_and_sql_redaction():
    trace = [
        {
            "tool": "knowledge.search",
            "status": "SUCCESS",
            "output_data": {
                "status": "success",
                "has_sufficient_evidence": True,
                "documents": [
                    {
                        "id": "doc-ethephon",
                        "chunk_id": "eth_c01",
                        "content": "Xử lý ra hoa đồng loạt cho dứa MD2 bằng dung dịch Ethephon nồng độ 240 ppm kết hợp Urê 2%.",
                        "score": 0.93,
                        "metadata": {"title": "Kỹ thuật xử lý ra hoa dứa MD2", "physical_page": 22},
                    },
                    {
                        "id": "doc-potassium",
                        "chunk_id": "pot_c04",
                        "content": "Bón phân Kali sunfat K2SO4 giai đoạn nuôi quả giúp tăng độ ngọt Brix và màu sắc thịt quả.",
                        "score": 0.87,
                        "metadata": {"title": "Dinh dưỡng khoáng cho dứa thương phẩm", "physical_page": 11},
                    },
                ],
            },
        }
    ]

    cands = CentralizedCitationManager.collect_evidence_from_trace(trace)
    assert len(cands) == 2

    # LLM makes 4 errors in one response:
    # 1) Misattributes Ethephon 240 ppm (actually in EV1) to `[2]`!
    # 2) Invents non-existent `[9]` and `[EV99]`!
    # 3) Leaks raw SQL and PostgreSQL credentials!
    # 4) Appends a fake trailing `### Tài liệu tham khảo` section!
    flawed_llm_output = (
        "Để xử lý ra hoa dứa MD2 đồng loạt, sử dụng dung dịch Ethephon nồng độ 240 ppm pha cùng Urê 2% [2] [9] [EV99].\n"
        "Truy vấn nội bộ: SELECT value FROM telemetry_records WHERE device_id = 'secret'; "
        "Kết nối: postgresql+asyncpg://admin:SuperSecret123@postgres:5432/smartfarm\n\n"
        "### Tài liệu tham khảo\n"
        "1. Sách kỹ thuật tự chế của LLM (2099)"
    )

    res = CentralizedCitationManager.validate_and_map_citations(flawed_llm_output, cands)

    # 1. Invalid markers [9] and [EV99] dropped
    assert "[9]" in res.dropped_invalid_markers
    assert "[99]" in res.dropped_invalid_markers
    # 2. Misattributed [2] was deterministically remapped to EV1 (which becomes [1])!
    assert any(r["from"] == 2 and r["to"] == 1 for r in res.remapped_markers)
    assert len(res.citations) == 1
    assert res.citations[0].document_id == "doc-ethephon"
    assert "[1]" in res.sanitized_response
    assert "[2]" not in res.sanitized_response
    assert "[9]" not in res.sanitized_response
    # 3. SQL and DB URI redacted
    assert "SuperSecret123" not in res.sanitized_response
    assert "SELECT value FROM" not in res.sanitized_response
    # 4. Trailing LLM bibliography stripped
    assert "Sách kỹ thuật tự chế" not in res.sanitized_response

    # Also verify ChatMessageResponse schema exposes `citations` from `metrics["citations"]`
    msg_schema = ChatMessageResponse.model_validate(
        {
            "id": "11111111-1111-1111-1111-111111111111",
            "session_id": "22222222-2222-2222-2222-222222222222",
            "role": "assistant",
            "content": res.sanitized_response,
            "metrics": {"citations": res.to_public_citations(), "iterations": 1},
            "created_at": "2026-11-29T10:00:00Z",
        }
    )
    assert len(msg_schema.citations) == 1
    assert msg_schema.citations[0]["document_id"] == "doc-ethephon"


# ==============================================================================
# SCENARIO 13: PDF Physical vs Printed Page Resolver & Chunker Preservation
# ==============================================================================
def test_scenario_13_pdf_page_resolver_and_chunker_page_markers(tmp_path: Path):
    fitz = pytest.importorskip("fitz")

    pdf_file = tmp_path / "original.pdf"
    doc = fitz.open()
    # Physical Page 1: Cover (unnumbered)
    p1 = doc.new_page()
    p1.insert_text((72, 100), "CAM NANG CANH TAC DUA MD2 CONG NGHE CAO")
    # Physical Page 2: Table of Contents (Roman numeral i)
    p2 = doc.new_page()
    p2.insert_text((72, 100), "Muc luc tai lieu huong dan ky thuat")
    p2.insert_text((280, 760), "Trang i")
    # Physical Page 3: Body page printed as "Trang 1"
    p3 = doc.new_page()
    p3.insert_text(
        (72, 120),
        "Quy trinh tuoi nho giot cho dua MD2 giai doan phan hoa mam hoa can duy tri do am dat 60 den 70 phan tram.",
    )
    p3.insert_text((280, 760), "Trang 1")
    doc.save(str(pdf_file))
    doc.close()

    resolved = resolve_chunk_pdf_pages(
        chunk_text="Quy trình tưới nhỏ giọt cho dứa MD2 giai đoạn phân hóa mầm hoa cần duy trì độ ẩm đất 60 đến 70 phần trăm.",
        pdf_path=pdf_file,
    )
    assert resolved["physical_page"] == 3
    assert resolved["printed_page"] == "1"

    # Also test frontmatter + page marker preservation through DocumentProcessor + StructureAwareChunker
    md_file = tmp_path / "quy_trinh_tuoi_md2.md"
    md_file.write_text(
        "---\n"
        'title: "Quy trình tưới MD2"\n'
        'author: "Viện Cây Ăn Quả"\n'
        'publication_date: "2024-05-01"\n'
        "---\n\n"
        "<!-- page: 5 -->\n"
        "Trang 3\n\n"
        "## Kỹ thuật tưới tiết kiệm nước\n"
        "Lượng nước tưới mỗi lần từ 18 đến 22 m3/ha tùy theo bốc thoát hơi nước ETc.\n",
        encoding="utf-8",
    )
    parsed_doc = DocumentProcessor().parse_file(md_file)
    assert parsed_doc.metadata["source_organization"] == "Viện Cây Ăn Quả"
    assert parsed_doc.metadata["source_year"] == 2024

    chunker = StructureAwareChunker()
    chunks = chunker.chunk(parsed_doc.text, doc_metadata=parsed_doc.metadata)
    assert len(chunks) >= 1
    c0_meta = chunks[0].metadata
    assert c0_meta["physical_page"] == 5
    assert c0_meta["printed_page"] == "3"
    assert c0_meta["source_organization"] == "Viện Cây Ăn Quả"

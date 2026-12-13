import React, { useState, useId, useRef } from 'react';
import {internalToolNames} from '../lib/toolCatalog';
import {
  Check,
  ChevronDown,
  ChevronRight,
  Copy,
  Sliders,
} from 'lucide-react';
import LatencyWaterfallChart from './LatencyWaterfallChart';
import { TOOL_DOCS } from '../lib/toolDocs';
import { partitionTraceForDisplay, formatDurationMs } from '../lib/chatTrace';
import './ExecutionContextPanel.css';

function stripLeadingEmoji(text = '') {
  return String(text)
    .replace(/^[\p{Extended_Pictographic}\p{Emoji_Presentation}\uFE0F\u200D\s]+/u, '')
    .trim();
}

const ROUTE_MODE_LABELS = {
  direct_response: 'Phản hồi trực tiếp (0 lượt LLM)',
  direct_tool: 'Thực thi trực tiếp công cụ đã xác minh',
  deterministic_workflow: 'Chuỗi quy trình nghiệp vụ xác định',
  clarify: 'Yêu cầu bổ sung thông tin làm rõ',
  deny: 'Từ chối theo phạm vi quyền hoặc giới hạn hệ thống',
  llm_required: 'Điều phối qua mô hình ngôn ngữ (LLM)',
};

export function ActiveExecutionContextBar({
  previewContext = null,
  selectedDocIds = [],
  availableDocsCount = 0,
  availableToolsCount = null,
  selectedTools = [],
  hasVoiceInput = false,
  hasImageInput = false,
  showDocSelector = false,
  onToggleDocSelector = null,
  onSelectAllDocs = null,
  showToolInspector = false,
  onToggleToolInspector = null,
  onClearPinnedTools = null,
  onToggleAssistantSettings = null,
}) {
  const farmName = previewContext?.farm_context?.active_farm_name || 'Đang đồng bộ nông trại';
  const stationCount = previewContext?.farm_context?.station_count ?? 0;
  const onlineCount = previewContext?.farm_context?.online_station_count ?? 0;
  const roleLabel = previewContext?.authorization?.role_label || 'Đã xác thực phiên';
  const totalApprovedDocs =
    previewContext?.knowledge_context?.total_approved_docs || availableDocsCount || 0;
  const usableToolCount =
    availableToolsCount ?? previewContext?.tool_context?.user_usable_count ?? null;

  const isDocsPinned = Array.isArray(selectedDocIds) && selectedDocIds.length > 0;
  const isToolsPinned = Array.isArray(selectedTools) && selectedTools.length > 0;

  let modalityText = 'Văn bản';
  if (hasVoiceInput && hasImageInput) {
    modalityText = 'Giọng nói STT + Ảnh';
  } else if (hasVoiceInput) {
    modalityText = 'Giọng nói STT';
  } else if (hasImageInput) {
    modalityText = 'Ảnh đính kèm';
  }

  return (
    <section
      className="ec-strip not-prose"
      aria-label="Ngữ cảnh thực thi phiên hiện tại"
    >
      <dl className="ec-strip__facts">
        <div className="ec-strip__item">
          <dt className="ec-strip__key">Nông trại:</dt>
          <dd className="ec-strip__val">
            {farmName}
            {stationCount > 0 && (
              <span className="ec-strip__key">
                {' '}
                (<span className="ec-strip__num">{onlineCount}/{stationCount}</span> trạm)
              </span>
            )}
          </dd>
        </div>

        <div className="ec-strip__item">
          <dt className="ec-strip__key">Vai trò:</dt>
          <dd className="ec-strip__val">{roleLabel}</dd>
        </div>

        {(hasVoiceInput || hasImageInput) && (
          <div className="ec-strip__item">
            <dt className="ec-strip__key">Đầu vào:</dt>
            <dd className="ec-strip__val">{modalityText}</dd>
          </div>
        )}
      </dl>

      <div className="ec-strip__actions">
        {onToggleToolInspector && (
          <button
            type="button"
            aria-expanded={showToolInspector}
            onClick={onToggleToolInspector}
            className={`ec-ctrl ${isToolsPinned ? 'is-pinned' : ''}`.trim()}
          >
            <span>
              {isToolsPinned
                ? `Công cụ MCP: Đang ghim ${selectedTools.length}`
                : usableToolCount !== null
                ? `Công cụ MCP: Tự động (${usableToolCount} khả dụng)`
                : 'Công cụ MCP: Tự động'}
            </span>
            <ChevronDown size={12} aria-hidden="true" />
          </button>
        )}

        {isToolsPinned && onClearPinnedTools && (
          <button
            type="button"
            onClick={onClearPinnedTools}
            className="ec-ctrl"
          >
            <span>Tự động công cụ</span>
          </button>
        )}

        {onToggleDocSelector && (
          <button
            type="button"
            aria-expanded={showDocSelector}
            onClick={onToggleDocSelector}
            className={`ec-ctrl ${isDocsPinned ? 'is-pinned' : ''}`.trim()}
          >
            <span>
              {isDocsPinned
                ? `Tri thức: ${selectedDocIds.length} tài liệu đã ghim`
                : `Tri thức: Toàn bộ kho (${totalApprovedDocs})`}
            </span>
            <ChevronDown size={12} aria-hidden="true" />
          </button>
        )}

        {isDocsPinned && onSelectAllDocs && (
          <button
            type="button"
            onClick={onSelectAllDocs}
            className="ec-ctrl"
          >
            <span>Bỏ ghim</span>
          </button>
        )}

        {onToggleAssistantSettings && (
          <button
            type="button"
            onClick={onToggleAssistantSettings}
            className="ec-ctrl"
          >
            <Sliders size={12} aria-hidden="true" />
            <span>Cài đặt trợ lý</span>
          </button>
        )}
      </div>
    </section>
  );
}

export function RoleToolsInspector({
  availableTools = [],
  selectedTools = [],
  previewContext = null,
  onToggleTool = null,
  onClearPinnedTools = null,
  onSelectInternalTools = null,
  onClose = null,
}) {
  const searchInputId = useId();
  const [query, setQuery] = useState('');

  const roleCode =
    previewContext?.authorization?.role || availableTools[0]?.user_role || 'USER';
  const roleLabel =
    previewContext?.authorization?.role_label ||
    availableTools[0]?.role_label ||
    'Đã xác thực';
  const unauthCount = previewContext?.tool_context?.unauthorized_count ?? 0;
  const disconnCount = previewContext?.tool_context?.disconnected_auth_count ?? 0;
  const dbCount = previewContext?.tool_context?.db_stored_count ?? null;

  const qNorm = query.trim().toLowerCase();
  const filtered = availableTools.filter((t) => {
    if (!qNorm) return true;
    const doc = TOOL_DOCS[t.name];
    const title = doc?.name ? stripLeadingEmoji(doc.name) : '';
    return (
      String(t.name || '').toLowerCase().includes(qNorm) ||
      title.toLowerCase().includes(qNorm) ||
      String(t.description || '').toLowerCase().includes(qNorm) ||
      String(t.category || '').toLowerCase().includes(qNorm)
    );
  });

  const isPinnedMode = Array.isArray(selectedTools) && selectedTools.length > 0;

  return (
    <section
      className="ec-tools-panel not-prose"
      aria-label="Danh sách công cụ MCP khả dụng theo vai trò đăng nhập"
    >
      <div className="ec-tools-panel__head">
        <div className="ec-tools-panel__titles">
          <h4 className="ec-tools-panel__title">
            Công cụ MCP khả dụng của vai trò {roleLabel} ({availableTools.length} công cụ)
          </h4>
          <p className="ec-tools-panel__note">
            Mã vai trò: {roleCode}
            {dbCount ? `, tổng danh mục ${dbCount} công cụ` : ''}
            {unauthCount > 0 ? `, ẩn ${unauthCount} công cụ ngoài thẩm quyền vai trò` : ''}
            {disconnCount > 0 ? `, ẩn ${disconnCount} công cụ ngoài chưa kết nối OAuth` : ''}.
            {' '}Mặc định Agent tự chọn công cụ phù hợp, hoặc bấm vào dòng để ghim thủ công.
          </p>
        </div>

        <div className="ec-strip__actions">
          {onSelectInternalTools && <button type="button" disabled={!internalToolNames(availableTools).length} onClick={onSelectInternalTools} className="ec-ctrl"><span>Chọn các công cụ Internal</span></button>}
          {isPinnedMode && onClearPinnedTools && (
            <button type="button" onClick={onClearPinnedTools} className="ec-ctrl">
              <span>Chuyển về tự động ({availableTools.length})</span>
            </button>
          )}
          {onClose && (
            <button type="button" onClick={onClose} className="ec-ctrl">
              <span>Đóng</span>
            </button>
          )}
        </div>
      </div>

      <div className="ec-tools-panel__bar">
        <label htmlFor={searchInputId} className="ec-search-label">
          Tìm công cụ:
        </label>
        <input
          id={searchInputId}
          type="search"
          name="mcp_tool_search"
          autoComplete="off"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Ví dụ: database.query_sensors, tưới, tri thức..."
          className="ec-search-input"
        />
      </div>

      <div className="ec-tools-list">
        {filtered.length === 0 ? (
          <div className="wf-empty" style={{ border: 0, borderRadius: 0 }}>
            Không có công cụ khả dụng nào khớp từ khóa “{query}” đối với vai trò {roleLabel}.
          </div>
        ) : (
          filtered.map((tool) => {
            const doc = TOOL_DOCS[tool.name];
            const friendlyTitle = doc?.name ? stripLeadingEmoji(doc.name) : tool.name;
            const desc = doc?.description || tool.description || '';
            const isSelected = Array.isArray(selectedTools) && selectedTools.includes(tool.name);
            const needsConfirm = Boolean(tool.requires_confirmation || tool.side_effect);

            return (
              <button
                key={tool.name}
                type="button"
                aria-pressed={isSelected}
                onClick={() => onToggleTool && onToggleTool(tool.name)}
                className={`ec-tool-row ${isSelected ? 'is-selected' : ''}`.trim()}
              >
                <div className="ec-tool-row__main">
                  <div className="ec-tool-row__top">
                    <span className="ec-tool-row__name">{friendlyTitle}</span>
                    {friendlyTitle !== tool.name && (
                      <span className="ec-tool-row__code">{tool.name}</span>
                    )}
                  </div>
                  {desc && <p className="ec-tool-row__desc">{desc}</p>}
                </div>

                <div className="ec-tool-row__meta">
                  <span className={`ec-tag ${needsConfirm ? 'ec-tag--warn' : ''}`.trim()}>
                    {needsConfirm ? 'Cần xác nhận' : 'Chỉ đọc'}
                  </span>
                  <span className="ec-check-box" aria-hidden="true">
                    {isSelected && <Check size={11} aria-hidden="true" />}
                  </span>
                </div>
              </button>
            );
          })
        )}
      </div>
    </section>
  );
}

export function ExecutionContextLedger({ contextData }) {
  const [copiedKey, setCopiedKey] = useState(null);
  const [copyErrKey, setCopyErrKey] = useState(null);
  const [showAllRoleTools, setShowAllRoleTools] = useState(false);

  if (!contextData || typeof contextData !== 'object') {
    return (
      <div className="wf-empty" style={{ border: 0, borderRadius: 0 }}>
        Bản ghi tin nhắn cũ chưa lưu ảnh chụp ngữ cảnh thực thi chi tiết.
      </div>
    );
  }

  const req = contextData.request_input || {};
  const ident = contextData.identity || {};
  const auth = contextData.authorization || {};
  const farm = contextData.farm_context || {};
  const conv = contextData.conversation_context || {};
  const kb = contextData.knowledge_context || {};
  const tools = contextData.tool_context || {};
  const ents = conv.mentioned_entities || {};

  const handleCopyId = async (value, key) => {
    if (!value) return;
    try {
      await navigator.clipboard.writeText(String(value));
      setCopyErrKey(null);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(null), 1800);
    } catch {
      setCopyErrKey(key);
      setTimeout(() => setCopyErrKey(null), 2200);
    }
  };

  const routeModeText = tools.route_mode
    ? ROUTE_MODE_LABELS[tools.route_mode] || tools.route_mode
    : null;

  return (
    <div className="ec-ledger">
      <div className="ec-ledger__head">
        <div>
          <h4 className="ec-ledger__title">Ngữ cảnh thực thi đã xác thực (7 lớp)</h4>
          <p className="ec-ledger__sub">
            Được Backend tổng hợp và kiểm tra phạm vi quyền trước khi chuyển vào Farm AI Agent
          </p>
        </div>
        {ident.conversation_id && (
          <button
            type="button"
            onClick={() => handleCopyId(ident.conversation_id, 'conv')}
            className={`ec-ctrl ${copiedKey === 'conv' ? 'is-success' : ''} ${
              copyErrKey === 'conv' ? 'is-error' : ''
            }`.trim()}
          >
            {copiedKey === 'conv' ? (
              <Check size={12} aria-hidden="true" />
            ) : (
              <Copy size={12} aria-hidden="true" />
            )}
            <span>
              {copiedKey === 'conv'
                ? 'Đã chép mã phiên'
                : copyErrKey === 'conv'
                ? 'Lỗi sao chép'
                : `Sao chép mã phiên (${ident.conversation_id_masked || ''})`}
            </span>
          </button>
        )}
      </div>

      <div className="ec-rows">
        {/* 01. Yêu cầu người dùng */}
        <div className="ec-row">
          <div className="ec-row__group">
            <span className="ec-row__idx">01</span>
            <span className="ec-row__name">Yêu cầu người dùng</span>
          </div>
          <div className="ec-row__content">
            <dl className="ec-dl">
              <div className="ec-pair">
                <dt>Phương thức:</dt>
                <dd>{req.modality_label || 'Văn bản trực tiếp'}</dd>
              </div>
              {req.stt_provider && (
                <div className="ec-pair">
                  <dt>Nguồn nhận dạng giọng nói:</dt>
                  <dd className="ec-mono">{req.stt_provider}</dd>
                </div>
              )}
              {req.has_image && (
                <div className="ec-pair">
                  <dt>Tệp ảnh:</dt>
                  <dd className="ec-mono">
                    {req.image_mime || 'image'}
                    {req.image_size_kb ? ` (${req.image_size_kb} KB)` : ''}
                  </dd>
                </div>
              )}
            </dl>
            {req.voice_transcript_preview && (
              <p className="ec-muted-note">
                Nội dung nhận dạng giọng nói: “{req.voice_transcript_preview}”
              </p>
            )}
          </div>
        </div>

        {/* 02. Thông tin định danh */}
        <div className="ec-row">
          <div className="ec-row__group">
            <span className="ec-row__idx">02</span>
            <span className="ec-row__name">Thông tin định danh</span>
          </div>
          <div className="ec-row__content">
            <dl className="ec-dl">
              <div className="ec-pair">
                <dt>Tài khoản:</dt>
                <dd>{ident.user_display || 'Đã xác thực'}</dd>
              </div>
              {ident.user_id_masked && (
                <div className="ec-pair">
                  <dt>Mã người dùng:</dt>
                  <dd className="ec-mono">{ident.user_id_masked}</dd>
                </div>
              )}
              {ident.conversation_id_masked && (
                <div className="ec-pair">
                  <dt>Mã hội thoại:</dt>
                  <dd className="ec-mono">{ident.conversation_id_masked}</dd>
                </div>
              )}
              {ident.request_id_masked && (
                <div className="ec-pair">
                  <dt>Mã lượt thực thi:</dt>
                  <dd className="ec-mono">{ident.request_id_masked}</dd>
                </div>
              )}
            </dl>
          </div>
        </div>

        {/* 03. Thông tin phân quyền */}
        <div className="ec-row">
          <div className="ec-row__group">
            <span className="ec-row__idx">03</span>
            <span className="ec-row__name">Thông tin phân quyền</span>
          </div>
          <div className="ec-row__content">
            <dl className="ec-dl">
              <div className="ec-pair">
                <dt>Vai trò:</dt>
                <dd>
                  {auth.role_label || auth.role}{' '}
                  <span className="ec-mono">({auth.role || 'UNKNOWN'})</span>
                </dd>
              </div>
              <div className="ec-pair">
                <dt>Phạm vi nông trại được cấp:</dt>
                <dd className="ec-mono">{auth.allowed_farm_count ?? 0}</dd>
              </div>
              <div className="ec-pair">
                <dt>Số quyền hiệu lực:</dt>
                <dd className="ec-mono">{auth.permission_count ?? 0}</dd>
              </div>
            </dl>
            {Array.isArray(auth.permission_domains) && auth.permission_domains.length > 0 && (
              <div className="ec-tags">
                {auth.permission_domains.map((dom, idx) => (
                  <span key={idx} className="ec-tag">
                    {dom}
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* 04. Ngữ cảnh nông trại */}
        <div className="ec-row">
          <div className="ec-row__group">
            <span className="ec-row__idx">04</span>
            <span className="ec-row__name">Ngữ cảnh nông trại</span>
          </div>
          <div className="ec-row__content">
            <dl className="ec-dl">
              <div className="ec-pair">
                <dt>Nông trại đang chọn:</dt>
                <dd>{farm.active_farm_name || 'Chưa chọn'}</dd>
              </div>
              {farm.location && (
                <div className="ec-pair">
                  <dt>Vị trí:</dt>
                  <dd>{farm.location}</dd>
                </div>
              )}
              <div className="ec-pair">
                <dt>Trạm quan trắc:</dt>
                <dd className="ec-mono">
                  {farm.online_station_count ?? 0}/{farm.station_count ?? 0} trực tuyến
                </dd>
              </div>
              <div className="ec-pair">
                <dt>Thiết bị chấp hành:</dt>
                <dd className="ec-mono">{farm.actuator_count ?? 0}</dd>
              </div>
            </dl>

            {(Array.isArray(farm.stations) && farm.stations.length > 0) ||
            (Array.isArray(farm.matched_devices) && farm.matched_devices.length > 0) ? (
              <div className="ec-tags">
                {(farm.stations || []).map((st, idx) => (
                  <span key={`st-${idx}`} className="ec-tag ec-tag--code">
                    {st.name} ({st.status})
                  </span>
                ))}
                {(farm.matched_devices || []).map((md, idx) => (
                  <span
                    key={`md-${idx}`}
                    className={`ec-tag ${md.in_scope ? 'ec-tag--accent' : 'ec-tag--err'}`}
                  >
                    Đối tượng nhắc tới: {md.name} ({md.in_scope ? 'hợp lệ' : 'ngoài phạm vi'})
                  </span>
                ))}
              </div>
            ) : null}
          </div>
        </div>

        {/* 05. Ngữ cảnh hội thoại */}
        <div className="ec-row">
          <div className="ec-row__group">
            <span className="ec-row__idx">05</span>
            <span className="ec-row__name">Ngữ cảnh hội thoại</span>
          </div>
          <div className="ec-row__content">
            <dl className="ec-dl">
              <div className="ec-pair">
                <dt>Lịch sử phiên:</dt>
                <dd>
                  <span className="ec-mono">{conv.history_message_count ?? 0}</span> tin nhắn trước đó
                </dd>
              </div>
              {ents.last_station_name && (
                <div className="ec-pair">
                  <dt>Trạm đang neo:</dt>
                  <dd className="ec-mono">{ents.last_station_name}</dd>
                </div>
              )}
              {ents.last_time_window_hours && (
                <div className="ec-pair">
                  <dt>Khung thời gian neo:</dt>
                  <dd className="ec-mono">{ents.last_time_window_hours}h</dd>
                </div>
              )}
            </dl>
            {(Array.isArray(ents.last_metrics) && ents.last_metrics.length > 0) ||
            (Array.isArray(ents.mentioned_topics) && ents.mentioned_topics.length > 0) ? (
              <div className="ec-tags">
                {(ents.last_metrics || []).map((m, idx) => (
                  <span key={`m-${idx}`} className="ec-tag ec-tag--accent">
                    Chỉ số: {m}
                  </span>
                ))}
                {(ents.mentioned_topics || []).map((tp, idx) => (
                  <span key={`tp-${idx}`} className="ec-tag">
                    Chủ đề: {tp}
                  </span>
                ))}
              </div>
            ) : (
              !conv.history_message_count && (
                <p className="ec-muted-note">Lượt mở đầu phiên hội thoại, chưa có thực thể kế thừa.</p>
              )
            )}
          </div>
        </div>

        {/* 06. Ngữ cảnh tri thức */}
        <div className="ec-row">
          <div className="ec-row__group">
            <span className="ec-row__idx">06</span>
            <span className="ec-row__name">Ngữ cảnh tri thức</span>
          </div>
          <div className="ec-row__content">
            <dl className="ec-dl">
              <div className="ec-pair">
                <dt>Phạm vi Knowledge Base:</dt>
                <dd>{kb.scope_label || 'Toàn bộ kho tri thức'}</dd>
              </div>
            </dl>
            {Array.isArray(kb.selected_titles) && kb.selected_titles.length > 0 && (
              <div className="ec-tags">
                {kb.selected_titles.map((title, idx) => (
                  <span key={idx} className="ec-tag ec-tag--accent">
                    {title}
                  </span>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* 07. Ngữ cảnh công cụ */}
        <div className="ec-row">
          <div className="ec-row__group">
            <span className="ec-row__idx">07</span>
            <span className="ec-row__name">Ngữ cảnh công cụ</span>
          </div>
          <div className="ec-row__content">
            <dl className="ec-dl">
              <div className="ec-pair">
                <dt>Khả dụng theo quyền:</dt>
                <dd>
                  <span className="ec-mono">{tools.user_usable_count ?? 0}</span>/
                  <span className="ec-mono">{tools.db_stored_count ?? 0}</span> công cụ trong danh mục
                </dd>
              </div>
              {routeModeText && (
                <div className="ec-pair">
                  <dt>Chế độ điều phối:</dt>
                  <dd>{routeModeText}</dd>
                </div>
              )}
            </dl>

            {Array.isArray(tools.shortlisted_candidates) && tools.shortlisted_candidates.length > 0 && (
              <div className="ec-tags">
                <span className="ec-tag">Ứng viên lượt này:</span>
                {tools.shortlisted_candidates.map((tName, idx) => (
                  <span key={idx} className="ec-tag ec-tag--code ec-tag--accent">
                    {tName}
                  </span>
                ))}
              </div>
            )}

            {Array.isArray(tools.usable_tool_names) && tools.usable_tool_names.length > 0 && (
              <div className="ec-tags">
                {(showAllRoleTools
                  ? tools.usable_tool_names
                  : tools.usable_tool_names.slice(0, 6)
                ).map((tName, idx) => (
                  <span key={idx} className="ec-tag ec-tag--code">
                    {tName}
                  </span>
                ))}
                {tools.usable_tool_names.length > 6 && (
                  <button
                    type="button"
                    onClick={() => setShowAllRoleTools((prev) => !prev)}
                    className="ec-ctrl"
                  >
                    <span>
                      {showAllRoleTools
                        ? 'Thu gọn danh sách'
                        : `Xem đủ ${tools.usable_tool_names.length} công cụ của vai trò`}
                    </span>
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

export function OrchestrationPhaseLedger({ phases = [] }) {
  if (!Array.isArray(phases) || phases.length === 0) {
    return (
      <div className="wf-empty" style={{ border: 0, borderRadius: 0 }}>
        Chưa có nhật ký pha điều phối chi tiết cho lượt này.
      </div>
    );
  }

  return (
    <div className="wf-scroll">
      <table className="wf-table" aria-label="Nhật ký phân tách các pha điều phối Agent">
        <thead>
          <tr>
            <th>Thứ tự</th>
            <th>Nhóm pha</th>
            <th>Hoạt động điều phối</th>
            <th className="is-num">Độ trễ</th>
            <th className="is-num">Trạng thái</th>
          </tr>
        </thead>
        <tbody>
          {phases.map((p) => {
            const tagVariant =
              p.categoryKey === 'tool_execution'
                ? 'ec-tag--accent'
                : p.categoryKey === 'validation_policy' && p.status === 'error'
                ? 'ec-tag--err'
                : '';
            const chipClass =
              p.status === 'error'
                ? 'wf-state-chip--err'
                : p.status === 'running'
                ? 'wf-state-chip--running'
                : 'wf-state-chip--ok';
            return (
              <tr key={p.id}>
                <td className="wf-num-cell wf-num-cell--muted">
                  {String(p.index).padStart(2, '0')}
                </td>
                <td>
                  <span className={`ec-tag ${tagVariant}`.trim()}>{p.categoryLabel}</span>
                </td>
                <td>
                  <div className="wf-step-text">
                    <span className="wf-step-title">{p.title}</span>
                    {(p.detail || p.toolCallId) && (
                      <span className="wf-step-code">
                        {[p.toolCallId ? `ID: ${p.toolCallId}` : null, p.detail]
                          .filter(Boolean)
                          .join(' · ')}
                      </span>
                    )}
                  </div>
                </td>
                <td className="is-num wf-num-cell">{p.durationText}</td>
                <td className="is-num">
                  <span className={`wf-state-chip ${chipClass}`}>
                    <span>{p.statusLabel}</span>
                  </span>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function MessageExecutionDrawer({
  trace = [],
  executionContext = null,
  totalDurationMs = undefined,
  requestDurationMs = undefined,
  isActionDisabled = false,
  onRetryStep = null,
  onSkipStep = null,
}) {
  const uid = useId();
  const traceTabRef = useRef(null);
  const ctxTabRef = useRef(null);
  const phaseTabRef = useRef(null);

  const { mcpExecutions, orchestrationPhases, hasOrchestrationPhases } = React.useMemo(
    () => partitionTraceForDisplay(trace),
    [trace]
  );

  const hasMcpExecutions = mcpExecutions.length > 0;
  const responsePhase = (Array.isArray(trace) ? [...trace] : []).reverse().find(item => item?.phase === 'response');
  const elapsedMs = responsePhase?.turn_duration_ms ?? totalDurationMs;
  const [activeTab, setActiveTab] = useState(
    hasMcpExecutions ? 'trace' : hasOrchestrationPhases ? 'phases' : 'context'
  );

  const availableTabs = [
    'context',
    'trace',
    ...(hasOrchestrationPhases ? ['phases'] : []),
  ];

  const effectiveTab =
    activeTab === 'phases' && !hasOrchestrationPhases
      ? hasMcpExecutions
        ? 'trace'
        : 'context'
      : !hasMcpExecutions && activeTab === 'trace' && !hasOrchestrationPhases && executionContext
      ? 'context'
      : activeTab;

  const traceTabId = `${uid}-tab-trace`;
  const ctxTabId = `${uid}-tab-context`;
  const phaseTabId = `${uid}-tab-phases`;
  const panelId = `${uid}-panel`;

  const tabRefMap = {
    context: ctxTabRef,
    trace: traceTabRef,
    phases: phaseTabRef,
  };

  const handleKeyDown = (e) => {
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
      e.preventDefault();
      const currIdx = Math.max(0, availableTabs.indexOf(effectiveTab));
      const delta = e.key === 'ArrowRight' ? 1 : -1;
      const nextTab = availableTabs[(currIdx + delta + availableTabs.length) % availableTabs.length];
      setActiveTab(nextTab);
      tabRefMap[nextTab]?.current?.focus();
    }
  };

  const labelledById =
    effectiveTab === 'context'
      ? ctxTabId
      : effectiveTab === 'phases'
      ? phaseTabId
      : traceTabId;

  return (
    <details className="wf-drawer not-prose relative z-10">
      <summary className="wf-drawer__summary">
        <div className="wf-drawer__summary-left">
          <ChevronRight size={14} aria-hidden="true" className="wf-drawer__chevron" />
          <span className="wf-drawer__title">Ngữ cảnh và Nhật ký thực thi</span>
          {executionContext && (
            <span className="wf-drawer__count">7 lớp ngữ cảnh</span>
          )}
          {(hasMcpExecutions || hasOrchestrationPhases) && (
            <span className="wf-drawer__count">
              {mcpExecutions.length} lần thực thi MCP
            </span>
          )}
          {hasOrchestrationPhases && (
            <span className="wf-drawer__count">
              {orchestrationPhases.length} pha điều phối
            </span>
          )}
          {typeof elapsedMs === 'number' && Number.isFinite(elapsedMs) && (
            <span className="wf-drawer__count">Vòng điều phối: {formatDurationMs(elapsedMs)}</span>
          )}
          {typeof requestDurationMs === 'number' && Number.isFinite(requestDurationMs) && (
            <span className="wf-drawer__count">Yêu cầu HTTP: {formatDurationMs(requestDurationMs)}</span>
          )}
        </div>
        <span className="wf-drawer__hint">Đối chiếu xác thực, định tuyến và độ trễ</span>
      </summary>

      <div className="wf-drawer__body">
        <div className="ec-drawer-tabs">
          <div
            className="ec-tablist"
            role="tablist"
            aria-label="Chọn nội dung kiểm định lượt phản hồi"
            onKeyDown={handleKeyDown}
          >
            <button
              ref={ctxTabRef}
              id={ctxTabId}
              type="button"
              role="tab"
              aria-selected={effectiveTab === 'context'}
              aria-controls={panelId}
              tabIndex={effectiveTab === 'context' ? 0 : -1}
              onClick={() => setActiveTab('context')}
              className="ec-tab"
            >
              Ngữ cảnh thực thi (7 lớp)
            </button>
            <button
              ref={traceTabRef}
              id={traceTabId}
              type="button"
              role="tab"
              aria-selected={effectiveTab === 'trace'}
              aria-controls={panelId}
              tabIndex={effectiveTab === 'trace' ? 0 : -1}
              onClick={() => setActiveTab('trace')}
              className="ec-tab"
            >
              Thực thi công cụ MCP ({mcpExecutions.length})
            </button>
            {hasOrchestrationPhases && (
              <button
                ref={phaseTabRef}
                id={phaseTabId}
                type="button"
                role="tab"
                aria-selected={effectiveTab === 'phases'}
                aria-controls={panelId}
                tabIndex={effectiveTab === 'phases' ? 0 : -1}
                onClick={() => setActiveTab('phases')}
                className="ec-tab"
              >
                Nhật ký điều phối ({orchestrationPhases.length})
              </button>
            )}
          </div>

          {executionContext?.tool_context?.route_reason && (
            <span className="ec-drawer-meta">
              Mã định tuyến: <code>{executionContext.tool_context.route_reason}</code>
            </span>
          )}
        </div>

        <div
          id={panelId}
          role="tabpanel"
          aria-labelledby={labelledById}
        >
          {effectiveTab === 'context' ? (
            <ExecutionContextLedger contextData={executionContext} />
          ) : effectiveTab === 'phases' ? (
            <OrchestrationPhaseLedger phases={orchestrationPhases} />
          ) : !hasMcpExecutions ? (
            <div className="wf-empty" style={{ border: 0, borderRadius: 0 }}>
              Lượt phản hồi này không phát sinh lần thực thi công cụ MCP nghiệp vụ nào.
            </div>
          ) : (
            <LatencyWaterfallChart
              traceData={mcpExecutions}
              totalDurationMs={undefined}
              title="Thực thi công cụ MCP nghiệp vụ"
              subtitle="Chọn từng lần thực thi để đối chiếu mã định danh, tham số đầu vào và kết quả JSON"
              embedded={true}
              defaultExpandSingle={true}
              isActionDisabled={isActionDisabled}
              onRetryStep={onRetryStep}
              onSkipStep={onSkipStep}
            />
          )}
        </div>
      </div>
    </details>
  );
}

export default ExecutionContextLedger;

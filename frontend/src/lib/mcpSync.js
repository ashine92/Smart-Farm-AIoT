export const MCP_TOOLS_CHANGED = 'mcp-tools-changed';

export function notifyMcpToolsChanged() {
  window.dispatchEvent(new Event(MCP_TOOLS_CHANGED));
  localStorage.setItem(MCP_TOOLS_CHANGED, String(Date.now()));
}

export async function loadAllMcpTools(api) {
  const tools = [];
  let page = 1;
  let totalPages = 1;
  do {
    const response = await api.get(`/mcp/tools?page=${page}&page_size=100`);
    const data = response.data || response;
    tools.push(...(data.items || (Array.isArray(data) ? data : [])));
    totalPages = data.total_pages || Math.ceil((data.total || tools.length) / 100);
    page++;
  } while (page <= totalPages);
  return tools;
}

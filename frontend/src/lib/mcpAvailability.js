// Availability comes from the server's per-user catalog, including connection,
// permissions and tool/server enablement. A stored registry row is not availability.
export function isMcpToolAvailable(tool) {
  return tool.enabled !== false && tool.agent_available === true;
}

export function mcpToolStats(tools) {
  return { registered: tools.length, available: tools.filter(isMcpToolAvailable).length };
}

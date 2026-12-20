import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mcpToolStats, isMcpToolAvailable } from '../src/lib/mcpAvailability.js';

test('disconnect reduces availability while keeping registered tools for management', () => {
  const tools = [
    { name: 'farm.read', enabled: true, agent_available: true },
    { name: 'notion.search', enabled: true, agent_available: true },
    { name: 'gdrive.search', enabled: true, agent_available: true },
    { name: 'external.read', enabled: true, agent_available: true },
  ];
  assert.deepEqual(mcpToolStats(tools), { registered: 4, available: 4 });
  for (const tool of tools.slice(1)) {
    tool.agent_available = false;
    tool.availability_status = 'DISCONNECTED_AUTH';
    assert.equal(mcpToolStats(tools).available, tools.filter(t => t.agent_available).length);
  }
  assert.deepEqual(mcpToolStats(tools), { registered: 4, available: 1 });
  tools[1].agent_available = true;
  assert.equal(mcpToolStats(tools).available, 2, 'reconnection restores availability');
});

test('disabled, unauthorized, internal-only and unverified tools are excluded', () => {
  for (const tool of [
    { enabled: false, agent_available: true },
    { enabled: true, agent_available: false },
    { enabled: true },
    { enabled: true, agent_available: 'true' },
  ]) assert.equal(isMcpToolAvailable(tool), false);
  assert.deepEqual(mcpToolStats([]), { registered: 0, available: 0 });
});

// UI selects a server-owned firmware profile, never a free RPC method/payload.
export function deviceMetadataForSave(existing, fields, profile = 'keep') {
  const metadata = { ...(existing || {}), ...fields };
  if (profile === 'stm32_pump_boolean_v1') metadata.pump_control = { profile };
  if (profile === 'none') metadata.pump_control = null;
  return metadata;
}

export function deviceControlProfile(metadata) {
  return metadata?.pump_control?.profile === 'stm32_pump_boolean_v1' ? 'stm32_pump_boolean_v1' : 'keep';
}

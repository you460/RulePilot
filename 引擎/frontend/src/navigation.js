export function routeFor(kind, id) {
  if (!['audit', 'run'].includes(kind) || typeof id !== 'string' || !id.trim() ||
      id.length > 256 || /[\u0000-\u001f\u007f/\\]/.test(id)) throw new Error('ID 格式无效');
  return '#/' + (kind === 'audit' ? 'audits/' : 'runs/') + encodeURIComponent(id);
}


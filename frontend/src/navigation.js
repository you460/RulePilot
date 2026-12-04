export function routeFor(kind, id) {
  if (!['audit', 'run'].includes(kind) || typeof id !== 'string' || !id.trim() ||
      id.length > 256 || /[\u0000-\u001f\u007f/\\]/.test(id)) throw new Error('ID 格式无效');
  return '#/' + (kind === 'audit' ? 'audits/' : 'runs/') + encodeURIComponent(id);
}

export function parseHash(hash) {
  if (['', '#', '#/', '#/audits'].includes(hash)) return { page: 'home' };
  if (hash === '#/audits/new') return { page: 'new' };
  const match = /^#\/(audits|runs)\/([^/]+)$/.exec(hash);
  if (match) {
    try {
      const id = decodeURIComponent(match[2]);
      routeFor(match[1] === 'audits' ? 'audit' : 'run', id);
      return { page: match[1] === 'audits' ? 'audit' : 'run', id };
    } catch { /* malformed URL, never guess an ID */ }
  }
  return { page: 'not-found' };
}

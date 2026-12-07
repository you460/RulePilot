export function routeFor(kind, id) {
  if (!['audit', 'run'].includes(kind) || typeof id !== 'string' || !id.trim() ||
      id.length > 256 || /[\u0000-\u001f\u007f/\\]/.test(id)) throw new Error('ID 格式无效');
  return '#/' + (kind === 'audit' ? 'audits/' : 'runs/') + encodeURIComponent(id);
}

export function parseHash(hash) {
  if (['', '#', '#/', '#/audits'].includes(hash)) return { page: 'home' };
  if (hash === '#/audits/new') return { page: 'new' };
  if (hash === '#/image-review') return { page: 'imageReview' };
  if (hash === '#/compare') return { page: 'compare' };
  if (hash === '#/plugins') return { page: 'plugins' };
  const batch = /^#\/plugins\/([a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12})$/i.exec(hash);
  if (batch) return { page:'plugins', id:batch[1] };
  if (hash === '#/build') return { page: 'build' };
  if (hash === '#/releases') return { page: 'releases' };
  if (hash === '#/batches') return { page: 'batches' };
  const buildBatch = /^#\/batches\/([a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12})$/i.exec(hash);
  if (buildBatch) return { page: 'batches', id: buildBatch[1] };
  if (hash === '#/rules') return { page: 'rules' };
  if (hash === '#/evidence') return { page: 'evidence' };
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

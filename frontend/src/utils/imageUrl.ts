/**
 * Resolves any local filesystem path or partial URL into a fully accessible web static URL.
 */
export const resolveImageUrl = (url?: string | null): string => {
  if (!url) return '';
  if (url.startsWith('http://') || url.startsWith('https://')) return url;
  if (url.startsWith('data:') || url.startsWith('blob:')) return url;
  
  const norm = url.replace(/\\/g, '/');
  
  for (const prefix of ['/outputs/', '/storage/', '/sample_inputs/']) {
    const idx = norm.indexOf(prefix);
    if (idx !== -1) return norm.substring(idx);
    if (norm.startsWith(prefix.substring(1))) return '/' + norm;
  }
  
  // If it's already a root-relative path starting with /
  if (norm.startsWith('/')) return norm;

  const fname = norm.split('/').pop();
  return `/storage/crops/${fname}`;
};

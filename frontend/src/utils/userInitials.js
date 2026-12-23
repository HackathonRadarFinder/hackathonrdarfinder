export function userInitials(name) {
  if (typeof name !== 'string') return 'U';

  const parts = name.trim().split(/\s+/u).filter(Boolean);
  if (parts.length === 0) return 'U';

  const initials = parts.length === 1
    ? [...parts[0]][0]
    : [...parts[0]][0] + [...parts[parts.length - 1]][0];

  return initials.toLocaleUpperCase();
}

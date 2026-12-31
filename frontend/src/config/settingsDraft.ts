/** Rascunho da tela de Configurações: distingue o que o usuário editou do que mudou fora dela. */

type Dict = Record<string, any>;

const isDict = (v: unknown): v is Dict => typeof v === 'object' && v !== null && !Array.isArray(v);
const same = (a: unknown, b: unknown): boolean => JSON.stringify(a) === JSON.stringify(b);

/** Traz o valor atual do app para tudo o que não foi editado desde `base`. */
export function refreshDraft(draft: any, base: any, server: any): any {
  if (isDict(draft) && isDict(base) && isDict(server)) {
    const next: Dict = {};
    for (const key of new Set([...Object.keys(server), ...Object.keys(draft)])) {
      next[key] = refreshDraft(draft[key], base[key], server[key]);
    }
    return next;
  }
  return same(draft, base) ? server : draft;
}

/** Só os campos de `payload` que diferem de `base`; seção sem mudança fica de fora. */
export function onlyChanges(payload: Dict, base: Dict): Dict {
  const changes: Dict = {};
  for (const [key, value] of Object.entries(payload)) {
    const before = base[key];
    if (isDict(value) && isDict(before)) {
      const inner = onlyChanges(value, before);
      if (Object.keys(inner).length > 0) changes[key] = inner;
    } else if (!same(value, before)) {
      changes[key] = value;
    }
  }
  return changes;
}

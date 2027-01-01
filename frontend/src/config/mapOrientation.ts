/**
 * overlays/mapa-mesma-orientacao: a orientação do mapa da pista nas telas React.
 * Espelha `MAP_FLIP_Y` e `map_y` de `src/telemetry/track_map.py`; um teste cobra os dois iguais.
 * Falso: o ponto que chega do app já está em coordenada de tela (y para baixo) e é desenhado como está.
 */
export const MAP_FLIP_Y = false;

/** Y de desenho de um ponto do mapa dentro da faixa [lo, hi] (a caixa do traçado ou 0..1). */
export function mapY(y: number, lo = 0, hi = 1, flip: boolean = MAP_FLIP_Y): number {
  return flip ? lo + hi - y : y;
}

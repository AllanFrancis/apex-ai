/** interface/atalhos-na-ajuda: os atalhos que existem e onde cada um vale. Os de teclado são tratados em `App.tsx`. */

export type ShortcutScope = 'window' | 'anywhere';

/** Onde o atalho vale, com o nome do jogo ativo. */
export function shortcutScopeLabel(scope: ShortcutScope, game: string): string {
  return scope === 'window' ? 'Só com a janela do Apex AI em foco' : `Vale também com o ${game} em foco`;
}

export interface Shortcut {
  keys: string;
  does: string;
  scope: ShortcutScope;
}

export const SHORTCUTS: Shortcut[] = [
  { keys: 'F1', does: 'Abre a Ajuda.', scope: 'window' },
  {
    keys: 'Esc',
    does: 'Fecha o que estiver aberto por cima: avisos e guias, menu de vozes, painel de aparência do All-in-One, Modo Foco e All-in-One.',
    scope: 'window',
  },
  { keys: 'Tab / Shift+Tab', does: 'Anda pelos botões e campos; o item em foco ganha um contorno.', scope: 'window' },
  { keys: 'Enter / Espaço', does: 'Aciona o botão ou a chave em foco.', scope: 'window' },
  { keys: '← → Home End', does: 'Troca de aba nas Configurações, com o foco numa aba.', scope: 'window' },
  {
    keys: 'Push-to-Talk',
    does: 'Segure o botão do volante ou a tecla gravada em Configurações > Voz e microfone e fale com o engenheiro.',
    scope: 'anywhere',
  },
];

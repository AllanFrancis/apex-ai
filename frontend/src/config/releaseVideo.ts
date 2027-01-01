export const RELEASE_VIDEO = {
  badge: 'NOVO VÍDEO · APEX AI v2',
  title: 'Apex AI v2 — Tudo o que mudou no novo Engenheiro de Corrida',
  subtitle: 'Assista antes de começar para aproveitar todas as novidades da nova versão.',
  description:
    'Confira o novo visual em React, Painel All-in-One para monitor superior com temas, IA Multi-Provedor (Groq/Gemini/Ollama), Barge-In e comando Reverter, Companion Dash no celular com PIN, Modo Foco IA, overlay Legenda do Rádio e suporte nativo a botões do volante no Push-to-Talk.',
  channelUrl: 'https://www.youtube.com/@PerviousEight47',
  /**
   * Cole aqui o ID de 11 caracteres do vídeo do YouTube quando publicar
   * (ex.: para https://www.youtube.com/watch?v=dQw4w9WgXcQ use "dQw4w9WgXcQ").
   * Enquanto estiver vazio, o diálogo exibe o banner oficial com botão para o canal.
   */
  videoId: 'sSg35rJB_LM',
  get youtubeUrl(): string {
    return this.videoId.trim()
      ? `https://www.youtube.com/watch?v=${this.videoId.trim()}`
      : this.channelUrl;
  },
  get embedUrl(): string {
    return this.videoId.trim()
      ? `https://www.youtube-nocookie.com/embed/${this.videoId.trim()}?rel=0`
      : '';
  },
};

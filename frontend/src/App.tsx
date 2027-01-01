import { useCallback, useEffect, useRef, useState } from 'react';
import { DiscordWelcomeModal } from './components/DiscordWelcomeModal';
import { FirstRunWizard } from './components/FirstRunWizard';
import { ReleaseVideoModal } from './components/ReleaseVideoModal';
import { Sidebar } from './components/Sidebar';
import { TopBar } from './components/TopBar';
import { CrashNotice } from './components/CrashNotice';
import { UpdateModal } from './components/UpdateModal';
import { VoiceOrbDock } from './components/VoiceOrbDock';
import { WhatsNewTourModal } from './components/WhatsNewTourModal';
import { useApexBridge } from './hooks/useApexBridge';
import {
  NO_ANSWER_ERROR,
  appOwnsRootFontScale,
  escapeWelcomeAction,
  nextWelcomeStep,
  patchOutcome,
} from './config/uiGuards';
import type { TabId, ThemeMode, VoiceOption } from './types/telemetry';
import { AllInOneDashboardView } from './views/AllInOneDashboardView';
import { CompanionDashView } from './views/CompanionDashView';
import { CreditsView } from './views/CreditsView';
import { DiscordView } from './views/DiscordView';
import { FocusModeView } from './views/FocusModeView';
import { GridMapView } from './views/GridMapView';
import { HelpView } from './views/HelpView';
import { OverlaysObsView } from './views/OverlaysObsView';
import { PitWallView } from './views/PitWallView';
import { SettingsScreen } from './views/SettingsScreen';
import { SaveFailureBanner } from './components/SaveFailureBanner';
import { StaleDataBanner } from './components/StaleDataBanner';
import { VoiceAnnouncer } from './components/VoiceStatus';
import { TelemetryView } from './views/TelemetryView';

function detectStandaloneRoute(): 'app' | 'dash' | 'focus' | 'allinone' {
  const path = (window.location.pathname || '/').toLowerCase();
  if (path.startsWith('/dash')) return 'dash';
  if (path.startsWith('/focus')) return 'focus';
  if (path.startsWith('/allinone')) return 'allinone';
  return 'app';
}

export function App() {
  const [route, setRoute] = useState<'app' | 'dash' | 'focus' | 'allinone'>(detectStandaloneRoute);
  const [focusModeDesktop, setFocusModeDesktop] = useState(false);
  const [allInOneDesktop, setAllInOneDesktop] = useState(false);
  const [activeTab, setActiveTab] = useState<TabId>('pitwall');
  const [navSubView, setNavSubView] = useState<string | null>(null);
  const [navSeq, setNavSeq] = useState(0);
  const lastUiNavSeqRef = useRef<number>(0);

  const [theme, setTheme] = useState<ThemeMode>('dark');
  const [fontScale, setFontScale] = useState<number>(100);
  const [themeSynced, setThemeSynced] = useState(false);
  const [updateOpen, setUpdateOpen] = useState(false);
  const [videoOpen, setVideoOpen] = useState(false);
  const [tourOpen, setTourOpen] = useState(false);
  const [discordOpen, setDiscordOpen] = useState(false);
  const [wizardOpen, setWizardOpen] = useState(false);
  const welcomeCheckedRef = useRef(false);
  const escapeWelcomeRef = useRef<() => void>(() => {});

  const [voices, setVoices] = useState<VoiceOption[]>([]);
  const [selectingVoiceId, setSelectingVoiceId] = useState<string | null>(null);
  const [voiceError, setVoiceError] = useState('');

  const {
    state,
    wsConnected,
    lastDataAt,
    subscribeFast,
    sendCommand,
    sendPitAction,
    toggleMic,
    patchSettings,
    saveFailure,
    retrySave,
    dismissSaveFailure,
  } =
    useApexBridge();

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    document.documentElement.dataset.mobileRoute = route === 'app' ? '0' : '1';
  }, [route]);

  // No All-in-One vale a escala dele: este efeito roda depois do efeito do filho e passaria por cima
  const ownsFontScale = appOwnsRootFontScale(route, allInOneDesktop);
  useEffect(() => {
    if (!ownsFontScale) return;
    document.documentElement.style.setProperty('--font-scale', String(fontScale / 100));
  }, [fontScale, ownsFontScale]);

  useEffect(() => {
    const onPop = () => setRoute(detectStandaloneRoute());
    window.addEventListener('popstate', onPop);
    return () => window.removeEventListener('popstate', onPop);
  }, []);

  const navigateStandalone = useCallback((next: 'dash' | 'focus') => {
    const targetPath = next === 'dash' ? '/dash' : '/focus';
    if (window.location.pathname !== targetPath) {
      window.history.pushState({}, '', targetPath);
    }
    setRoute(next);
  }, []);

  useEffect(() => {
    if (route !== 'app') return;
    fetch('/api/voices')
      .then((r) => r.json())
      .then((d) => setVoices(d.voices ?? []))
      .catch(() => {});
  }, [route]);

  useEffect(() => {
    if (!state || themeSynced) return;
    const saved = state.ui?.theme;
    if (saved === 'light' || saved === 'dark') {
      setTheme(saved);
    }
    const savedScale = Number(state.ui?.font_scale);
    if (Number.isFinite(savedScale) && savedScale >= 85 && savedScale <= 135) {
      setFontScale(Math.round(savedScale));
    }
    setThemeSynced(true);
  }, [state, themeSynced]);

  useEffect(() => {
    const nav = state?.ui_nav;
    if (!nav || !nav.seq || nav.seq === lastUiNavSeqRef.current) return;
    lastUiNavSeqRef.current = nav.seq;
    if (nav.tab === 'allinone') {
      setFocusModeDesktop(false);
      setAllInOneDesktop(true);
      setNavSeq(nav.seq);
      return;
    }
    setFocusModeDesktop(false);
    setAllInOneDesktop(false);
    setActiveTab(nav.tab);
    setNavSubView(nav.sub_view ?? null);
    setNavSeq(nav.seq);
  }, [state?.ui_nav]);

  useEffect(() => {
    if (!state || welcomeCheckedRef.current || route !== 'app') return;
    welcomeCheckedRef.current = true;
    const first = nextWelcomeStep('start', state.ui);
    if (first === 'wizard') {
      window.setTimeout(() => setWizardOpen(true), 320);
    } else if (first === 'video') {
      window.setTimeout(() => setVideoOpen(true), 320);
    } else if (first === 'tour') {
      window.setTimeout(() => setTourOpen(true), 350);
    } else if (first === 'discord') {
      window.setTimeout(() => setDiscordOpen(true), 450);
    }
  }, [state, route]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'F1') {
        e.preventDefault();
        setFocusModeDesktop(false);
        // interface/atalhos-na-ajuda: a Ajuda não abre escondida atrás do All-in-One
        setAllInOneDesktop(false);
        setActiveTab('help');
      } else if (e.key === 'Escape') {
        setUpdateOpen(false);
        escapeWelcomeRef.current();
        setDiscordOpen(false);
        setFocusModeDesktop(false);
        setAllInOneDesktop(false);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const handleSetTheme = useCallback(
    (next: ThemeMode) => {
      setTheme(next);
      patchSettings({ ui: { theme: next }, _silent: true });
    },
    [patchSettings]
  );

  const handleChangeFontScale = useCallback(
    (next: number) => {
      const clamped = Math.max(85, Math.min(135, Math.round(next)));
      setFontScale(clamped);
      patchSettings({ ui: { font_scale: clamped }, _silent: true });
    },
    [patchSettings]
  );

  const handleToggleTheme = useCallback(() => {
    handleSetTheme(theme === 'dark' ? 'light' : 'dark');
  }, [theme, handleSetTheme]);

  // Link que o app não abriu: o aviso guarda o endereço para tentar de novo
  const [linkFailure, setLinkFailure] = useState<{ message: string; url: string } | null>(null);

  const handleOpenUrl = useCallback(async (url: string) => {
    let outcome: Record<string, any>;
    try {
      const res = await fetch('/api/open-url', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url }),
      });
      outcome = patchOutcome(res.ok, await res.json().catch(() => null));
    } catch {
      outcome = { ok: false, error: NO_ANSWER_ERROR };
    }
    setLinkFailure(outcome.ok === false ? { message: String(outcome.error), url } : null);
  }, []);

  const handleVideoWatched = useCallback(() => {
    setVideoOpen(false);
    patchSettings({ ui: { v2_video_watched: true }, _silent: true });
    const next = nextWelcomeStep('video', state?.ui);
    if (next === 'tour') {
      window.setTimeout(() => setTourOpen(true), 220);
    } else if (next === 'discord') {
      window.setTimeout(() => setDiscordOpen(true), 250);
    }
  }, [patchSettings, state?.ui?.v2_tour_completed, state?.ui?.show_discord_card]);

  const handleFinishTour = useCallback(() => {
    setTourOpen(false);
    patchSettings({ ui: { v2_tour_completed: true }, _silent: true });
    if (nextWelcomeStep('tour', state?.ui) === 'discord') {
      window.setTimeout(() => setDiscordOpen(true), 250);
    }
  }, [patchSettings, state?.ui?.show_discord_card]);

  // Pular, Esc e Concluir: o assistente fica marcado como visto e não chama outro modal nesta abertura
  const handleCloseWizard = useCallback(() => {
    setWizardOpen(false);
    patchSettings({ ui: { first_run_wizard_seen: true }, _silent: true });
  }, [patchSettings]);

  // Esc fecha o assistente, o vídeo ou o tour pelo mesmo caminho do botão: marca como visto e chama o próximo
  escapeWelcomeRef.current = () => {
    const closing = escapeWelcomeAction(videoOpen, tourOpen, wizardOpen);
    if (closing === 'wizard') handleCloseWizard();
    else if (closing === 'video') handleVideoWatched();
    else if (closing === 'tour') handleFinishTour();
  };

  const handleCloseDiscord = useCallback(
    (dontShowAgain: boolean) => {
      setDiscordOpen(false);
      if (dontShowAgain) {
        patchSettings({ ui: { show_discord_card: false }, _silent: true });
      }
    },
    [patchSettings]
  );

  // A espera entre os passos do arrasto fica no slider (useHeldSlider), que precisa saber quando o envio terminou
  const handleVolumeChange = useCallback(
    (pct: number) => patchSettings({ audio: { volume: pct }, _silent: true }),
    [patchSettings]
  );

  /** `true` só quando o app confirmou a troca; a tela que pediu decide o que mostrar na recusa. */
  const handleSelectVoice = useCallback(async (voiceId: string): Promise<boolean> => {
    setVoiceError('');
    setSelectingVoiceId(voiceId);
    try {
      const res = await fetch('/api/voices/select', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ voice_id: voiceId, preview: true }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok || !data || data.ok === false) {
        setVoiceError(data?.error || 'Falha ao trocar voz.');
        window.setTimeout(() => setVoiceError(''), 4000);
        return false;
      }
      if (Array.isArray(data.voices)) {
        setVoices(data.voices);
      }
      return true;
    } catch {
      setVoiceError('Falha ao baixar/selecionar voz.');
      window.setTimeout(() => setVoiceError(''), 4000);
      return false;
    } finally {
      setSelectingVoiceId(null);
    }
  }, []);

  // interface/dado-antigo-sem-conexao: toda tela marca o dado parado quando a conexão com o app cai
  const staleBanner = <StaleDataBanner wsConnected={wsConnected} lastDataAt={lastDataAt} />;
  // interface/leitor-de-tela-voz-e-chaves: em toda rota, como a faixa de conexão
  const voiceAnnouncer = <VoiceAnnouncer voice={state?.voice} feed={state?.feed} />;

  if (route === 'dash') {
    return (
      <>
        {staleBanner}
        {voiceAnnouncer}
        <CompanionDashView
          state={state}
          wsConnected={wsConnected}
          subscribeFast={subscribeFast}
          onPitAction={sendPitAction}
          onSwitchToFocus={() => navigateStandalone('focus')}
        />
      </>
    );
  }

  if (route === 'focus') {
    return (
      <>
        {staleBanner}
        {voiceAnnouncer}
        <FocusModeView
          state={state}
          theme={theme}
          isStandalone
          subscribeFast={subscribeFast}
          onSendCommand={sendCommand}
          onToggleMic={toggleMic}
          onExit={() => navigateStandalone('dash')}
          onSwitchToDash={() => navigateStandalone('dash')}
        />
      </>
    );
  }

  // Gravação que falhou em qualquer tela (tema, fonte, volume, overlays, OBS, All-in-One)
  const saveBanner = <SaveFailureBanner failure={saveFailure} onRetry={retrySave} onDismiss={dismissSaveFailure} />;

  if (route === 'allinone') {
    return (
      <>
        {staleBanner}
        {voiceAnnouncer}
        {saveBanner}
        <AllInOneDashboardView
          state={state}
          isStandalone
          subscribeFast={subscribeFast}
          onPatchSettings={patchSettings}
        />
      </>
    );
  }

  if (allInOneDesktop) {
    return (
      <>
        {staleBanner}
        {voiceAnnouncer}
        {saveBanner}
        <AllInOneDashboardView
          state={state}
          subscribeFast={subscribeFast}
          onPatchSettings={patchSettings}
          onExit={() => setAllInOneDesktop(false)}
        />
      </>
    );
  }

  if (focusModeDesktop) {
    return (
      <>
        {staleBanner}
        {voiceAnnouncer}
        <FocusModeView
          state={state}
          theme={theme}
          subscribeFast={subscribeFast}
          onSendCommand={sendCommand}
          onToggleMic={toggleMic}
          onExit={() => setFocusModeDesktop(false)}
        />
      </>
    );
  }

  return (
    <div className="h-screen w-screen overflow-hidden flex bg-app-canvas text-app-primary">
      <Sidebar
        activeTab={activeTab}
        onSelect={setActiveTab}
        aiConfigured={Boolean(state?.ai.configured)}
        theme={theme}
        onToggleTheme={handleToggleTheme}
      />

      <div className="flex-1 flex flex-col min-w-0 min-h-0">
        <TopBar
          state={state}
          wsConnected={wsConnected}
          fontScale={fontScale}
          onChangeFontScale={handleChangeFontScale}
          onOpenFocusMode={() => setFocusModeDesktop(true)}
          onOpenAllInOne={() => setAllInOneDesktop(true)}
          onToggleMic={() => toggleMic()}
          onOpenSettings={() => setActiveTab('settings')}
          onCheckUpdates={() => setUpdateOpen(true)}
        />

        <main className="flex-1 p-2.5 md:p-3 xl:p-3.5 min-h-0 overflow-y-auto overflow-x-hidden">
          <div key={activeTab} className="h-full min-h-0 animate-view-enter">
            {activeTab === 'pitwall' && (
              <PitWallView
                state={state}
                theme={theme}
                subscribeFast={subscribeFast}
                onSendCommand={sendCommand}
                onPitAction={sendPitAction}
                requestedSubView={navSubView}
                navSeq={navSeq}
              />
            )}
            {activeTab === 'grid' && (
              <GridMapView
                state={state}
                theme={theme}
                subscribeFast={subscribeFast}
                requestedSubView={navSubView}
                navSeq={navSeq}
              />
            )}
            {activeTab === 'telemetry' && <TelemetryView theme={theme} state={state} />}
            {activeTab === 'overlays' && (
              <OverlaysObsView state={state} onPatchSettings={patchSettings} />
            )}
            {activeTab === 'discord' && <DiscordView onOpenUrl={handleOpenUrl} />}
            {activeTab === 'help' && (
              <HelpView
                state={state}
                onOpenSettings={() => setActiveTab('settings')}
                onCheckUpdates={() => setUpdateOpen(true)}
                onOpenUrl={handleOpenUrl}
                onOpenVideo={() => setVideoOpen(true)}
                onOpenTour={() => setTourOpen(true)}
                onOpenWizard={() => setWizardOpen(true)}
              />
            )}
            {activeTab === 'settings' && (
              <SettingsScreen
                activeGame={state?.game ?? null}
                theme={theme}
                onSetTheme={handleSetTheme}
                fontScale={fontScale}
                onChangeFontScale={handleChangeFontScale}
                onPatchSettings={patchSettings}
                subscribeFast={subscribeFast}
                onOpenUrl={handleOpenUrl}
                voices={voices}
                onSelectVoice={handleSelectVoice}
                selectingVoiceId={selectingVoiceId}
                obsError={state?.obs.error}
              />
            )}
            {activeTab === 'credits' && <CreditsView onOpenUrl={handleOpenUrl} />}
          </div>
        </main>

        <VoiceOrbDock
          state={state}
          theme={theme}
          subscribeFast={subscribeFast}
          onToggleMic={toggleMic}
          onSelectVoice={handleSelectVoice}
          onVolumeChange={handleVolumeChange}
          onOpenPitWall={() => setActiveTab('pitwall')}
          voices={voices}
          selectingVoiceId={selectingVoiceId}
          voiceError={voiceError}
        />
      </div>

      <ReleaseVideoModal
        open={videoOpen}
        onWatched={handleVideoWatched}
        onOpenUrl={handleOpenUrl}
      />
      <WhatsNewTourModal open={tourOpen} onFinish={handleFinishTour} />
      <FirstRunWizard
        open={wizardOpen}
        onClose={handleCloseWizard}
        subscribeFast={subscribeFast}
        onPatchSettings={patchSettings}
        onOpenUrl={handleOpenUrl}
      />
      <CrashNotice seq={state?.crash_seq ?? 0} onOpenUrl={handleOpenUrl} />
      {staleBanner}
      {voiceAnnouncer}
      {saveBanner}
      <SaveFailureBanner
        failure={linkFailure}
        title="O link não abriu"
        second
        onRetry={() => linkFailure && void handleOpenUrl(linkFailure.url)}
        onDismiss={() => setLinkFailure(null)}
      />
      <UpdateModal
        open={updateOpen}
        onClose={() => setUpdateOpen(false)}
        onOpenUrl={handleOpenUrl}
      />
      <DiscordWelcomeModal
        open={discordOpen}
        onClose={handleCloseDiscord}
        onOpenUrl={handleOpenUrl}
      />
    </div>
  );
}

export default App;

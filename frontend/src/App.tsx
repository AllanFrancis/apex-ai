import React, { useCallback, useEffect, useRef, useState } from 'react';
import { DiscordWelcomeModal } from './components/DiscordWelcomeModal';
import { Sidebar } from './components/Sidebar';
import { TopBar } from './components/TopBar';
import { UpdateModal } from './components/UpdateModal';
import { VoiceOrbDock } from './components/VoiceOrbDock';
import { WhatsNewTourModal } from './components/WhatsNewTourModal';
import { useApexBridge } from './hooks/useApexBridge';
import type { TabId, ThemeMode, VoiceOption } from './types/telemetry';
import { DiscordView } from './views/DiscordView';
import { GridMapView } from './views/GridMapView';
import { HelpView } from './views/HelpView';
import { OverlaysObsView } from './views/OverlaysObsView';
import { PitWallView } from './views/PitWallView';
import { SettingsView } from './views/SettingsView';
import { TelemetryView } from './views/TelemetryView';

export function App() {
  const [activeTab, setActiveTab] = useState<TabId>('pitwall');
  const [navSubView, setNavSubView] = useState<string | null>(null);
  const [navSeq, setNavSeq] = useState(0);
  const lastUiNavSeqRef = useRef<number>(0);

  const [theme, setTheme] = useState<ThemeMode>('dark');
  const [themeSynced, setThemeSynced] = useState(false);
  const [updateOpen, setUpdateOpen] = useState(false);
  const [tourOpen, setTourOpen] = useState(false);
  const [discordOpen, setDiscordOpen] = useState(false);
  const welcomeCheckedRef = useRef(false);

  const [voices, setVoices] = useState<VoiceOption[]>([]);
  const [selectingVoiceId, setSelectingVoiceId] = useState<string | null>(null);
  const [voiceError, setVoiceError] = useState('');
  const volTimerRef = useRef<number | null>(null);

  const { state, wsConnected, subscribeFast, sendCommand, sendPitAction, toggleMic, patchSettings } =
    useApexBridge();

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    fetch('/api/voices')
      .then((r) => r.json())
      .then((d) => setVoices(d.voices ?? []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (!state || themeSynced) return;
    const saved = state.ui?.theme;
    if (saved === 'light' || saved === 'dark') {
      setTheme(saved);
    }
    setThemeSynced(true);
  }, [state, themeSynced]);

  // Navegacao automatica comandada pelo Apex via voz/texto
  useEffect(() => {
    const nav = state?.ui_nav;
    if (!nav || !nav.seq || nav.seq === lastUiNavSeqRef.current) return;
    lastUiNavSeqRef.current = nav.seq;
    setActiveTab(nav.tab);
    setNavSubView(nav.sub_view ?? null);
    setNavSeq(nav.seq);
  }, [state?.ui_nav]);

  useEffect(() => {
    if (!state || welcomeCheckedRef.current) return;
    welcomeCheckedRef.current = true;
    if (state.ui?.v2_tour_completed === false) {
      window.setTimeout(() => setTourOpen(true), 350);
    } else if (state.ui?.show_discord_card) {
      window.setTimeout(() => setDiscordOpen(true), 450);
    }
  }, [state]);

  // Atalhos globais (F1 Ajuda, Esc fecha modais)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'F1') {
        e.preventDefault();
        setActiveTab('help');
      } else if (e.key === 'Escape') {
        setUpdateOpen(false);
        setTourOpen(false);
        setDiscordOpen(false);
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

  const handleToggleTheme = useCallback(() => {
    handleSetTheme(theme === 'dark' ? 'light' : 'dark');
  }, [theme, handleSetTheme]);

  const handleOpenUrl = useCallback(async (url: string) => {
    await fetch('/api/open-url', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ url }),
    }).catch(() => {});
  }, []);

  const handleFinishTour = useCallback(() => {
    setTourOpen(false);
    patchSettings({ ui: { v2_tour_completed: true }, _silent: true });
  }, [patchSettings]);

  const handleCloseDiscord = useCallback(
    (dontShowAgain: boolean) => {
      setDiscordOpen(false);
      if (dontShowAgain) {
        patchSettings({ ui: { show_discord_card: false }, _silent: true });
      }
    },
    [patchSettings]
  );

  const handleVolumeChange = useCallback(
    (pct: number) => {
      if (volTimerRef.current !== null) {
        window.clearTimeout(volTimerRef.current);
      }
      volTimerRef.current = window.setTimeout(() => {
        patchSettings({ audio: { volume: pct }, _silent: true });
      }, 120);
    },
    [patchSettings]
  );

  const handleSelectVoice = useCallback(async (voiceId: string) => {
    setVoiceError('');
    setSelectingVoiceId(voiceId);
    try {
      const res = await fetch('/api/voices/select', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ voice_id: voiceId, preview: true }),
      });
      const data = await res.json();
      if (!res.ok || data?.ok === false) {
        setVoiceError(data?.error || 'Falha ao trocar voz.');
        window.setTimeout(() => setVoiceError(''), 4000);
        return;
      }
      if (Array.isArray(data.voices)) {
        setVoices(data.voices);
      }
    } catch {
      setVoiceError('Falha ao baixar/selecionar voz.');
      window.setTimeout(() => setVoiceError(''), 4000);
    } finally {
      setSelectingVoiceId(null);
    }
  }, []);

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
          onToggleMic={toggleMic}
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
                requestedSubView={navSubView}
                navSeq={navSeq}
              />
            )}
            {activeTab === 'telemetry' && <TelemetryView theme={theme} />}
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
                onOpenTour={() => setTourOpen(true)}
              />
            )}
            {activeTab === 'settings' && (
              <SettingsView
                theme={theme}
                onSetTheme={handleSetTheme}
                onPatchSettings={patchSettings}
                onOpenUrl={handleOpenUrl}
                voices={voices}
                onSelectVoice={handleSelectVoice}
                selectingVoiceId={selectingVoiceId}
              />
            )}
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

      <WhatsNewTourModal open={tourOpen} onFinish={handleFinishTour} />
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

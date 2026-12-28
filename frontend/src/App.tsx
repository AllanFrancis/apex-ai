import React, { useCallback, useEffect, useState } from 'react';
import { DiscordWelcomeModal } from './components/DiscordWelcomeModal';
import { Sidebar } from './components/Sidebar';
import { TopBar } from './components/TopBar';
import { UpdateModal } from './components/UpdateModal';
import { useApexBridge } from './hooks/useApexBridge';
import type { TabId, ThemeMode } from './types/telemetry';
import { GridMapView } from './views/GridMapView';
import { HelpView } from './views/HelpView';
import { OverlaysObsView } from './views/OverlaysObsView';
import { PitWallView } from './views/PitWallView';
import { SettingsView } from './views/SettingsView';
import { TelemetryView } from './views/TelemetryView';

export function App() {
  const [activeTab, setActiveTab] = useState<TabId>('pitwall');
  const [theme, setTheme] = useState<ThemeMode>('dark');
  const [themeSynced, setThemeSynced] = useState(false);
  const [updateOpen, setUpdateOpen] = useState(false);
  const [discordOpen, setDiscordOpen] = useState(false);
  const [discordChecked, setDiscordChecked] = useState(false);

  const { state, wsConnected, subscribeFast, sendCommand, sendPitAction, toggleMic, patchSettings } =
    useApexBridge();

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  useEffect(() => {
    if (!state || themeSynced) return;
    const saved = state.ui?.theme;
    if (saved === 'light' || saved === 'dark') {
      setTheme(saved);
    }
    setThemeSynced(true);
  }, [state, themeSynced]);

  useEffect(() => {
    if (!state || discordChecked) return;
    setDiscordChecked(true);
    if (state.ui?.show_discord_card) {
      const t = window.setTimeout(() => setDiscordOpen(true), 450);
      return () => window.clearTimeout(t);
    }
  }, [state, discordChecked]);

  // Atalhos globais (F1 Ajuda, Esc fecha modais)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'F1') {
        e.preventDefault();
        setActiveTab('help');
      } else if (e.key === 'Escape') {
        setUpdateOpen(false);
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

  const handleCloseDiscord = useCallback(
    (dontShowAgain: boolean) => {
      setDiscordOpen(false);
      if (dontShowAgain) {
        patchSettings({ ui: { show_discord_card: false }, _silent: true });
      }
    },
    [patchSettings]
  );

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
              />
            )}
            {activeTab === 'grid' && <GridMapView state={state} theme={theme} />}
            {activeTab === 'telemetry' && <TelemetryView theme={theme} />}
            {activeTab === 'overlays' && (
              <OverlaysObsView state={state} onPatchSettings={patchSettings} />
            )}
            {activeTab === 'help' && (
              <HelpView
                state={state}
                onOpenSettings={() => setActiveTab('settings')}
                onCheckUpdates={() => setUpdateOpen(true)}
                onOpenUrl={handleOpenUrl}
              />
            )}
            {activeTab === 'settings' && (
              <SettingsView
                theme={theme}
                onSetTheme={handleSetTheme}
                onPatchSettings={patchSettings}
                onOpenUrl={handleOpenUrl}
              />
            )}
          </div>
        </main>
      </div>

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

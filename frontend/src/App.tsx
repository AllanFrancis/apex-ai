import React, { useState } from 'react';
import { Sidebar } from './components/Sidebar';
import { TopBar } from './components/TopBar';
import { useApexBridge } from './hooks/useApexBridge';
import type { TabId } from './types/telemetry';
import { GridMapView } from './views/GridMapView';
import { HelpView } from './views/HelpView';
import { OverlaysObsView } from './views/OverlaysObsView';
import { PitWallView } from './views/PitWallView';
import { SettingsView } from './views/SettingsView';
import { TelemetryView } from './views/TelemetryView';

export function App() {
  const [activeTab, setActiveTab] = useState<TabId>('pitwall');
  const { state, wsConnected, subscribeFast, sendCommand, sendPitAction, toggleMic, patchSettings } =
    useApexBridge();

  return (
    <div className="h-screen w-screen overflow-hidden flex bg-[#090C10] text-[#EEF3F8]">
      <Sidebar
        activeTab={activeTab}
        onSelect={setActiveTab}
        aiConfigured={Boolean(state?.ai.configured)}
      />

      <div className="flex-1 flex flex-col min-w-0 min-h-0">
        <TopBar
          state={state}
          wsConnected={wsConnected}
          onToggleMic={toggleMic}
          onOpenSettings={() => setActiveTab('settings')}
        />

        <main className="flex-1 p-3 min-h-0 overflow-hidden">
          {activeTab === 'pitwall' && (
            <PitWallView
              state={state}
              subscribeFast={subscribeFast}
              onSendCommand={sendCommand}
              onPitAction={sendPitAction}
            />
          )}
          {activeTab === 'grid' && <GridMapView state={state} />}
          {activeTab === 'telemetry' && <TelemetryView />}
          {activeTab === 'overlays' && (
            <OverlaysObsView state={state} onPatchSettings={patchSettings} />
          )}
          {activeTab === 'help' && <HelpView />}
          {activeTab === 'settings' && <SettingsView onPatchSettings={patchSettings} />}
        </main>
      </div>
    </div>
  );
}

export default App;

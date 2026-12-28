import React, { useEffect, useRef, useState } from 'react';
import { FileBarChart2, RefreshCw } from 'lucide-react';
import type { SessionDetail, SessionListItem, ThemeMode } from '../types/telemetry';

function fmtLap(sec: number | null | undefined): string {
  if (!sec || sec <= 0) return '-:--.---';
  const mins = Math.floor(sec / 60);
  const rem = sec - mins * 60;
  return `${mins}:${rem.toFixed(3).padStart(6, '0')}`;
}

export const TelemetryView: React.FC<{ theme: ThemeMode }> = ({ theme }) => {
  const [sessions, setSessions] = useState<SessionListItem[]>([]);
  const [envFilter, setEnvFilter] = useState<string>('all');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<SessionDetail | null>(null);
  const [subTab, setSubTab] = useState<'summary' | 'radio'>('summary');
  const [debrief, setDebrief] = useState<string>('');
  const [loadingDebrief, setLoadingDebrief] = useState(false);
  const debriefBusyRef = useRef(false);

  const loadSessions = async () => {
    const res = await fetch('/api/sessions');
    const data = await res.json();
    const list = (data.sessions ?? []) as SessionListItem[];
    setSessions(list);
    if (!selectedId && list.length > 0) setSelectedId(list[0].id);
  };

  useEffect(() => {
    loadSessions();
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    setDebrief('');
    fetch(`/api/sessions/${encodeURIComponent(selectedId)}`)
      .then((r) => r.json())
      .then((d) => setDetail(d))
      .catch(() => setDetail(null));
  }, [selectedId]);

  const requestDebrief = async () => {
    if (!selectedId || debriefBusyRef.current) return;
    debriefBusyRef.current = true;
    setSubTab('summary');
    setLoadingDebrief(true);
    try {
      const res = await fetch(`/api/sessions/${encodeURIComponent(selectedId)}/debrief`, {
        method: 'POST',
      });
      const data = await res.json();
      setDebrief(data.debrief || 'Sem dados suficientes para o debriefing.');
    } finally {
      debriefBusyRef.current = false;
      setLoadingDebrief(false);
    }
  };

  const envStyle = (env: string) => {
    if (env === 'online_official') {
      return { background: 'var(--accent-good-soft)', borderColor: 'var(--accent-good-border)', color: 'var(--accent-good)' };
    }
    if (env === 'online_unofficial') {
      return { background: 'var(--accent-sky-soft)', borderColor: 'var(--accent-sky-border)', color: 'var(--accent-sky)' };
    }
    if (env === 'mock') {
      return { background: 'var(--accent-warn-soft)', borderColor: 'var(--accent-warn-border)', color: 'var(--accent-warn)' };
    }
    return { background: 'var(--bg-tile)', borderColor: 'var(--border-app)', color: 'var(--text-secondary)' };
  };

  const filtered = sessions.filter((s) => envFilter === 'all' || s.environment === envFilter);
  const cleanLaps = (detail?.laps ?? []).filter((l) => typeof l.lap_time_sec === 'number' && (l.lap_time_sec ?? 0) > 10);
  const minT = cleanLaps.length ? Math.min(...cleanLaps.map((l) => l.lap_time_sec!)) : 0;
  const maxT = cleanLaps.length ? Math.max(...cleanLaps.map((l) => l.lap_time_sec!)) : 1;

  return (
    <div className="min-h-full lg:h-full grid grid-cols-1 lg:grid-cols-12 gap-3.5 min-w-0">
      {/* Lista de sessoes */}
      <section className="lg:col-span-4 panel-card p-3.5 flex flex-col gap-3 min-h-[280px] lg:min-h-0 min-w-0">
        <div className="flex items-center justify-between">
          <h2 className="text-[14px] font-semibold text-app-primary">Minhas Corridas</h2>
          <button
            onClick={loadSessions}
            className="p-1.5 rounded-lg action-tile text-app-muted"
            title="Atualizar lista"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="flex gap-1.5">
          {([
            ['all', 'Todas'],
            ['online_official', 'Oficial'],
            ['offline', 'Offline'],
          ] as const).map(([val, lbl]) => (
            <button
              key={val}
              onClick={() => setEnvFilter(val)}
              className="px-2.5 py-1 rounded-lg text-[10.5px] font-semibold border transition"
              style={
                envFilter === val
                  ? { background: 'var(--accent-sky-soft)', borderColor: 'var(--accent-sky-border)', color: 'var(--accent-sky)' }
                  : { background: 'var(--bg-tile)', borderColor: 'var(--border-app)', color: 'var(--text-muted)' }
              }
            >
              {lbl}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-auto space-y-2 pr-1 min-h-0">
          {filtered.length === 0 ? (
            <div className="py-10 text-center text-[12px] text-app-muted">
              Nenhuma sessão salva ainda para este filtro.
            </div>
          ) : (
            filtered.map((s) => (
              <button
                key={s.id}
                onClick={() => setSelectedId(s.id)}
                className="w-full text-left p-3 rounded-xl border transition-all duration-150"
                style={
                  selectedId === s.id
                    ? { background: 'var(--accent-sky-soft)', borderColor: 'var(--accent-sky-border)' }
                    : { background: 'var(--bg-tile)', borderColor: 'var(--border-app)' }
                }
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="text-[12px] font-semibold text-app-primary truncate">{s.track}</span>
                  <span
                    className="px-1.5 py-[1px] rounded border text-[9px] font-semibold shrink-0"
                    style={envStyle(s.environment)}
                  >
                    {s.environment.replace('_', ' ')}
                  </span>
                </div>
                <div className="text-[10.5px] text-app-muted truncate">{s.car}</div>
                <div className="mt-1.5 flex items-center justify-between text-[10.5px] text-app-secondary tabular">
                  <span>PB {fmtLap(s.best_lap_sec)}</span>
                  <span>
                    {s.laps_completed}v · {s.incidents}x
                  </span>
                </div>
              </button>
            ))
          )}
        </div>
      </section>

      {/* Detalhe */}
      <section className="lg:col-span-8 panel-card p-4 flex flex-col gap-3.5 min-h-[380px] lg:min-h-0 overflow-auto min-w-0">
        {!detail ? (
          <div className="h-full flex items-center justify-center text-[13px] text-app-muted">
            Selecione uma sessão ao lado para ver KPIs, voltas, curvas e rádio gravado.
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-[16px] font-semibold text-app-primary">{detail.track}</h2>
                <p className="text-[11.5px] text-app-muted">{detail.car}</p>
              </div>
              <div className="flex items-center gap-2">
                <div className="flex p-0.5 rounded-lg panel-inset">
                  <button
                    onClick={() => setSubTab('summary')}
                    className="px-2.5 py-1 rounded-md text-[10.5px] font-semibold transition"
                    style={
                      subTab === 'summary'
                        ? { background: 'var(--accent-sky-soft)', color: 'var(--accent-sky)' }
                        : { color: 'var(--text-muted)' }
                    }
                  >
                    Resumo & Curvas
                  </button>
                  <button
                    onClick={() => setSubTab('radio')}
                    className="px-2.5 py-1 rounded-md text-[10.5px] font-semibold transition"
                    style={
                      subTab === 'radio'
                        ? { background: 'var(--accent-sky-soft)', color: 'var(--accent-sky)' }
                        : { color: 'var(--text-muted)' }
                    }
                  >
                    Rádio ({detail.radio.length})
                  </button>
                </div>

                <button
                  onClick={requestDebrief}
                  disabled={loadingDebrief}
                  className="h-9 px-3.5 rounded-xl bg-sky-500 hover:bg-sky-400 disabled:opacity-50 text-white font-semibold text-[12px] flex items-center gap-1.5 transition"
                >
                  <FileBarChart2 className="w-3.5 h-3.5" />
                  {loadingDebrief ? 'Analisando...' : 'Gerar Debriefing IA'}
                </button>
              </div>
            </div>

            {subTab === 'summary' ? (
              <div key="summary" className="space-y-3.5 animate-view-enter">
                <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
                  <div className="panel-inset p-3">
                    <div className="panel-label">Melhor Volta</div>
                    <div className="text-[18px] font-bold tabular mt-1" style={{ color: 'var(--accent-sky)' }}>
                      {fmtLap(detail.kpis.best_lap_sec)}
                    </div>
                  </div>
                  <div className="panel-inset p-3">
                    <div className="panel-label">Ritmo Limpo</div>
                    <div className="text-[18px] font-bold tabular text-app-primary mt-1">
                      {fmtLap(detail.kpis.avg_clean_lap_sec)}
                    </div>
                  </div>
                  <div className="panel-inset p-3">
                    <div className="panel-label">
                      Consistência <span className="normal-case">σ</span>
                    </div>
                    <div className="text-[18px] font-bold tabular mt-1" style={{ color: 'var(--accent-good)' }}>
                      {detail.kpis.consistency_sigma_sec !== null
                        ? `${detail.kpis.consistency_sigma_sec.toFixed(3)}s`
                        : '--'}
                    </div>
                  </div>
                  <div className="panel-inset p-3">
                    <div className="panel-label">Ganho Est. / Inc.</div>
                    <div className="text-[18px] font-bold tabular mt-1" style={{ color: 'var(--accent-warn)' }}>
                      {detail.kpis.potential_gain_total_sec.toFixed(2)}s · {detail.kpis.incidents}x
                    </div>
                  </div>
                </div>

                {debrief && (
                  <div
                    className="animate-msg-enter rounded-xl border p-3.5 text-[12px] text-app-primary whitespace-pre-line leading-relaxed"
                    style={{
                      background: 'var(--accent-sky-soft)',
                      borderColor: 'var(--accent-sky-border)',
                    }}
                  >
                    {debrief}
                  </div>
                )}

                {cleanLaps.length >= 2 && (
                  <div className="panel-inset p-3.5">
                    <div className="panel-label mb-2">Evolução dos Tempos de Volta</div>
                    <svg viewBox="0 0 600 120" className="w-full h-28 overflow-visible">
                      <polyline
                        fill="none"
                        stroke={theme === 'light' ? '#0284c7' : '#38bdf8'}
                        strokeWidth="2.5"
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        points={cleanLaps
                          .map((l, i) => {
                            const x = (i / (cleanLaps.length - 1)) * 580 + 10;
                            const norm = (l.lap_time_sec! - minT) / Math.max(0.1, maxT - minT);
                            const y = 104 - norm * 88;
                            return `${x},${y}`;
                          })
                          .join(' ')}
                      />
                      {cleanLaps.map((l, i) => {
                        const x = (i / (cleanLaps.length - 1)) * 580 + 10;
                        const norm = (l.lap_time_sec! - minT) / Math.max(0.1, maxT - minT);
                        const y = 104 - norm * 88;
                        return (
                          <circle
                            key={i}
                            cx={x}
                            cy={y}
                            r={3.5}
                            fill={l.clean ? '#10b981' : '#f59e0b'}
                          />
                        );
                      })}
                    </svg>
                  </div>
                )}

                <div className="panel-inset p-3.5 overflow-auto">
                  <div className="panel-label mb-2">Resumo por Curva (Apex & Saída)</div>
                  {detail.corner_summary.length === 0 ? (
                    <div className="text-[11.5px] text-app-muted">Sem zonas de curva salvas nesta sessão.</div>
                  ) : (
                    <table className="w-full text-[11.5px] tabular border-collapse">
                      <thead className="text-[9.5px] uppercase text-app-muted border-b border-app">
                        <tr>
                          <th className="py-1.5 text-left">Curva</th>
                          <th className="py-1.5 text-right">Melhor</th>
                          <th className="py-1.5 text-right">Mediana</th>
                          <th className="py-1.5 text-right">Apex km/h</th>
                          <th className="py-1.5 text-right">Saída km/h</th>
                          <th className="py-1.5 text-right">Ganho Pot.</th>
                        </tr>
                      </thead>
                      <tbody>
                        {detail.corner_summary.map((c, idx) => (
                          <tr key={idx} style={{ borderBottom: '1px solid var(--border-app)' }}>
                            <td className="py-1.5 font-semibold text-app-primary">C{c.corner_id ?? idx + 1}</td>
                            <td className="py-1.5 text-right text-app-secondary">{c.best_time_sec?.toFixed(2) ?? '--'}s</td>
                            <td className="py-1.5 text-right text-app-muted">{c.median_time_sec?.toFixed(2) ?? '--'}s</td>
                            <td className="py-1.5 text-right" style={{ color: 'var(--accent-sky)' }}>
                              {c.best_apex?.apex_kph?.toFixed(0) ?? '--'}
                            </td>
                            <td className="py-1.5 text-right" style={{ color: 'var(--accent-good)' }}>
                              {c.best_exit?.exit_kph?.toFixed(0) ?? '--'}
                            </td>
                            <td className="py-1.5 text-right font-semibold" style={{ color: 'var(--accent-warn)' }}>
                              {c.potential_gain_sec !== undefined && c.potential_gain_sec !== null
                                ? `+${c.potential_gain_sec.toFixed(2)}s`
                                : '--'}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              </div>
            ) : (
              <div key="radio" className="space-y-2 animate-view-enter">
                {detail.radio.length === 0 ? (
                  <div className="panel-inset p-6 text-center text-[12px] text-app-muted">
                    Nenhum registro de rádio salvo nesta sessão.
                  </div>
                ) : (
                  detail.radio.map((row, idx) => (
                    <div key={idx} className="panel-inset px-3 py-2 text-[11.5px]">
                      <div className="flex items-center justify-between text-[9.5px] font-semibold text-app-muted mb-0.5 tabular">
                        <span>{String(row.tag || row.source || row.kind || 'RADIO').toUpperCase()}</span>
                        <span>{String(row.ts || '')}</span>
                      </div>
                      <div className="text-app-primary">
                        {row.kind === 'qa_audit' ? (
                          <>
                            <span className="font-semibold">P:</span> {String(row.question || '')}
                            <br />
                            <span className="font-semibold" style={{ color: 'var(--accent-sky)' }}>R:</span>{' '}
                            {String(row.reply || '')}
                            {row.total_e2e_ms ? (
                              <span className="ml-2 text-[10px] text-app-muted">
                                ({row.total_e2e_ms} ms)
                              </span>
                            ) : null}
                          </>
                        ) : (
                          String(row.text || '')
                        )}
                      </div>
                    </div>
                  ))
                )}
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
};

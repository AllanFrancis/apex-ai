import React, { useEffect, useRef, useState } from 'react';
import { FileBarChart2, RefreshCw } from 'lucide-react';
import type { ApexState, SessionDetail, SessionListItem, ThemeMode } from '../types/telemetry';
import { readDebrief, readSessionDetail } from '../config/uiGuards';
import { recordLabel } from '../config/radioFeed';
import {
  environmentFilters,
  environmentLabel,
  hasCap,
  matchesEnvironment,
  fmtDelta,
  fmtLapCount,
  fmtLapTime,
  fmtResponseTime,
  fmtSeconds,
  fmtSpeed,
} from '../config/format';

const LIST_ERROR = 'Não foi possível carregar as sessões salvas.';
const fmtLap = fmtLapTime;

export const TelemetryView: React.FC<{ theme: ThemeMode; state: ApexState | null }> = ({ theme, state }) => {
  const [sessions, setSessions] = useState<SessionListItem[]>([]);
  const [envFilter, setEnvFilter] = useState<string>('all');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<SessionDetail | null>(null);
  const [subTab, setSubTab] = useState<'summary' | 'radio'>('summary');
  const [debrief, setDebrief] = useState<string>('');
  const [loadingDebrief, setLoadingDebrief] = useState(false);
  const debriefBusyRef = useRef<string | null>(null);
  const [listError, setListError] = useState('');
  const [detailError, setDetailError] = useState('');
  const [debriefError, setDebriefError] = useState('');
  const [detailRetry, setDetailRetry] = useState(0);
  // Sessão selecionada agora: resposta que chega de outra é descartada
  const selectedIdRef = useRef<string | null>(null);
  selectedIdRef.current = selectedId;

  const loadSessions = async () => {
    setListError('');
    try {
      const res = await fetch('/api/sessions');
      const data = await res.json().catch(() => null);
      if (!res.ok || !Array.isArray(data?.sessions)) {
        setListError(typeof data?.error === 'string' && data.error ? data.error : LIST_ERROR);
        return;
      }
      const list = data.sessions as SessionListItem[];
      setSessions(list);
      setSelectedId((cur) => cur ?? list[0]?.id ?? null);
    } catch {
      setListError(LIST_ERROR);
    }
  };

  useEffect(() => {
    loadSessions();
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    const requestedId = selectedId;
    setDebrief('');
    setDebriefError('');
    setDetailError('');
    setDetail(null);
    debriefBusyRef.current = null;
    setLoadingDebrief(false);
    fetch(`/api/sessions/${encodeURIComponent(requestedId)}`)
      .then(async (r) => ({ ok: r.ok, body: await r.json().catch(() => null) }))
      .catch(() => ({ ok: false, body: null }))
      .then(({ ok, body }) => {
        const result = readSessionDetail(ok, body, requestedId, selectedIdRef.current);
        if (result.kind === 'ok') setDetail(result.data as SessionDetail);
        else if (result.kind === 'error') setDetailError(result.message);
      });
  }, [selectedId, detailRetry]);

  const requestDebrief = async () => {
    if (!selectedId || debriefBusyRef.current === selectedId) return;
    const requestedId = selectedId;
    debriefBusyRef.current = requestedId;
    setSubTab('summary');
    setLoadingDebrief(true);
    setDebriefError('');
    let ok = false;
    let body: unknown = null;
    try {
      const res = await fetch(`/api/sessions/${encodeURIComponent(requestedId)}/debrief`, {
        method: 'POST',
      });
      ok = res.ok;
      body = await res.json().catch(() => null);
    } catch {
      ok = false;
    } finally {
      // Pedido de outra sessão pode estar em curso: só quem ainda é o dono encerra o "carregando"
      if (debriefBusyRef.current === requestedId) {
        debriefBusyRef.current = null;
        setLoadingDebrief(false);
      }
    }
    const result = readDebrief(ok, body, requestedId, selectedIdRef.current);
    if (result.kind === 'ok') setDebrief(result.data);
    else if (result.kind === 'error') setDebriefError(result.message);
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

  // interface/so-mostra-o-que-o-jogo-tem
  const filters = environmentFilters(state);
  const activeFilter = filters.some(([id]) => id === envFilter) ? envFilter : 'all';
  const showIncidents = hasCap(state, 'incidents');
  const filtered = sessions.filter((s) => matchesEnvironment(s.environment, activeFilter, state));
  const cleanLaps = (detail?.laps ?? []).filter((l) => typeof l.lap_time_sec === 'number' && (l.lap_time_sec ?? 0) > 10);
  const minT = cleanLaps.length ? Math.min(...cleanLaps.map((l) => l.lap_time_sec!)) : 0;
  const maxT = cleanLaps.length ? Math.max(...cleanLaps.map((l) => l.lap_time_sec!)) : 1;

  return (
    <div className="min-h-full lg:h-full grid grid-cols-1 lg:grid-cols-12 gap-3.5 min-w-0">
      <section className="lg:col-span-4 panel-card p-3.5 flex flex-col gap-3 min-h-[280px] lg:min-h-0 min-w-0">
        <div className="flex items-center justify-between">
          <h2 className="text-[0.875rem] font-semibold text-app-primary">Minhas Corridas</h2>
          <button
            onClick={loadSessions}
            className="p-1.5 rounded-lg action-tile text-app-muted"
            title="Atualizar lista"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="flex gap-1.5">
          {filters.map(([val, lbl]) => (
            <button
              key={val}
              onClick={() => setEnvFilter(val)}
              className="px-2.5 py-1 rounded-lg text-min font-semibold border transition"
              style={
                activeFilter === val
                  ? { background: 'var(--accent-sky-soft)', borderColor: 'var(--accent-sky-border)', color: 'var(--accent-sky)' }
                  : { background: 'var(--bg-tile)', borderColor: 'var(--border-app)', color: 'var(--text-muted)' }
              }
            >
              {lbl}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-auto space-y-2 pr-1 min-h-0">
          {listError ? (
            <div className="py-10 text-center text-[0.75rem] space-y-2.5">
              <div style={{ color: 'var(--accent-bad)' }}>{listError}</div>
              <button
                onClick={loadSessions}
                className="h-8 px-3 rounded-lg action-tile text-[0.71875rem] font-semibold text-app-primary"
              >
                Tentar de novo
              </button>
            </div>
          ) : filtered.length === 0 ? (
            <div className="py-10 text-center text-[0.75rem] text-app-muted">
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
                  <span className="text-[0.75rem] font-semibold text-app-primary truncate">{s.track}</span>
                  <span
                    className="px-1.5 py-[1px] rounded border text-min font-semibold shrink-0"
                    style={envStyle(s.environment)}
                  >
                    {environmentLabel(s.environment, state)}
                  </span>
                </div>
                <div className="text-min text-app-muted truncate">{s.car}</div>
                <div className="mt-1.5 flex items-center justify-between text-min text-app-secondary tabular">
                  <span>Melhor volta {fmtLap(s.best_lap_sec)}</span>
                  <span title={showIncidents ? 'Voltas completadas e incidentes' : 'Voltas completadas'}>
                    {fmtLapCount(s.laps_completed)}{showIncidents && ` · ${s.incidents}x`}
                  </span>
                </div>
              </button>
            ))
          )}
        </div>
      </section>

      <section className="lg:col-span-8 panel-card p-4 flex flex-col gap-3.5 min-h-[380px] lg:min-h-0 overflow-auto min-w-0">
        {detailError ? (
          <div className="h-full flex flex-col items-center justify-center gap-2.5 text-[0.8125rem]">
            <div style={{ color: 'var(--accent-bad)' }}>{detailError}</div>
            <button
              onClick={() => setDetailRetry((n) => n + 1)}
              className="h-8 px-3 rounded-lg action-tile text-[0.71875rem] font-semibold text-app-primary"
            >
              Tentar de novo
            </button>
          </div>
        ) : !detail ? (
          <div className="h-full flex items-center justify-center text-[0.8125rem] text-app-muted">
            {selectedId
              ? 'Carregando sessão...'
              : 'Selecione uma sessão ao lado para ver o resumo, as voltas, as curvas e o rádio gravado.'}
          </div>
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-[1rem] font-semibold text-app-primary">{detail.track}</h2>
                <p className="text-[0.71875rem] text-app-muted">{detail.car}</p>
              </div>
              <div className="flex items-center gap-2">
                <div className="flex p-0.5 rounded-lg panel-inset">
                  <button
                    onClick={() => setSubTab('summary')}
                    className="px-2.5 py-1 rounded-md text-min font-semibold transition"
                    style={
                      subTab === 'summary'
                        ? { background: 'var(--accent-sky-soft)', color: 'var(--accent-sky)' }
                        : { color: 'var(--text-muted)' }
                    }
                  >
                    Resumo e curvas
                  </button>
                  <button
                    onClick={() => setSubTab('radio')}
                    className="px-2.5 py-1 rounded-md text-min font-semibold transition"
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
                  className="h-9 px-3.5 rounded-xl bg-sky-500 hover:bg-sky-400 text-white font-semibold text-[0.75rem] flex items-center gap-1.5 transition"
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
                    <div className="panel-label">Melhor volta</div>
                    <div className="text-[1.125rem] font-bold tabular mt-1" style={{ color: 'var(--accent-sky)' }}>
                      {fmtLap(detail.kpis.best_lap_sec)}
                    </div>
                  </div>
                  <div className="panel-inset p-3">
                    <div className="panel-label" title="Média das voltas sem incidente">Ritmo limpo</div>
                    <div className="text-[1.125rem] font-bold tabular text-app-primary mt-1">
                      {fmtLap(detail.kpis.avg_clean_lap_sec)}
                    </div>
                  </div>
                  <div className="panel-inset p-3">
                    <div className="panel-label" title="Quanto as suas voltas limpas variam entre si (desvio padrão); menor é melhor">
                      Regularidade
                    </div>
                    <div className="text-[1.125rem] font-bold tabular mt-1" style={{ color: 'var(--accent-good)' }}>
                      {detail.kpis.consistency_sigma_sec !== null ? (
                        `±${fmtSeconds(detail.kpis.consistency_sigma_sec)}`
                      ) : (
                        <span title="precisa de pelo menos duas voltas limpas">--</span>
                      )}
                    </div>
                  </div>
                  <div className="panel-inset p-3">
                    <div
                      className="panel-label"
                      title={`Tempo que dá para ganhar somando a melhor passagem de cada curva${showIncidents ? ', e os incidentes da sessão' : ''}`}
                    >
                      Ganho possível{showIncidents && ' · Incidentes'}
                    </div>
                    <div className="text-[1.125rem] font-bold tabular mt-1" style={{ color: 'var(--accent-warn)' }}>
                      {fmtSeconds(detail.kpis.potential_gain_total_sec)}{showIncidents && ` · ${detail.kpis.incidents}x`}
                    </div>
                  </div>
                </div>

                {debriefError && (
                  <div
                    className="animate-msg-enter rounded-xl border p-3.5 text-[0.75rem] flex flex-wrap items-center justify-between gap-2.5"
                    style={{ borderColor: 'var(--border-app)', color: 'var(--accent-bad)' }}
                  >
                    <span>{debriefError}</span>
                    <button
                      onClick={requestDebrief}
                      className="h-8 px-3 rounded-lg action-tile text-[0.71875rem] font-semibold text-app-primary"
                    >
                      Tentar de novo
                    </button>
                  </div>
                )}

                {debrief && (
                  <div
                    className="animate-msg-enter rounded-xl border p-3.5 text-[0.75rem] text-app-primary whitespace-pre-line leading-relaxed"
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
                  <div className="panel-label mb-2">Resumo por curva (ápice e saída)</div>
                  {detail.corner_summary.length === 0 ? (
                    <div className="text-[0.71875rem] text-app-muted">Sem zonas de curva salvas nesta sessão.</div>
                  ) : (
                    <table className="w-full text-[0.71875rem] tabular border-collapse">
                      <thead className="text-min uppercase text-app-muted border-b border-app">
                        <tr>
                          <th className="py-1.5 text-left">Curva</th>
                          <th className="py-1.5 text-right">Melhor</th>
                          <th className="py-1.5 text-right">Mediana</th>
                          <th className="py-1.5 text-right" title="Velocidade no ponto mais lento da curva">Ápice km/h</th>
                          <th className="py-1.5 text-right">Saída km/h</th>
                          <th className="py-1.5 text-right" title="Diferença entre a sua passagem típica e a melhor">Ganho possível</th>
                        </tr>
                      </thead>
                      <tbody>
                        {detail.corner_summary.map((c, idx) => (
                          <tr key={idx} style={{ borderBottom: '1px solid var(--border-app)' }}>
                            <td className="py-1.5 font-semibold text-app-primary">Curva {c.corner_id ?? idx + 1}</td>
                            <td className="py-1.5 text-right text-app-secondary">{fmtSeconds(c.best_time_sec)}</td>
                            <td className="py-1.5 text-right text-app-muted">{fmtSeconds(c.median_time_sec)}</td>
                            <td className="py-1.5 text-right" style={{ color: 'var(--accent-sky)' }}>
                              {fmtSpeed(c.best_apex?.apex_kph)}
                            </td>
                            <td className="py-1.5 text-right" style={{ color: 'var(--accent-good)' }}>
                              {fmtSpeed(c.best_exit?.exit_kph)}
                            </td>
                            <td className="py-1.5 text-right font-semibold" style={{ color: 'var(--accent-warn)' }}>
                              {fmtDelta(c.potential_gain_sec)}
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
                  <div className="panel-inset p-6 text-center text-[0.75rem] text-app-muted">
                    Nenhum registro de rádio salvo nesta sessão.
                  </div>
                ) : (
                  detail.radio.map((row, idx) => (
                    <div key={idx} className="panel-inset px-3 py-2 text-[0.71875rem]">
                      <div className="flex items-center justify-between text-min font-semibold text-app-muted mb-0.5 tabular">
                        <span>{recordLabel(row).toUpperCase()}</span>
                        <span>{String(row.ts || '')}</span>
                      </div>
                      <div className="text-app-primary">
                        {row.kind === 'qa_audit' ? (
                          <>
                            <span className="font-semibold">Pergunta:</span> {String(row.question || '')}
                            <br />
                            <span className="font-semibold" style={{ color: 'var(--accent-sky)' }}>Resposta:</span>{' '}
                            {String(row.reply || '')}
                            {row.total_e2e_ms ? (
                              <span className="ml-2 text-min text-app-muted" title="Tempo entre a pergunta e a resposta">
                                (respondeu em {fmtResponseTime(Number(row.total_e2e_ms))})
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

import React, { useEffect, useState } from 'react';
import { Sparkles, RefreshCw } from 'lucide-react';
import type { SessionDetail, SessionListItem } from '../types/telemetry';

function fmtLap(sec: number | null | undefined): string {
  if (!sec || sec <= 0) return '-:--.---';
  const mins = Math.floor(sec / 60);
  const rem = sec - mins * 60;
  return `${mins}:${rem.toFixed(3).padStart(6, '0')}`;
}

const ENV_BADGE: Record<string, string> = {
  online_official: 'bg-emerald-500/15 text-emerald-300 border-emerald-400/30',
  online_unofficial: 'bg-sky-500/15 text-sky-300 border-sky-400/30',
  offline: 'bg-slate-500/15 text-slate-300 border-slate-400/25',
  mock: 'bg-amber-500/15 text-amber-300 border-amber-400/30',
};

export const TelemetryView: React.FC = () => {
  const [sessions, setSessions] = useState<SessionListItem[]>([]);
  const [envFilter, setEnvFilter] = useState<string>('all');
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<SessionDetail | null>(null);
  const [debrief, setDebrief] = useState<string>('');
  const [loadingDebrief, setLoadingDebrief] = useState(false);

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
    if (!selectedId || loadingDebrief) return;
    setLoadingDebrief(true);
    try {
      const res = await fetch(`/api/sessions/${encodeURIComponent(selectedId)}/debrief`, {
        method: 'POST',
      });
      const data = await res.json();
      setDebrief(data.debrief || 'Sem dados suficientes para o debriefing.');
    } finally {
      setLoadingDebrief(false);
    }
  };

  const filtered = sessions.filter((s) => envFilter === 'all' || s.environment === envFilter);
  const cleanLaps = (detail?.laps ?? []).filter((l) => typeof l.lap_time_sec === 'number' && (l.lap_time_sec ?? 0) > 10);
  const minT = cleanLaps.length ? Math.min(...cleanLaps.map((l) => l.lap_time_sec!)) : 0;
  const maxT = cleanLaps.length ? Math.max(...cleanLaps.map((l) => l.lap_time_sec!)) : 1;

  return (
    <div className="h-full grid grid-cols-12 gap-3 min-h-0">
      {/* Lista de sessoes */}
      <section className="col-span-4 panel-card p-3.5 flex flex-col gap-2.5 min-h-0">
        <div className="flex items-center justify-between">
          <h2 className="text-[14px] font-semibold text-white">Minhas Corridas</h2>
          <button
            onClick={loadSessions}
            className="p-1.5 rounded-lg hover:bg-white/[0.06] text-slate-400 hover:text-white transition"
            title="Atualizar lista"
          >
            <RefreshCw className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="flex gap-1">
          {([
            ['all', 'Todas'],
            ['online_official', 'Oficial'],
            ['offline', 'Offline'],
          ] as const).map(([val, lbl]) => (
            <button
              key={val}
              onClick={() => setEnvFilter(val)}
              className={`px-2.5 py-1 rounded-md text-[10.5px] font-semibold transition ${
                envFilter === val
                  ? 'bg-sky-500/20 text-sky-300 border border-sky-400/30'
                  : 'bg-white/[0.03] text-slate-400 border border-white/[0.06] hover:text-white'
              }`}
            >
              {lbl}
            </button>
          ))}
        </div>

        <div className="flex-1 overflow-auto space-y-1.5 pr-1 min-h-0">
          {filtered.length === 0 ? (
            <div className="py-10 text-center text-[12px] text-slate-500">
              Nenhuma sessão salva ainda para este filtro.
            </div>
          ) : (
            filtered.map((s) => (
              <button
                key={s.id}
                onClick={() => setSelectedId(s.id)}
                className={`w-full text-left p-2.5 rounded-xl border transition ${
                  selectedId === s.id
                    ? 'bg-sky-500/10 border-sky-400/35'
                    : 'bg-white/[0.02] border-white/[0.05] hover:bg-white/[0.05]'
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="text-[12px] font-semibold text-slate-100 truncate">{s.track}</span>
                  <span
                    className={`px-1.5 py-[1px] rounded border text-[9px] font-semibold shrink-0 ${
                      ENV_BADGE[s.environment] ?? ENV_BADGE.offline
                    }`}
                  >
                    {s.environment.replace('_', ' ')}
                  </span>
                </div>
                <div className="text-[10.5px] text-slate-400 truncate">{s.car}</div>
                <div className="mt-1 flex items-center justify-between text-[10.5px] text-slate-300 tabular">
                  <span>PB {fmtLap(s.best_lap_sec)}</span>
                  <span>{s.laps_completed}v · {s.incidents}x</span>
                </div>
              </button>
            ))
          )}
        </div>
      </section>

      {/* Detalhe da sessao */}
      <section className="col-span-8 panel-card p-4 flex flex-col gap-3 min-h-0 overflow-auto">
        {!detail ? (
          <div className="h-full flex items-center justify-center text-[13px] text-slate-500">
            Selecione uma sessão ao lado para ver KPIs, voltas, curvas e debriefing IA.
          </div>
        ) : (
          <>
            <div className="flex items-center justify-between gap-3">
              <div>
                <h2 className="text-[16px] font-semibold text-white">{detail.track}</h2>
                <p className="text-[11.5px] text-slate-400">{detail.car}</p>
              </div>
              <button
                onClick={requestDebrief}
                disabled={loadingDebrief}
                className="h-9 px-3.5 rounded-xl bg-sky-500 hover:bg-sky-400 disabled:opacity-50 text-slate-950 font-semibold text-[12px] flex items-center gap-1.5 transition"
              >
                <Sparkles className="w-3.5 h-3.5" />
                {loadingDebrief ? 'Analisando...' : 'Gerar Debriefing IA'}
              </button>
            </div>

            <div className="grid grid-cols-4 gap-2">
              <div className="rounded-xl bg-white/[0.03] border border-white/[0.06] p-3">
                <div className="panel-label">Melhor Volta</div>
                <div className="text-[18px] font-bold tabular text-sky-300 mt-1">{fmtLap(detail.kpis.best_lap_sec)}</div>
              </div>
              <div className="rounded-xl bg-white/[0.03] border border-white/[0.06] p-3">
                <div className="panel-label">Ritmo Limpo</div>
                <div className="text-[18px] font-bold tabular text-white mt-1">{fmtLap(detail.kpis.avg_clean_lap_sec)}</div>
              </div>
              <div className="rounded-xl bg-white/[0.03] border border-white/[0.06] p-3">
                <div className="panel-label">Consistência <span className="normal-case">σ</span></div>
                <div className="text-[18px] font-bold tabular text-emerald-300 mt-1">
                  {detail.kpis.consistency_sigma_sec !== null ? `${detail.kpis.consistency_sigma_sec.toFixed(3)}s` : '--'}
                </div>
              </div>
              <div className="rounded-xl bg-white/[0.03] border border-white/[0.06] p-3">
                <div className="panel-label">Ganho Est. / Inc.</div>
                <div className="text-[18px] font-bold tabular text-amber-300 mt-1">
                  {detail.kpis.potential_gain_total_sec.toFixed(2)}s · {detail.kpis.incidents}x
                </div>
              </div>
            </div>

            {debrief && (
              <div className="rounded-xl bg-sky-500/10 border border-sky-400/25 p-3.5 text-[12px] text-slate-100 whitespace-pre-line leading-relaxed">
                {debrief}
              </div>
            )}

            {/* Grafico SVG de voltas */}
            {cleanLaps.length >= 2 && (
              <div className="rounded-xl bg-[#0B0F14] border border-white/[0.05] p-3">
                <div className="panel-label mb-2">Evolução dos Tempos de Volta</div>
                <svg viewBox="0 0 600 120" className="w-full h-28 overflow-visible">
                  <polyline
                    fill="none"
                    stroke="#38bdf8"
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
                        fill={l.clean ? '#2fd675' : '#f59e0b'}
                      />
                    );
                  })}
                </svg>
              </div>
            )}

            {/* Tabela de curvas */}
            <div className="rounded-xl bg-[#0B0F14] border border-white/[0.05] p-3 overflow-auto">
              <div className="panel-label mb-2">Resumo por Curva (Apex & Saída)</div>
              {detail.corner_summary.length === 0 ? (
                <div className="text-[11.5px] text-slate-500">Sem zonas de curva salvas nesta sessão.</div>
              ) : (
                <table className="w-full text-[11.5px] tabular border-collapse">
                  <thead className="text-[9.5px] uppercase text-slate-500 border-b border-white/[0.06]">
                    <tr>
                      <th className="py-1.5 text-left">Curva</th>
                      <th className="py-1.5 text-right">Melhor</th>
                      <th className="py-1.5 text-right">Mediana</th>
                      <th className="py-1.5 text-right">Apex km/h</th>
                      <th className="py-1.5 text-right">Saída km/h</th>
                      <th className="py-1.5 text-right">Ganho Pot.</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.04]">
                    {detail.corner_summary.map((c, idx) => (
                      <tr key={idx}>
                        <td className="py-1.5 font-semibold text-slate-200">C{c.corner_id ?? idx + 1}</td>
                        <td className="py-1.5 text-right text-slate-300">{c.best_time_sec?.toFixed(2) ?? '--'}s</td>
                        <td className="py-1.5 text-right text-slate-400">{c.median_time_sec?.toFixed(2) ?? '--'}s</td>
                        <td className="py-1.5 text-right text-sky-300">{c.best_apex?.apex_kph?.toFixed(0) ?? '--'}</td>
                        <td className="py-1.5 text-right text-emerald-300">{c.best_exit?.exit_kph?.toFixed(0) ?? '--'}</td>
                        <td className="py-1.5 text-right font-semibold text-amber-300">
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
          </>
        )}
      </section>
    </div>
  );
};

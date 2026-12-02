import React, { useCallback, useEffect, useState } from 'react';
import { CheckCircle2, Gauge, Save, Sliders, XCircle } from 'lucide-react';
import StatusBadge from '../components/StatusBadge';
import { api } from '../services/api';
import { formatLocalTime } from '../services/time';

export default function SchedulerPage() {
  const [data, setData] = useState(null);
  const [weights, setWeights] = useState({ cpu: 0.35, memory: 0.25, load: 0.25, reliability: 0.15 });
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const loadStatus = useCallback(async () => {
    try {
      const res = await api.scheduler.status();
      setData(res);
      setWeights(res.weights);
      setError('');
    } catch (err) {
      setError(err.message || 'Failed to load scheduler status');
    }
  }, []);

  useEffect(() => {
    loadStatus();
    const timer = setInterval(loadStatus, 4000);
    return () => clearInterval(timer);
  }, [loadStatus]);

  const handleSaveWeights = async (e) => {
    e.preventDefault();
    setSaving(true);
    setMessage('');
    setError('');
    try {
      const res = await api.scheduler.updateWeights({
        weight_cpu: Number(weights.cpu),
        weight_memory: Number(weights.memory),
        weight_load: Number(weights.load),
        weight_reliability: Number(weights.reliability),
      });
      setWeights(res.weights);
      setMessage('Scheduler weights normalized and applied.');
      await loadStatus();
    } catch (err) {
      setError(err.message || 'Could not update weights');
    } finally {
      setSaving(false);
    }
  };

  const evaluations = data?.worker_evaluations || [];
  const history = data?.scheduling_history || [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-white">Smart Scheduler</h1>
        <p className="text-sm text-slate-400">
          Transparent weighted capacity scoring, worker eligibility filtering, and chunk assignment rationale.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3.5 text-xs text-rose-300">
          {error}
        </div>
      )}
      {message && (
        <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 p-3.5 text-xs text-emerald-300">
          {message}
        </div>
      )}

      {/* Weighted Scoring Formula & Sliders */}
      <form onSubmit={handleSaveWeights} className="glass-panel rounded-xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-3">
          <div className="flex items-center gap-2">
            <Sliders className="h-4 w-4 text-purple-400" />
            <h2 className="text-sm font-semibold text-white">Weighted Scoring Policy</h2>
          </div>
          <span className="font-mono text-[11px] text-slate-400">
            Score = w_cpu·CPU + w_mem·RAM + w_load·Headroom + w_rel·Reliability
          </span>
        </div>

        <div className="mt-4 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { key: 'cpu', label: 'CPU Availability Weight', color: 'accent-blue-500' },
            { key: 'memory', label: 'Available Memory Weight', color: 'accent-purple-500' },
            { key: 'load', label: 'Current Workload Weight', color: 'accent-emerald-500' },
            { key: 'reliability', label: 'Reliability & Latency Weight', color: 'accent-amber-500' },
          ].map((item) => (
            <div key={item.key} className="rounded-lg border border-slate-800 bg-[#080B14]/70 p-3.5">
              <div className="flex items-center justify-between text-xs mb-2">
                <span className="text-slate-300">{item.label}</span>
                <span className="font-mono font-bold text-white">{Number(weights[item.key]).toFixed(2)}</span>
              </div>
              <input
                type="range"
                min="0"
                max="1"
                step="0.05"
                value={weights[item.key]}
                onChange={(e) => setWeights({ ...weights, [item.key]: parseFloat(e.target.value) })}
                className={`w-full ${item.color}`}
              />
            </div>
          ))}
        </div>

        <div className="mt-4 flex justify-end">
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white hover:bg-blue-500 disabled:opacity-50"
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? 'Applying...' : 'Normalize & Save Weights'}
          </button>
        </div>
      </form>

      {/* Live Worker Eligibility & Capacity Scoring */}
      <div className="glass-panel rounded-xl p-5">
        <div className="mb-4 flex items-center gap-2">
          <Gauge className="h-4 w-4 text-blue-400" />
          <h2 className="text-sm font-semibold text-white">Live Worker Eligibility & Capacity Scoring</h2>
        </div>

        {evaluations.length === 0 ? (
          <p className="py-8 text-center text-xs text-slate-500">
            No registered worker nodes to evaluate yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 font-mono text-[11px] text-slate-400">
                <tr>
                  <th className="py-2.5 pr-4">Worker</th>
                  <th className="py-2.5 pr-4">Status</th>
                  <th className="py-2.5 pr-4">Eligible</th>
                  <th className="py-2.5 pr-4">Score</th>
                  <th className="py-2.5 pr-4">Weighted Breakdown (CPU / RAM / Load / Rel)</th>
                  <th className="py-2.5">Evaluation Reason</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {evaluations.map((ev) => (
                  <tr key={ev.worker_id} className="hover:bg-slate-800/30">
                    <td className="py-3 pr-4">
                      <p className="font-semibold text-slate-100">{ev.device_name}</p>
                      <p className="font-mono text-[10px] text-slate-500">{ev.worker_id}</p>
                    </td>
                    <td className="py-3 pr-4">
                      <StatusBadge status={ev.status} />
                    </td>
                    <td className="py-3 pr-4">
                      {ev.eligible ? (
                        <span className="inline-flex items-center gap-1 text-emerald-400 font-medium">
                          <CheckCircle2 className="h-3.5 w-3.5" /> Yes
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 text-rose-400 font-medium">
                          <XCircle className="h-3.5 w-3.5" /> No
                        </span>
                      )}
                    </td>
                    <td className="py-3 pr-4 font-mono text-sm font-bold text-blue-400">
                      {ev.score.toFixed(3)}
                    </td>
                    <td className="py-3 pr-4 font-mono text-[11px] text-slate-300">
                      {ev.breakdown?.weighted
                        ? `${ev.breakdown.weighted.cpu.toFixed(2)} / ${ev.breakdown.weighted.memory.toFixed(2)} / ${ev.breakdown.weighted.load.toFixed(2)} / ${ev.breakdown.weighted.reliability.toFixed(2)}`
                        : '—'}
                    </td>
                    <td className="py-3 text-[11px] text-slate-300 max-w-md">{ev.reason}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Scheduling History */}
      <div className="glass-panel rounded-xl p-5">
        <h2 className="mb-4 text-sm font-semibold text-white">Recent Scheduling Decisions</h2>
        <div className="max-h-96 space-y-2.5 overflow-y-auto pr-1">
          {history.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-500">No scheduling assignments recorded yet.</p>
          ) : (
            history.map((h) => (
              <div key={h.id} className="rounded-lg border border-slate-800 bg-[#080B14]/70 p-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="font-mono text-[11px]">
                    <span className="text-blue-400 font-semibold">{h.worker_name}</span>
                    <span className="mx-2 text-slate-600">•</span>
                    <span className="text-slate-300">
                      {h.task_id} / {h.chunk_id}
                    </span>
                    <span className="mx-2 text-slate-600">•</span>
                    <span className="text-purple-300">Score {h.scheduler_score.toFixed(3)}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={h.status} showDot={false} />
                    <span className="font-mono text-[10px] text-slate-500">
                      {formatLocalTime(h.assigned_at)}
                    </span>
                  </div>
                </div>
                <p className="mt-1.5 text-slate-300">{h.selection_reason}</p>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}

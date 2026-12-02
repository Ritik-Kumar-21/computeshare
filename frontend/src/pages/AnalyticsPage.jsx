import React, { useCallback, useEffect, useState } from 'react';
import {
  BarChart3,
  CheckCircle2,
  Cpu,
  Gauge,
  Play,
  ShieldCheck,
  Zap,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import MetricCard from '../components/MetricCard';
import StatusBadge from '../components/StatusBadge';
import { api } from '../services/api';

const BENCHMARK_CONFIGS = {
  prime_count: {
    label: 'Prime Sieve (1..6,000,000)',
    params: { start: 1, end: 6000000 },
  },
  summation: {
    label: 'Power Summation (1..10,000,000, i²)',
    params: { start: 1, end: 10000000, power: 2 },
  },
  matrix_multiply: {
    label: 'Matrix Multiplication (260×260 × 4 rounds)',
    params: { size: 260, seed_a: 42, seed_b: 1337, rounds: 4 },
  },
  numerical_simulation: {
    label: 'Monte Carlo Pi (24,000,000 samples)',
    params: { simulation_type: 'monte_carlo_pi', iterations: 24000000, seed: 2026 },
  },
};

export default function AnalyticsPage() {
  const [data, setData] = useState(null);
  const [benchType, setBenchType] = useState('summation');
  const [running, setRunning] = useState(false);
  const [error, setError] = useState('');

  const loadPerformance = useCallback(async () => {
    try {
      const res = await api.analytics.performance();
      setData(res);
      setError('');
    } catch (err) {
      setError(err.message || 'Failed to load performance analytics');
    }
  }, []);

  useEffect(() => {
    loadPerformance();
  }, [loadPerformance]);

  const handleRunBenchmark = async () => {
    setRunning(true);
    setError('');
    try {
      await api.analytics.runBenchmark({
        task_type: benchType,
        parameters: BENCHMARK_CONFIGS[benchType].params,
      });
      await loadPerformance();
    } catch (err) {
      setError(err.message || 'Benchmark execution failed');
    } finally {
      setRunning(false);
    }
  };

  const benchmarks = data?.benchmarks || [];
  const latest = benchmarks[0] || null;
  const verification = data?.verification || { verified: 0, rejected: 0, pending: 0, independently_recomputed: 0, recent_results: [] };
  const contributions = data?.worker_contributions || [];

  const comparisonChartData = benchmarks
    .slice(0, 8)
    .reverse()
    .map((b, i) => ({
      name: `#${i + 1} ${b.task_type.split('_')[0]}`,
      Single: b.single_device_time_ms,
      Distributed: b.distributed_time_ms,
      speedup: b.speedup,
    }));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Performance Analytics</h1>
          <p className="text-sm text-slate-400">
            Live single-device vs distributed cluster benchmarking with genuine measured speedup &amp; result verification.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <select
            value={benchType}
            onChange={(e) => setBenchType(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#111827] px-3 py-2 text-xs text-white"
          >
            {Object.entries(BENCHMARK_CONFIGS).map(([k, v]) => (
              <option key={k} value={k}>
                {v.label}
              </option>
            ))}
          </select>

          <button
            onClick={handleRunBenchmark}
            disabled={running}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-blue-500 disabled:opacity-50"
          >
            <Play className="h-3.5 w-3.5" />
            {running ? 'Running Live Benchmark...' : 'Run Live Benchmark'}
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3.5 text-xs text-rose-300">
          {error}
        </div>
      )}

      {/* Latest Benchmark KPIs */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <MetricCard
          title="Single-Device Time"
          value={latest ? `${latest.single_device_time_ms.toFixed(1)} ms` : '—'}
          subtitle="Sequential baseline"
          icon={Cpu}
          accent="purple"
        />
        <MetricCard
          title="Distributed Time"
          value={latest ? `${latest.distributed_time_ms.toFixed(1)} ms` : '—'}
          subtitle={latest ? `Across ${latest.worker_count} worker(s)` : 'Run benchmark'}
          icon={Zap}
          accent="blue"
        />
        <MetricCard
          title="Measured Speedup"
          value={latest ? `${latest.speedup.toFixed(2)}×` : '—'}
          subtitle="T_single / T_distributed"
          icon={Gauge}
          accent="emerald"
        />
        <MetricCard
          title="Parallel Efficiency"
          value={latest ? `${(latest.parallel_efficiency * 100).toFixed(1)}%` : '—'}
          subtitle="Speedup / Workers"
          icon={BarChart3}
          accent="blue"
        />
        <MetricCard
          title="Integrity Match"
          value={latest ? (latest.results_match ? 'EXACT MATCH' : 'MISMATCH') : '—'}
          subtitle={latest ? `${latest.throughput_chunks_per_sec} chunks/s` : 'SHA-256 verified'}
          icon={ShieldCheck}
          accent={latest && !latest.results_match ? 'rose' : 'emerald'}
        />
      </div>

      {/* Charts */}
      <div className="grid gap-5 lg:grid-cols-2">
        <div className="glass-panel min-w-0 rounded-xl p-5">
          <h2 className="text-sm font-semibold text-white">Single-Device vs Distributed Execution Time (ms)</h2>
          <p className="mb-4 text-xs text-slate-400">Lower is faster • Real wall-clock measurements</p>
          <div className="h-64">
            {comparisonChartData.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={comparisonChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="name" stroke="#64748B" tick={{ fontSize: 10 }} />
                  <YAxis stroke="#64748B" tick={{ fontSize: 10 }} />
                  <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#334155', fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="Single" name="Single Computer (ms)" fill="#8B5CF6" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="Distributed" name="Distributed Cluster (ms)" fill="#10B981" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-slate-800 text-xs text-slate-500">
                Click &ldquo;Run Live Benchmark&rdquo; with online workers to measure speedup
              </div>
            )}
          </div>
        </div>

        {/* Worker Contribution Statistics */}
        <div className="glass-panel min-w-0 rounded-xl p-5">
          <h2 className="text-sm font-semibold text-white">Worker Contribution Statistics</h2>
          <p className="mb-4 text-xs text-slate-400">Cumulative chunks completed vs failed/rejected per node</p>
          <div className="h-64">
            {contributions.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={contributions}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="device_name" stroke="#64748B" tick={{ fontSize: 10 }} />
                  <YAxis allowDecimals={false} stroke="#64748B" tick={{ fontSize: 10 }} />
                  <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#334155', fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="completed_chunks" name="Completed Chunks" fill="#3B82F6" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="failed_chunks" name="Failed Chunks" fill="#F43F5E" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-slate-800 text-xs text-slate-500">
                No worker contribution records yet
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Result Verification Summary */}
      <div className="glass-panel rounded-xl p-5">
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-800 pb-3">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 text-emerald-400" />
            <h2 className="text-sm font-semibold text-white">Result Verification Summary</h2>
          </div>
          <div className="flex flex-wrap gap-3 font-mono text-xs">
            <span className="rounded border border-emerald-500/30 bg-emerald-500/10 px-2.5 py-1 text-emerald-300">
              Verified: {verification.verified}
            </span>
            <span className="rounded border border-blue-500/30 bg-blue-500/10 px-2.5 py-1 text-blue-300">
              Recomputed: {verification.independently_recomputed}
            </span>
            <span className="rounded border border-rose-500/30 bg-rose-500/10 px-2.5 py-1 text-rose-300">
              Rejected: {verification.rejected}
            </span>
            <span className="rounded border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 text-amber-300">
              Pending: {verification.pending}
            </span>
          </div>
        </div>

        <div className="mt-4 max-h-60 overflow-y-auto">
          {verification.recent_results.length === 0 ? (
            <p className="py-6 text-center text-xs text-slate-500">No chunk results submitted yet.</p>
          ) : (
            <table className="w-full text-left text-xs">
              <thead className="font-mono text-[11px] text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Task / Chunk</th>
                  <th className="py-2 pr-3">Worker</th>
                  <th className="py-2 pr-3">Method</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {verification.recent_results.map((r) => (
                  <tr key={r.id}>
                    <td className="py-2 pr-3 font-mono text-[11px] text-slate-200">
                      {r.task_id} / {r.chunk_id}
                    </td>
                    <td className="py-2 pr-3 font-mono text-[11px] text-blue-300">{r.worker_id}</td>
                    <td className="py-2 pr-3 font-mono text-[11px] text-slate-400">{r.verification_method}</td>
                    <td className="py-2 pr-3">
                      <StatusBadge status={r.verification_status} showDot={false} />
                    </td>
                    <td className="py-2 text-[11px] text-slate-300">{r.verification_notes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {/* Benchmark History Table */}
      <div className="glass-panel rounded-xl p-5">
        <h2 className="mb-3 text-sm font-semibold text-white">Benchmark Reports History</h2>
        {benchmarks.length === 0 ? (
          <p className="py-6 text-center text-xs text-slate-500">No benchmark reports recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 font-mono text-[11px] text-slate-400">
                <tr>
                  <th className="py-2 pr-4">Workload</th>
                  <th className="py-2 pr-4">Workers</th>
                  <th className="py-2 pr-4">Single (ms)</th>
                  <th className="py-2 pr-4">Distributed (ms)</th>
                  <th className="py-2 pr-4">Speedup</th>
                  <th className="py-2 pr-4">Efficiency</th>
                  <th className="py-2 pr-4">Throughput</th>
                  <th className="py-2">Notes</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {benchmarks.map((b) => (
                  <tr key={b.id}>
                    <td className="py-2.5 pr-4 font-mono text-slate-100">{b.task_type}</td>
                    <td className="py-2.5 pr-4 font-mono text-slate-300">{b.worker_count}</td>
                    <td className="py-2.5 pr-4 font-mono text-purple-300">{b.single_device_time_ms.toFixed(1)}</td>
                    <td className="py-2.5 pr-4 font-mono text-emerald-300">{b.distributed_time_ms.toFixed(1)}</td>
                    <td className="py-2.5 pr-4 font-mono font-bold text-blue-400">{b.speedup.toFixed(2)}×</td>
                    <td className="py-2.5 pr-4 font-mono text-slate-200">{(b.parallel_efficiency * 100).toFixed(1)}%</td>
                    <td className="py-2.5 pr-4 font-mono text-slate-300">{b.throughput_chunks_per_sec} ch/s</td>
                    <td className="py-2.5 text-[11px] text-slate-400">{b.notes}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}

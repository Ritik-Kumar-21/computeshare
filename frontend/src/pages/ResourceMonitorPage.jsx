import React, { useCallback, useEffect, useState } from 'react';
import { Cpu, HardDrive, Radio } from 'lucide-react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import StatusBadge from '../components/StatusBadge';
import { useWebSocket } from '../hooks/useWebSocket';
import { api } from '../services/api';

const PALETTE = ['#3B82F6', '#8B5CF6', '#10B981', '#F59E0B', '#EC4899', '#06B6D4'];

export default function ResourceMonitorPage() {
  const [data, setData] = useState({ workers: [], history_by_worker: {} });
  const [selectedWorker, setSelectedWorker] = useState('all');
  const [error, setError] = useState('');

  const loadResources = useCallback(async () => {
    try {
      const res = await api.analytics.resources();
      setData(res);
      setError('');
    } catch (err) {
      setError(err.message || 'Failed to fetch live telemetry');
    }
  }, []);

  useEffect(() => {
    loadResources();
    const timer = setInterval(loadResources, 3000);
    return () => clearInterval(timer);
  }, [loadResources]);

  const { connected } = useWebSocket('workers', useCallback((msg) => {
    if (msg?.event && msg.event !== 'connected') {
      loadResources();
    }
  }, [loadResources]));

  const workers = data.workers || [];
  const activeWorkersForChart =
    selectedWorker === 'all' ? workers : workers.filter((w) => w.id === selectedWorker);

  // Merge timestamps across selected workers for Recharts multi-line view
  const mergedCpuSeries = [];
  const timeBuckets = new Map();
  activeWorkersForChart.forEach((w) => {
    const pts = data.history_by_worker[w.id] || [];
    pts.forEach((pt) => {
      if (!timeBuckets.has(pt.time)) {
        timeBuckets.set(pt.time, { time: pt.time });
      }
      const row = timeBuckets.get(pt.time);
      row[`cpu_${w.id}`] = pt.cpu;
      row[`mem_${w.id}`] = pt.memory;
    });
  });
  Array.from(timeBuckets.values())
    .slice(-28)
    .forEach((r) => mergedCpuSeries.push(r));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Live Resource Monitor</h1>
          <p className="text-sm text-slate-400">
            WebSocket-synchronized CPU, memory, active workload, and heartbeat telemetry across every worker node.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <span
            className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-mono text-xs ${
              connected
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-400'
                : 'border-amber-500/30 bg-amber-500/10 text-amber-300'
            }`}
          >
            <Radio className="h-3.5 w-3.5" />
            {connected ? 'STREAMING LIVE' : 'SYNCING'}
          </span>

          <select
            value={selectedWorker}
            onChange={(e) => setSelectedWorker(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#111827] px-3 py-1.5 text-xs text-white"
          >
            <option value="all">All Workers</option>
            {workers.map((w) => (
              <option key={w.id} value={w.id}>
                {w.device_name} ({w.status})
              </option>
            ))}
          </select>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3.5 text-xs text-rose-300">
          {error}
        </div>
      )}

      {/* Per-Worker Telemetry Strip */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {workers.length === 0 ? (
          <div className="col-span-full glass-panel rounded-xl p-8 text-center text-sm text-slate-400">
            No worker nodes registered yet. Connect worker agents to view live CPU and memory curves.
          </div>
        ) : (
          workers.map((w) => (
            <div key={w.id} className="glass-panel rounded-xl p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-white">{w.device_name}</p>
                  <p className="font-mono text-[10px] text-slate-400">
                    {w.cpu_cores} cores • {w.active_chunks_count}/{w.max_concurrent_chunks} chunks
                  </p>
                </div>
                <StatusBadge status={w.status} />
              </div>

              <div>
                <div className="flex justify-between text-xs mb-1">
                  <span className="flex items-center gap-1 text-slate-400">
                    <Cpu className="h-3 w-3 text-blue-400" /> CPU
                  </span>
                  <span className="font-mono text-slate-200">{w.cpu_utilization.toFixed(1)}%</span>
                </div>
                <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden">
                  <div className="h-full bg-blue-500 transition-all" style={{ width: `${w.cpu_utilization}%` }} />
                </div>
              </div>

              <div>
                <div className="flex justify-between text-xs mb-1">
                  <span className="flex items-center gap-1 text-slate-400">
                    <HardDrive className="h-3 w-3 text-purple-400" /> Memory
                  </span>
                  <span className="font-mono text-slate-200">
                    {w.memory_utilization.toFixed(1)}% ({(w.available_memory_mb / 1024).toFixed(1)}GB free)
                  </span>
                </div>
                <div className="h-1.5 rounded-full bg-slate-800 overflow-hidden">
                  <div className="h-full bg-purple-500 transition-all" style={{ width: `${w.memory_utilization}%` }} />
                </div>
              </div>
            </div>
          ))
        )}
      </div>

      {/* Historical Multi-Worker Charts */}
      <div className="grid gap-5 lg:grid-cols-2">
        <div className="glass-panel min-w-0 rounded-xl p-5">
          <h2 className="text-sm font-semibold text-white">Historical CPU Utilization per Worker</h2>
          <p className="mb-4 text-xs text-slate-400">Live percentage across active heartbeat windows</p>
          <div className="h-72">
            {mergedCpuSeries.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={mergedCpuSeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="time" stroke="#64748B" tick={{ fontSize: 10 }} />
                  <YAxis domain={[0, 100]} stroke="#64748B" tick={{ fontSize: 10 }} />
                  <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#334155', fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  {activeWorkersForChart.map((w, i) => (
                    <Line
                      key={w.id}
                      type="monotone"
                      dataKey={`cpu_${w.id}`}
                      name={w.device_name}
                      stroke={PALETTE[i % PALETTE.length]}
                      strokeWidth={2}
                      dot={false}
                      connectNulls
                    />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-slate-800 text-xs text-slate-500">
                Waiting for worker telemetry history
              </div>
            )}
          </div>
        </div>

        <div className="glass-panel min-w-0 rounded-xl p-5">
          <h2 className="text-sm font-semibold text-white">Historical Memory Utilization per Worker</h2>
          <p className="mb-4 text-xs text-slate-400">RAM consumption % sampled by psutil agents</p>
          <div className="h-72">
            {mergedCpuSeries.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={mergedCpuSeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                  <XAxis dataKey="time" stroke="#64748B" tick={{ fontSize: 10 }} />
                  <YAxis domain={[0, 100]} stroke="#64748B" tick={{ fontSize: 10 }} />
                  <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#334155', fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  {activeWorkersForChart.map((w, i) => (
                    <Line
                      key={w.id}
                      type="monotone"
                      dataKey={`mem_${w.id}`}
                      name={w.device_name}
                      stroke={PALETTE[(i + 2) % PALETTE.length]}
                      strokeWidth={2}
                      dot={false}
                      connectNulls
                    />
                  ))}
                </LineChart>
              </ResponsiveContainer>
            ) : (
              <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-slate-800 text-xs text-slate-500">
                Waiting for worker telemetry history
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

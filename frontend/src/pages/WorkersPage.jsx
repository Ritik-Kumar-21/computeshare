import React, { useCallback, useEffect, useState } from 'react';
import {
  Cpu,
  HardDrive,
  PowerOff,
  RefreshCw,
  Server,
  Terminal,
  X,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import EnrollmentBanner from '../components/EnrollmentBanner';
import StatusBadge from '../components/StatusBadge';
import { useWebSocket } from '../hooks/useWebSocket';
import { api } from '../services/api';
import { formatLocalTime } from '../services/time';

export default function WorkersPage() {
  const [workers, setWorkers] = useState([]);
  const [filter, setFilter] = useState('all');
  const [loading, setLoading] = useState(true);
  const [enrollData, setEnrollData] = useState(null);
  const [selectedDetail, setSelectedDetail] = useState(null);
  const [error, setError] = useState('');

  const loadWorkers = useCallback(async () => {
    try {
      const list = await api.workers.list();
      setWorkers(list);
      setError('');
    } catch (err) {
      setError(err.message || 'Failed to load worker nodes');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadWorkers();
    const t = setInterval(loadWorkers, 4000);
    return () => clearInterval(t);
  }, [loadWorkers]);

  useWebSocket('workers', useCallback((msg) => {
    if (msg?.event && msg.event !== 'connected') {
      loadWorkers();
    }
  }, [loadWorkers]));

  const handleGenerateToken = async () => {
    try {
      const res = await api.auth.createEnrollmentToken();
      setEnrollData(res);
    } catch (err) {
      setError(err.message || 'Could not generate enrollment token');
    }
  };

  const handleInspect = async (workerId) => {
    try {
      const detail = await api.workers.get(workerId);
      setSelectedDetail(detail);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDisconnect = async (workerId) => {
    try {
      await api.workers.disconnect(workerId);
      await loadWorkers();
      if (selectedDetail?.worker?.id === workerId) {
        const refreshed = await api.workers.get(workerId);
        setSelectedDetail(refreshed);
      }
    } catch (err) {
      setError(err.message);
    }
  };

  const filtered = workers.filter((w) => {
    if (filter === 'all') return true;
    if (filter === 'active') return ['online', 'idle', 'busy'].includes(w.status);
    return w.status === filter;
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Worker Nodes</h1>
          <p className="text-sm text-slate-400">
            Manage authorized compute nodes, inspect hardware capacity, and generate secure enrollment tokens.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={loadWorkers}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-[#111827] px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
          <button
            onClick={handleGenerateToken}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-blue-500"
          >
            <Terminal className="h-3.5 w-3.5" />
            Connect Worker Node
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3.5 text-xs text-rose-300">
          {error}
        </div>
      )}

      <EnrollmentBanner enrollData={enrollData} onClose={() => setEnrollData(null)} />

      {/* Filter Tabs */}
      <div className="flex flex-wrap gap-2">
        {['all', 'active', 'busy', 'idle', 'offline', 'error'].map((tab) => (
          <button
            key={tab}
            onClick={() => setFilter(tab)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium capitalize transition ${
              filter === tab
                ? 'bg-blue-600 text-white'
                : 'border border-slate-800 bg-[#111827] text-slate-400 hover:text-white'
            }`}
          >
            {tab}
          </button>
        ))}
      </div>

      {/* Worker Cards */}
      {loading && workers.length === 0 ? (
        <div className="glass-panel rounded-xl p-10 text-center text-sm text-slate-400">
          Loading worker registry...
        </div>
      ) : filtered.length === 0 ? (
        <div className="glass-panel rounded-xl p-10 text-center">
          <Server className="mx-auto h-8 w-8 text-slate-500" />
          <p className="mt-3 text-sm font-medium text-slate-300">No worker nodes match this filter</p>
          <p className="mt-1 text-xs text-slate-500">
            Click &ldquo;Connect Worker Node&rdquo; above to generate an enrollment command and attach workers.
          </p>
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {filtered.map((w) => (
            <div key={w.id} className="glass-panel rounded-xl p-5 flex flex-col justify-between">
              <div>
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <h3 className="text-base font-semibold text-white">{w.device_name}</h3>
                    <p className="font-mono text-[11px] text-slate-400">
                      {w.id} • {w.os_name} ({w.architecture || 'x64'})
                    </p>
                  </div>
                  <StatusBadge status={w.status} />
                </div>

                <div className="mt-4 grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-lg border border-slate-800 bg-[#080B14]/70 p-2.5">
                    <div className="flex items-center justify-between text-slate-400">
                      <span className="flex items-center gap-1">
                        <Cpu className="h-3.5 w-3.5 text-blue-400" />
                        CPU ({w.cpu_cores}c)
                      </span>
                      <span className="font-mono font-semibold text-white">{w.cpu_utilization.toFixed(1)}%</span>
                    </div>
                    <div className="mt-1.5 h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
                      <div
                        className="h-full bg-blue-500 transition-all"
                        style={{ width: `${Math.min(100, w.cpu_utilization)}%` }}
                      />
                    </div>
                  </div>

                  <div className="rounded-lg border border-slate-800 bg-[#080B14]/70 p-2.5">
                    <div className="flex items-center justify-between text-slate-400">
                      <span className="flex items-center gap-1">
                        <HardDrive className="h-3.5 w-3.5 text-purple-400" />
                        RAM
                      </span>
                      <span className="font-mono font-semibold text-white">{w.memory_utilization.toFixed(1)}%</span>
                    </div>
                    <div className="mt-1.5 h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
                      <div
                        className="h-full bg-purple-500 transition-all"
                        style={{ width: `${Math.min(100, w.memory_utilization)}%` }}
                      />
                    </div>
                  </div>
                </div>

                <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400 font-mono">
                  <span>Free: {(w.available_memory_mb / 1024).toFixed(2)} GB</span>
                  <span>
                    Active: {w.active_chunks_count}/{w.max_concurrent_chunks}
                  </span>
                  <span>Done: {w.completed_chunks_count}</span>
                  <span>Rel: {(w.reliability_score * 100).toFixed(0)}%</span>
                </div>
                <p className="mt-2 font-mono text-[10px] text-slate-500">
                  Last heartbeat: {formatLocalTime(w.last_heartbeat_at)}
                </p>
              </div>

              <div className="mt-4 flex items-center gap-2 border-t border-slate-800/80 pt-3">
                <button
                  onClick={() => handleInspect(w.id)}
                  className="flex-1 rounded-lg border border-slate-700 bg-slate-900 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
                >
                  Inspect Telemetry
                </button>
                {w.status !== 'offline' && (
                  <button
                    onClick={() => handleDisconnect(w.id)}
                    className="inline-flex items-center gap-1 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-1.5 text-xs font-medium text-rose-300 hover:bg-rose-500/20"
                  >
                    <PowerOff className="h-3.5 w-3.5" />
                    Disconnect
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Detail Modal */}
      {selectedDetail && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
          <div className="max-h-[90vh] w-full max-w-3xl overflow-y-auto rounded-2xl border border-slate-700 bg-[#111827] p-6 shadow-2xl">
            <div className="flex items-start justify-between gap-4 border-b border-slate-800 pb-4">
              <div>
                <div className="flex items-center gap-2.5">
                  <h2 className="text-lg font-bold text-white">{selectedDetail.worker.device_name}</h2>
                  <StatusBadge status={selectedDetail.worker.status} />
                </div>
                <p className="mt-1 font-mono text-xs text-slate-400">
                  {selectedDetail.worker.id} • {selectedDetail.worker.device_identifier} •{' '}
                  {selectedDetail.worker.os_name} {selectedDetail.worker.os_version}
                </p>
              </div>
              <button
                onClick={() => setSelectedDetail(null)}
                className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="mt-5">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Recent Heartbeat Telemetry
              </h3>
              <div className="mt-3 h-52 rounded-xl border border-slate-800 bg-[#080B14] p-3">
                {selectedDetail.recent_heartbeats.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart
                      data={selectedDetail.recent_heartbeats.map((h) => ({
                        time: formatLocalTime(h.recorded_at),
                        cpu: h.cpu_utilization,
                        mem: h.memory_utilization,
                      }))}
                    >
                      <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                      <XAxis dataKey="time" stroke="#64748B" tick={{ fontSize: 10 }} />
                      <YAxis domain={[0, 100]} stroke="#64748B" tick={{ fontSize: 10 }} />
                      <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#334155', fontSize: 12 }} />
                      <Area type="monotone" dataKey="cpu" name="CPU %" stroke="#3B82F6" fill="#3B82F6" fillOpacity={0.2} />
                      <Area type="monotone" dataKey="mem" name="RAM %" stroke="#8B5CF6" fill="#8B5CF6" fillOpacity={0.15} />
                    </AreaChart>
                  </ResponsiveContainer>
                ) : (
                  <div className="flex h-full items-center justify-center text-xs text-slate-500">
                    No heartbeat samples stored yet
                  </div>
                )}
              </div>
            </div>

            <div className="mt-5">
              <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
                Recent Scheduling Decisions
              </h3>
              <div className="mt-2 space-y-2">
                {selectedDetail.recent_assignments.length === 0 ? (
                  <p className="text-xs text-slate-500">No chunks assigned to this worker yet.</p>
                ) : (
                  selectedDetail.recent_assignments.map((a) => (
                    <div key={a.id} className="rounded-lg border border-slate-800 bg-[#080B14] p-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-blue-300">
                          {a.task_id} • {a.chunk_id}
                        </span>
                        <StatusBadge status={a.status} showDot={false} />
                      </div>
                      <p className="mt-1 text-slate-300">{a.selection_reason}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

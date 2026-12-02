import React, { useCallback, useEffect, useState } from 'react';
import { History, RefreshCw } from 'lucide-react';
import StatusBadge from '../components/StatusBadge';
import { useWebSocket } from '../hooks/useWebSocket';
import { api } from '../services/api';
import { formatLocalDateTime } from '../services/time';

const EVENT_TYPES = [
  { value: '', label: 'All Event Types' },
  { value: 'failure_recovery', label: 'Failure Recovery' },
  { value: 'verification_verified', label: 'Verification Passed' },
  { value: 'verification_rejected', label: 'Verification Rejected' },
  { value: 'worker_registered', label: 'Worker Registered' },
  { value: 'worker_offline', label: 'Worker Offline' },
  { value: 'task_created', label: 'Task Created' },
  { value: 'chunk_assigned', label: 'Chunk Assigned' },
  { value: 'task_completed', label: 'Task Completed' },
  { value: 'benchmark_completed', label: 'Benchmark Completed' },
];

export default function ActivityPage() {
  const [logs, setLogs] = useState([]);
  const [eventType, setEventType] = useState('');
  const [severity, setSeverity] = useState('');
  const [error, setError] = useState('');

  const loadLogs = useCallback(async () => {
    try {
      const res = await api.activity.list({
        event_type: eventType || undefined,
        severity: severity || undefined,
        limit: 150,
      });
      setLogs(res);
      setError('');
    } catch (err) {
      setError(err.message || 'Failed to load activity history');
    }
  }, [eventType, severity]);

  useEffect(() => {
    loadLogs();
  }, [loadLogs]);

  useWebSocket('dashboard', useCallback((msg) => {
    if (msg?.event === 'activity_event') {
      loadLogs();
    }
  }, [loadLogs]));

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Activity History</h1>
          <p className="text-sm text-slate-400">
            Audit timeline of worker lifecycle events, task scheduling, verification checks, and failure recoveries.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <select
            value={eventType}
            onChange={(e) => setEventType(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#111827] px-3 py-1.5 text-xs text-white"
          >
            {EVENT_TYPES.map((t) => (
              <option key={t.value} value={t.value}>
                {t.label}
              </option>
            ))}
          </select>

          <select
            value={severity}
            onChange={(e) => setSeverity(e.target.value)}
            className="rounded-lg border border-slate-700 bg-[#111827] px-3 py-1.5 text-xs text-white"
          >
            <option value="">All Severities</option>
            <option value="info">Info</option>
            <option value="success">Success</option>
            <option value="warning">Warning</option>
            <option value="error">Error</option>
          </select>

          <button
            onClick={loadLogs}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-[#111827] px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-slate-800"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3.5 text-xs text-rose-300">
          {error}
        </div>
      )}

      <div className="glass-panel rounded-xl p-5">
        {logs.length === 0 ? (
          <div className="py-12 text-center">
            <History className="mx-auto h-8 w-8 text-slate-500" />
            <p className="mt-2 text-sm text-slate-400">No matching activity events found.</p>
          </div>
        ) : (
          <div className="space-y-2.5">
            {logs.map((ev) => (
              <div
                key={ev.id}
                className="flex flex-col gap-1.5 rounded-xl border border-slate-800/80 bg-[#080B14]/80 p-3.5 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <StatusBadge status={ev.severity} showDot={false} />
                    <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[10px] text-slate-300">
                      {ev.event_type}
                    </span>
                    <span className="font-mono text-[10px] text-slate-500">
                      actor={ev.actor_type}
                      {ev.target_id ? ` • target=${ev.target_id}` : ''}
                    </span>
                  </div>
                  <p className="text-xs text-slate-200">{ev.message}</p>
                </div>

                <span className="shrink-0 font-mono text-[11px] text-slate-500">
                  {formatLocalDateTime(ev.created_at)}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

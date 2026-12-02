import React from 'react';
import { Link } from 'react-router-dom';
import { Layers } from 'lucide-react';
import StatusBadge from '../components/StatusBadge';

export default function TaskProgressPanel({ tasks }) {
  return (
    <div className="glass-panel min-w-0 rounded-xl p-5 lg:col-span-7">
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Layers className="h-4 w-4 text-blue-400" />
          <h2 className="text-sm font-semibold text-white">Task Execution &amp; Active Progress</h2>
        </div>
        <Link to="/tasks" className="text-xs font-medium text-blue-400 hover:text-blue-300">
          Manage Tasks →
        </Link>
      </div>

      <div className="space-y-3">
        {tasks.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-800 p-8 text-center text-xs text-slate-500">
            No tasks executed yet. Submit a distributed task in the Task Manager.
          </div>
        ) : (
          tasks.map((t) => (
            <div
              key={t.id}
              className="rounded-lg border border-slate-800/90 bg-[#080B14]/80 p-3.5 transition hover:border-slate-700"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium text-slate-100">{t.title}</p>
                  <p className="font-mono text-[11px] text-slate-400">
                    {t.id} • {t.task_type} • {t.completed_chunks}/{t.total_chunks} chunks
                    {t.execution_time_ms ? ` • ${t.execution_time_ms.toFixed(1)} ms` : ''}
                  </p>
                </div>
                <StatusBadge status={t.status} />
              </div>
              <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                <div
                  className={`h-full transition-all duration-300 ${
                    t.status === 'failed'
                      ? 'bg-rose-500'
                      : t.status === 'completed'
                      ? 'bg-emerald-500'
                      : 'bg-blue-500'
                  }`}
                  style={{ width: `${t.progress_percent}%` }}
                />
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

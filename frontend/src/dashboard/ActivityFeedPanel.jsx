import React from 'react';
import { Link } from 'react-router-dom';
import { ShieldCheck } from 'lucide-react';
import StatusBadge from '../components/StatusBadge';
import { formatLocalTime } from '../services/time';

export default function ActivityFeedPanel({ events }) {
  return (
    <div className="glass-panel min-w-0 rounded-xl p-5 lg:col-span-5">
      <div className="mb-4 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-emerald-400" />
          <h2 className="text-sm font-semibold text-white">Recent Activity Feed</h2>
        </div>
        <Link to="/activity" className="text-xs font-medium text-blue-400 hover:text-blue-300">
          Full Log →
        </Link>
      </div>

      <div className="max-h-[420px] space-y-2.5 overflow-y-auto pr-1">
        {events.length === 0 ? (
          <div className="rounded-lg border border-dashed border-slate-800 p-8 text-center text-xs text-slate-500">
            No cluster events recorded yet.
          </div>
        ) : (
          events.map((ev) => (
            <div key={ev.id} className="rounded-lg border border-slate-800/80 bg-[#080B14]/70 p-3">
              <div className="flex items-center justify-between gap-2">
                <StatusBadge status={ev.severity} showDot={false} />
                <span className="font-mono text-[10px] text-slate-500">
                  {formatLocalTime(ev.created_at)}
                </span>
              </div>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-200">{ev.message}</p>
              <p className="mt-1 font-mono text-[10px] text-slate-500">
                {ev.event_type} • {ev.actor_type}
              </p>
            </div>
          ))
        )}
      </div>
    </div>
  );
}

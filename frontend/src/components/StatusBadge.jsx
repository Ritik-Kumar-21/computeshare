import React from 'react';

const STYLES = {
  online: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
  idle: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
  healthy: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
  verified: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
  completed: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
  success: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',

  busy: 'bg-blue-500/15 text-blue-400 border-blue-500/30',
  running: 'bg-blue-500/15 text-blue-400 border-blue-500/30',
  assigned: 'bg-purple-500/15 text-purple-400 border-purple-500/30',
  active: 'bg-blue-500/15 text-blue-400 border-blue-500/30',
  info: 'bg-blue-500/15 text-blue-400 border-blue-500/30',

  queued: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
  pending: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
  standby: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
  degraded: 'bg-amber-500/15 text-amber-400 border-amber-500/30',
  warning: 'bg-amber-500/15 text-amber-400 border-amber-500/30',

  offline: 'bg-slate-700/40 text-slate-400 border-slate-600/40',
  cancelled: 'bg-slate-700/40 text-slate-400 border-slate-600/40',

  error: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
  failed: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
  rejected: 'bg-rose-500/15 text-rose-400 border-rose-500/30',
};

const DOTS = {
  online: 'bg-emerald-400',
  idle: 'bg-emerald-400',
  healthy: 'bg-emerald-400',
  verified: 'bg-emerald-400',
  completed: 'bg-emerald-400',
  busy: 'bg-blue-400',
  running: 'bg-blue-400',
  assigned: 'bg-purple-400',
  queued: 'bg-amber-400',
  pending: 'bg-amber-400',
  standby: 'bg-amber-400',
  degraded: 'bg-amber-400',
  offline: 'bg-slate-500',
  cancelled: 'bg-slate-500',
  error: 'bg-rose-400',
  failed: 'bg-rose-400',
  rejected: 'bg-rose-400',
};

export default function StatusBadge({ status, showDot = true, className = '' }) {
  const key = String(status || 'unknown').toLowerCase();
  const style = STYLES[key] || 'bg-slate-800 text-slate-300 border-slate-700';
  const dot = DOTS[key] || 'bg-slate-400';

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium uppercase tracking-wider ${style} ${className}`}
    >
      {showDot && <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />}
      {status}
    </span>
  );
}

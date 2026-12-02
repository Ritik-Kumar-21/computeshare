import React from 'react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

export default function TelemetryCharts({ chartData, isPreviewChart }) {
  return (
    <div className="grid gap-5 lg:grid-cols-3">
      {/* Real-time CPU Utilization */}
      <div className="glass-panel min-w-0 rounded-xl p-5">
        <div className="mb-4 flex items-center justify-between gap-2">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-white">Real-Time CPU Utilization</h2>
            <p className="text-xs text-slate-400">
              {isPreviewChart ? 'DEMONSTRATION DATA (Preview Only)' : 'Live aggregated cluster CPU %'}
            </p>
          </div>
          {isPreviewChart && (
            <span className="shrink-0 rounded bg-amber-500/20 px-2 py-0.5 font-mono text-[10px] text-amber-300">
              DEMO PREVIEW
            </span>
          )}
        </div>
        <div className="h-56">
          {chartData.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <defs>
                  <linearGradient id="cpuGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#3B82F6" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#3B82F6" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="time" stroke="#64748B" tick={{ fontSize: 10 }} />
                <YAxis domain={[0, 100]} stroke="#64748B" tick={{ fontSize: 10 }} />
                <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#334155', fontSize: '12px' }} />
                <Area
                  type="monotone"
                  dataKey="cpu_utilization"
                  name="CPU %"
                  stroke="#3B82F6"
                  strokeWidth={2}
                  fill="url(#cpuGrad)"
                />
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-slate-800 text-xs text-slate-500">
              Waiting for live worker heartbeat telemetry
            </div>
          )}
        </div>
      </div>

      {/* Memory Utilization */}
      <div className="glass-panel min-w-0 rounded-xl p-5">
        <div className="mb-4 flex items-center justify-between gap-2">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-white">Memory Utilization</h2>
            <p className="text-xs text-slate-400">
              {isPreviewChart ? 'DEMONSTRATION DATA (Preview Only)' : 'Live cluster RAM usage %'}
            </p>
          </div>
          {isPreviewChart && (
            <span className="shrink-0 rounded bg-amber-500/20 px-2 py-0.5 font-mono text-[10px] text-amber-300">
              DEMO PREVIEW
            </span>
          )}
        </div>
        <div className="h-56">
          {chartData.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData}>
                <defs>
                  <linearGradient id="memGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#8B5CF6" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#8B5CF6" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="time" stroke="#64748B" tick={{ fontSize: 10 }} />
                <YAxis domain={[0, 100]} stroke="#64748B" tick={{ fontSize: 10 }} />
                <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#334155', fontSize: '12px' }} />
                <Area
                  type="monotone"
                  dataKey="memory_utilization"
                  name="Memory %"
                  stroke="#8B5CF6"
                  strokeWidth={2}
                  fill="url(#memGrad)"
                />
              </AreaChart>
            </ResponsiveContainer>
          ) : (
            <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-slate-800 text-xs text-slate-500">
              Waiting for live worker heartbeat telemetry
            </div>
          )}
        </div>
      </div>

      {/* Worker Activity Graph */}
      <div className="glass-panel min-w-0 rounded-xl p-5">
        <div className="mb-4 flex items-center justify-between gap-2">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-white">Worker Activity Graph</h2>
            <p className="text-xs text-slate-400">
              {isPreviewChart ? 'DEMONSTRATION DATA (Preview Only)' : 'Active chunks & reporting workers'}
            </p>
          </div>
          {isPreviewChart && (
            <span className="shrink-0 rounded bg-amber-500/20 px-2 py-0.5 font-mono text-[10px] text-amber-300">
              DEMO PREVIEW
            </span>
          )}
        </div>
        <div className="h-56">
          {chartData.length > 0 ? (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="time" stroke="#64748B" tick={{ fontSize: 10 }} />
                <YAxis allowDecimals={false} stroke="#64748B" tick={{ fontSize: 10 }} />
                <Tooltip contentStyle={{ backgroundColor: '#111827', borderColor: '#334155', fontSize: '12px' }} />
                <Bar dataKey="active_chunks" name="Active Chunks" fill="#10B981" radius={[4, 4, 0, 0]} />
                <Bar dataKey="reporting_workers" name="Reporting Nodes" fill="#3B82F6" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div className="flex h-full items-center justify-center rounded-lg border border-dashed border-slate-800 text-xs text-slate-500">
              Waiting for worker activity
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

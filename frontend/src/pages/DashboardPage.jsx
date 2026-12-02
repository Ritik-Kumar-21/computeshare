import React, { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  HardDrive,
  Play,
  Server,
  XCircle,
} from 'lucide-react';
import MetricCard from '../components/MetricCard';
import StatusBadge from '../components/StatusBadge';
import ActivityFeedPanel from '../dashboard/ActivityFeedPanel';
import TaskProgressPanel from '../dashboard/TaskProgressPanel';
import TelemetryCharts from '../dashboard/TelemetryCharts';
import { useWebSocket } from '../hooks/useWebSocket';
import { api } from '../services/api';

const DEMO_SERIES_PREVIEW = [
  { time: '10:00:00', cpu_utilization: 18, memory_utilization: 42, active_chunks: 0, reporting_workers: 4 },
  { time: '10:00:05', cpu_utilization: 64, memory_utilization: 49, active_chunks: 6, reporting_workers: 4 },
  { time: '10:00:10', cpu_utilization: 81, memory_utilization: 53, active_chunks: 8, reporting_workers: 4 },
  { time: '10:00:15', cpu_utilization: 57, memory_utilization: 48, active_chunks: 4, reporting_workers: 4 },
  { time: '10:00:20', cpu_utilization: 24, memory_utilization: 44, active_chunks: 1, reporting_workers: 4 },
];

export default function DashboardPage() {
  const [overview, setOverview] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [showDemoPreview, setShowDemoPreview] = useState(false);

  const loadOverview = useCallback(async () => {
    try {
      const data = await api.analytics.overview();
      setOverview(data);
      setError('');
    } catch (err) {
      setError(err.message || 'Failed to fetch cluster overview');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOverview();
    const timer = setInterval(loadOverview, 4000);
    return () => clearInterval(timer);
  }, [loadOverview]);

  useWebSocket('dashboard', useCallback((msg) => {
    if (msg?.event && msg.event !== 'connected') {
      loadOverview();
    }
  }, [loadOverview]));

  if (loading && !overview) {
    return (
      <div className="flex h-64 items-center justify-center text-sm text-slate-400">
        Loading live cluster telemetry...
      </div>
    );
  }

  const m = overview?.cluster_metrics || {};
  const health = overview?.network_health || { status: 'standby', score: 0 };
  const verif = overview?.verification_stats || { verified: 0, rejected: 0, pending: 0 };
  const liveSeries = overview?.telemetry_series || [];
  const hasLiveSeries = liveSeries.length > 0;
  const chartData = hasLiveSeries ? liveSeries : (showDemoPreview ? DEMO_SERIES_PREVIEW : []);
  const isPreviewChart = !hasLiveSeries && showDemoPreview;

  const availMemGb = ((m.available_memory_mb || 0) / 1024).toFixed(2);
  const totalMemGb = ((m.total_memory_mb || 0) / 1024).toFixed(2);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Control Center</h1>
          <p className="text-sm text-slate-400">
            Real-time distributed coordinator status, compute capacity, and workload progress.
          </p>
        </div>

        {/* Network Health Indicator */}
        <div className="glass-panel flex items-center gap-3 rounded-xl px-4 py-2.5">
          <div className="text-right">
            <p className="text-[11px] uppercase tracking-wider text-slate-400">Network Health</p>
            <div className="mt-0.5 flex items-center gap-2">
              <StatusBadge status={health.status} />
              <span className="font-mono text-xs font-bold text-slate-200">{health.score}/100</span>
            </div>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 text-sm text-rose-300">
          {error}
        </div>
      )}

      {!overview?.has_live_workers && (
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-xs text-amber-200">
          <div className="flex items-center gap-2.5">
            <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
            <span>
              <strong>0 live workers online.</strong> All KPI cards below show actual backend database state. Launch
              worker agents from{' '}
              <Link to="/workers" className="underline text-amber-100 font-semibold">
                Worker Nodes
              </Link>{' '}
              to stream real telemetry.
            </span>
          </div>
          {!hasLiveSeries && (
            <button
              onClick={() => setShowDemoPreview((prev) => !prev)}
              className="rounded-lg border border-amber-400/40 bg-amber-500/20 px-3 py-1 font-medium text-amber-100 hover:bg-amber-500/30"
            >
              {showDemoPreview ? 'Hide Chart Preview' : 'Preview Chart Layout (Demo)'}
            </button>
          )}
        </div>
      )}

      {/* 7 Required KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
        <MetricCard
          title="Registered Nodes"
          value={m.total_registered_nodes ?? 0}
          subtitle={`${m.offline_workers ?? 0} offline`}
          icon={Server}
          accent="blue"
        />
        <MetricCard
          title="Active Workers"
          value={m.active_workers ?? 0}
          subtitle={`${m.busy_workers ?? 0} busy • ${m.idle_workers ?? 0} idle`}
          icon={Activity}
          accent="emerald"
        />
        <MetricCard
          title="Running Tasks"
          value={m.running_tasks ?? 0}
          subtitle={`${verif.pending ?? 0} chunks active`}
          icon={Play}
          accent="purple"
        />
        <MetricCard
          title="Completed Tasks"
          value={m.completed_tasks ?? 0}
          subtitle={`${verif.verified ?? 0} chunks verified`}
          icon={CheckCircle2}
          accent="emerald"
        />
        <MetricCard
          title="Failed Tasks"
          value={m.failed_tasks ?? 0}
          subtitle={`${verif.rejected ?? 0} rejected`}
          icon={XCircle}
          accent="rose"
        />
        <MetricCard
          title="Available CPU"
          value={`${m.available_cpu_capacity_pct ?? 0}%`}
          subtitle={`${m.total_cpu_cores ?? 0} total cores`}
          icon={Cpu}
          accent="blue"
        />
        <MetricCard
          title="Available RAM"
          value={`${availMemGb} GB`}
          subtitle={`of ${totalMemGb} GB pool`}
          icon={HardDrive}
          accent="purple"
        />
      </div>

      <TelemetryCharts chartData={chartData} isPreviewChart={isPreviewChart} />

      <div className="grid gap-5 lg:grid-cols-12">
        <TaskProgressPanel tasks={overview?.recent_tasks || []} />
        <ActivityFeedPanel events={overview?.recent_activity || []} />
      </div>
    </div>
  );
}

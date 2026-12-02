import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Background,
  Controls,
  Handle,
  Position,
  ReactFlow,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { Cpu, PowerOff, RefreshCw, Server, X } from 'lucide-react';
import StatusBadge from '../components/StatusBadge';
import { useWebSocket } from '../hooks/useWebSocket';
import { api } from '../services/api';

function CoordinatorNode({ data }) {
  return (
    <div className="w-64 rounded-2xl border-2 border-blue-500/60 bg-[#111827]/95 p-4 shadow-[0_0_32px_rgba(59,130,246,0.28)]">
      <Handle type="source" position={Position.Bottom} className="!bg-blue-400 !h-2.5 !w-2.5" />
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2 text-sm font-bold text-white">
          <Server className="h-4 w-4 text-blue-400" />
          {data.label}
        </div>
        <span className="h-2.5 w-2.5 rounded-full bg-emerald-400" />
      </div>
      <div className="mt-3 grid grid-cols-3 gap-2 text-center font-mono text-[11px]">
        <div className="rounded-lg bg-[#080B14] p-1.5">
          <p className="text-slate-400 text-[9px]">ONLINE</p>
          <p className="font-bold text-emerald-400">{data.online_workers}/{data.total_workers}</p>
        </div>
        <div className="rounded-lg bg-[#080B14] p-1.5">
          <p className="text-slate-400 text-[9px]">TASKS</p>
          <p className="font-bold text-blue-400">{data.active_tasks}</p>
        </div>
        <div className="rounded-lg bg-[#080B14] p-1.5">
          <p className="text-slate-400 text-[9px]">IN-FLIGHT</p>
          <p className="font-bold text-purple-400">{data.active_chunks_in_flight}</p>
        </div>
      </div>
    </div>
  );
}

function WorkerGraphNode({ data }) {
  const isOffline = data.status === 'offline' || data.status === 'error';
  const isBusy = data.status === 'busy' || data.active_chunks_count > 0;
  const borderColor = isOffline
    ? 'border-slate-700 opacity-75'
    : isBusy
    ? 'border-purple-500/70 shadow-[0_0_24px_rgba(139,92,246,0.25)]'
    : 'border-emerald-500/50 shadow-[0_0_20px_rgba(16,185,129,0.15)]';

  return (
    <div className={`w-56 cursor-pointer rounded-xl border bg-[#111827]/95 p-3.5 transition ${borderColor}`}>
      <Handle type="target" position={Position.Top} className="!bg-purple-400 !h-2.5 !w-2.5" />
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-xs font-bold text-white flex items-center gap-1.5">
            <Cpu className="h-3.5 w-3.5 text-blue-400 shrink-0" />
            {data.device_name}
          </p>
          <p className="mt-0.5 font-mono text-[10px] text-slate-400">
            {data.cpu_cores} cores • {data.os_name}
          </p>
        </div>
        <StatusBadge status={data.status} showDot={false} />
      </div>

      <div className="mt-3 grid grid-cols-2 gap-2 font-mono text-[10px]">
        <div className="rounded bg-[#080B14] px-2 py-1 text-slate-300">
          CPU: <span className="text-blue-400 font-semibold">{data.cpu_utilization.toFixed(0)}%</span>
        </div>
        <div className="rounded bg-[#080B14] px-2 py-1 text-slate-300">
          Chunks: <span className="text-purple-400 font-semibold">{data.active_chunks_count}</span>
        </div>
      </div>
    </div>
  );
}

const NODE_TYPES = {
  coordinator: CoordinatorNode,
  worker: WorkerGraphNode,
};

export default function NetworkPage() {
  const [topology, setTopology] = useState(null);
  const [selectedWorkerId, setSelectedWorkerId] = useState(null);
  const [error, setError] = useState('');

  const loadTopology = useCallback(async () => {
    try {
      const res = await api.network.topology();
      setTopology(res);
      setError('');
    } catch (err) {
      setError(err.message || 'Failed to load network topology');
    }
  }, []);

  useEffect(() => {
    loadTopology();
    const timer = setInterval(loadTopology, 3000);
    return () => clearInterval(timer);
  }, [loadTopology]);

  useWebSocket('workers', useCallback((msg) => {
    if (msg?.event && msg.event !== 'connected') {
      loadTopology();
    }
  }, [loadTopology]));

  useWebSocket('tasks', useCallback((msg) => {
    if (msg?.event && msg.event !== 'connected') {
      loadTopology();
    }
  }, [loadTopology]));

  const { nodes, edges } = useMemo(() => {
    if (!topology) return { nodes: [], edges: [] };
    const workers = topology.workers || [];
    const coord = topology.coordinator;

    const totalW = Math.max(1, workers.length);
    const spacingX = 265;
    const startX = -((totalW - 1) * spacingX) / 2;

    const rfNodes = [
      {
        id: coord.id,
        type: 'coordinator',
        position: { x: -128, y: 40 },
        data: coord,
      },
    ];

    const rfEdges = [];
    workers.forEach((w, idx) => {
      const x = startX + idx * spacingX - 112;
      const y = 265 + (idx % 2 === 1 && workers.length > 4 ? 75 : 0);

      rfNodes.push({
        id: w.id,
        type: 'worker',
        position: { x, y },
        data: w,
      });

      const isActiveTransfer = w.active_chunks_count > 0 || w.status === 'busy';
      const isOffline = w.status === 'offline' || w.status === 'error';

      rfEdges.push({
        id: `e-${coord.id}-${w.id}`,
        source: coord.id,
        target: w.id,
        animated: !isOffline,
        label: isActiveTransfer
          ? `${w.active_chunks_count} chunk(s) active`
          : isOffline
          ? 'offline'
          : 'ready',
        labelStyle: { fill: '#CBD5E1', fontSize: 10, fontFamily: 'JetBrains Mono' },
        labelBgStyle: { fill: '#080B14', fillOpacity: 0.85 },
        style: {
          stroke: isOffline ? '#475569' : isActiveTransfer ? '#8B5CF6' : '#3B82F6',
          strokeWidth: isActiveTransfer ? 3 : 2,
          strokeDasharray: isOffline ? '5 5' : undefined,
        },
      });
    });

    return { nodes: rfNodes, edges: rfEdges };
  }, [topology]);

  const selectedWorker = useMemo(() => {
    if (!topology || !selectedWorkerId) return null;
    return (topology.workers || []).find((w) => w.id === selectedWorkerId) || null;
  }, [topology, selectedWorkerId]);

  const handleDisconnect = async (id) => {
    try {
      await api.workers.disconnect(id);
      await loadTopology();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Network Visualisation</h1>
          <p className="text-sm text-slate-400">
            Interactive React Flow cluster map reflecting real backend coordinator-to-worker assignments.
          </p>
        </div>

        <button
          onClick={loadTopology}
          className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-[#111827] px-3 py-2 text-xs font-medium text-slate-200 hover:bg-slate-800"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Sync Graph
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      <div className="relative h-[620px] w-full overflow-hidden rounded-2xl border border-slate-800 bg-[#080B14]">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={NODE_TYPES}
          onNodeClick={(_evt, node) => {
            if (node.type === 'worker') {
              setSelectedWorkerId(node.id);
            }
          }}
          fitView
          fitViewOptions={{ padding: 0.25 }}
          proOptions={{ hideAttribution: true }}
        >
          <Background color="#1E293B" gap={28} />
          <Controls />
        </ReactFlow>

        {/* Legend Overlay */}
        <div className="pointer-events-none absolute left-4 top-4 z-10 flex flex-wrap gap-3 rounded-xl border border-slate-800 bg-[#111827]/90 px-3 py-2 font-mono text-[10px] text-slate-300 backdrop-blur-md">
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-purple-500" /> Active Chunk Stream
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-blue-500" /> Ready / Idle
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-slate-500" /> Offline
          </span>
        </div>

        {topology && topology.workers.length === 0 && (
          <div className="pointer-events-none absolute inset-x-0 bottom-8 flex justify-center">
            <div className="rounded-xl border border-slate-700 bg-[#111827]/95 px-4 py-2.5 text-xs text-slate-300">
              Coordinator online • Connect worker agents to visualize distributed edges and chunk streams.
            </div>
          </div>
        )}

        {/* Clickable Worker Info Side Panel */}
        {selectedWorker && (
          <div className="absolute right-4 top-4 z-20 w-80 rounded-2xl border border-slate-700 bg-[#111827]/95 p-4 shadow-2xl backdrop-blur-md">
            <div className="flex items-start justify-between gap-2 border-b border-slate-800 pb-3">
              <div>
                <h3 className="text-sm font-bold text-white">{selectedWorker.device_name}</h3>
                <p className="font-mono text-[10px] text-slate-400">{selectedWorker.id}</p>
              </div>
              <button
                onClick={() => setSelectedWorkerId(null)}
                className="rounded p-1 text-slate-400 hover:bg-slate-800 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-3 space-y-2.5 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Status</span>
                <StatusBadge status={selectedWorker.status} />
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">CPU / Cores</span>
                <span className="font-mono text-slate-100">
                  {selectedWorker.cpu_utilization.toFixed(1)}% ({selectedWorker.cpu_cores} cores)
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Available RAM</span>
                <span className="font-mono text-slate-100">
                  {(selectedWorker.available_memory_mb / 1024).toFixed(2)} GB
                </span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Completed Chunks</span>
                <span className="font-mono text-emerald-400">{selectedWorker.completed_chunks_count}</span>
              </div>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Scheduler Score</span>
                <span className="font-mono text-blue-400">{selectedWorker.last_score.toFixed(3)}</span>
              </div>

              {selectedWorker.last_score_reason && (
                <div className="rounded-lg border border-slate-800 bg-[#080B14] p-2.5 text-[11px] text-slate-300">
                  {selectedWorker.last_score_reason}
                </div>
              )}

              <div>
                <p className="mb-1 text-[11px] font-semibold text-slate-400">
                  Active Chunks ({selectedWorker.assigned_chunks.length})
                </p>
                {selectedWorker.assigned_chunks.length === 0 ? (
                  <p className="text-[11px] text-slate-500">Idle — no chunks in flight</p>
                ) : (
                  <div className="space-y-1">
                    {selectedWorker.assigned_chunks.map((c) => (
                      <div
                        key={c.chunk_id}
                        className="flex items-center justify-between rounded bg-[#080B14] px-2 py-1 font-mono text-[10px]"
                      >
                        <span className="text-purple-300">
                          {c.task_id} #{c.chunk_index}
                        </span>
                        <span className="text-slate-400">{c.status}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {selectedWorker.status !== 'offline' && (
                <button
                  onClick={() => handleDisconnect(selectedWorker.id)}
                  className="mt-2 flex w-full items-center justify-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/10 py-1.5 text-xs font-medium text-rose-300 hover:bg-rose-500/20"
                >
                  <PowerOff className="h-3.5 w-3.5" />
                  Disconnect Node (Test Failover)
                </button>
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

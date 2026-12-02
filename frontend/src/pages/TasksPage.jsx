import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  CheckCircle2,
  Eye,
  Layers,
  Lock,
  Play,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import StatusBadge from '../components/StatusBadge';
import { useWebSocket } from '../hooks/useWebSocket';
import { api } from '../services/api';

const TASK_PRESETS = {
  prime_count: {
    label: 'Prime Number Counting',
    desc: 'Segmented deterministic Sieve of Eratosthenes across disjoint numeric intervals.',
    defaults: { start: 1, end: 5000000 },
  },
  summation: {
    label: 'Mathematical Summation',
    desc: 'Parallel exact integer summation of i^power over large bounded intervals.',
    defaults: { start: 1, end: 8000000, power: 2 },
  },
  matrix_multiply: {
    label: 'Matrix Calculations',
    desc: 'Row-partitioned deterministic or explicit custom matrix multiplication with SHA-256 verification.',
    defaults: { matrixMode: 'seeded', size: 220, seed_a: 42, seed_b: 1337, rounds: 3, matrix_a_json: '[[1,2],[3,4]]', matrix_b_json: '[[5,6],[7,8]]' },
  },
  numerical_simulation: {
    label: 'Numerical Simulation',
    desc: 'Independent Monte Carlo Pi estimation or midpoint numerical integration.',
    defaults: { simulation_type: 'monte_carlo_pi', iterations: 15000000, seed: 2026, a: 0, b: 10 },
  },
};

export default function TasksPage() {
  const [tasks, setTasks] = useState([]);
  const [selectedTaskId, setSelectedTaskId] = useState(null);
  const selectedTaskIdRef = useRef(null);
  selectedTaskIdRef.current = selectedTaskId;
  const [taskDetail, setTaskDetail] = useState(null);
  const [taskType, setTaskType] = useState('prime_count');
  const [title, setTitle] = useState('');
  const [numChunks, setNumChunks] = useState('');
  const [params, setParams] = useState(TASK_PRESETS.prime_count.defaults);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState('');

  const loadTasks = useCallback(async () => {
    try {
      const list = await api.tasks.list();
      setTasks(list);
      const currentId = selectedTaskIdRef.current;
      if (currentId) {
        const detail = await api.tasks.get(currentId);
        setTaskDetail(detail);
      } else if (list.length > 0) {
        setSelectedTaskId(list[0].id);
        const detail = await api.tasks.get(list[0].id);
        setTaskDetail(detail);
      }
    } catch (err) {
      setError(err.message || 'Failed to fetch tasks');
    }
  }, []);

  useEffect(() => {
    loadTasks();
    const timer = setInterval(loadTasks, 3000);
    return () => clearInterval(timer);
  }, [loadTasks]);

  useWebSocket('tasks', useCallback((msg) => {
    if (msg?.event && msg.event !== 'connected') {
      loadTasks();
    }
  }, [loadTasks]));

  const handleTypeChange = (nextType) => {
    setTaskType(nextType);
    setParams(TASK_PRESETS[nextType].defaults);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      let cleanParams = { ...params };
      if (taskType === 'numerical_simulation' && cleanParams.simulation_type === 'monte_carlo_pi') {
        delete cleanParams.a;
        delete cleanParams.b;
      }
      if (taskType === 'matrix_multiply') {
        if (cleanParams.matrixMode === 'explicit') {
          cleanParams = {
            matrix_a: JSON.parse(cleanParams.matrix_a_json),
            matrix_b: JSON.parse(cleanParams.matrix_b_json),
          };
        } else {
          cleanParams = {
            size: Number(cleanParams.size),
            seed_a: Number(cleanParams.seed_a),
            seed_b: Number(cleanParams.seed_b),
            rounds: Number(cleanParams.rounds),
          };
        }
      }
      const created = await api.tasks.create({
        title: title.trim() || undefined,
        task_type: taskType,
        parameters: cleanParams,
        num_chunks: numChunks ? Number(numChunks) : undefined,
      });
      setTitle('');
      setSelectedTaskId(created.id);
      const detail = await api.tasks.get(created.id);
      setTaskDetail(detail);
      await loadTasks();
    } catch (err) {
      setError(err.message || 'Task submission failed');
    } finally {
      setSubmitting(false);
    }
  };

  const handleSelectTask = async (id) => {
    setSelectedTaskId(id);
    try {
      const detail = await api.tasks.get(id);
      setTaskDetail(detail);
    } catch (err) {
      setError(err.message);
    }
  };

  const handleCancel = async (id) => {
    try {
      await api.tasks.cancel(id);
      await loadTasks();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Distributed Task Manager</h1>
          <p className="text-sm text-slate-400">
            Submit bounded workloads, inspect chunk partitioning, verification audits, and final aggregated outputs.
          </p>
        </div>
        <div className="inline-flex items-center gap-2 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs text-emerald-300">
          <Lock className="h-3.5 w-3.5" />
          Predefined Bounded Compute Handlers Only
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3.5 text-xs text-rose-300">
          {error}
        </div>
      )}

      {/* Create Task Form */}
      <form onSubmit={handleSubmit} className="glass-panel rounded-xl p-5 space-y-4">
        <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
          <Layers className="h-4 w-4 text-blue-400" />
          <h2 className="text-sm font-semibold text-white">Dispatch New Distributed Workload</h2>
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">Workload Type</label>
            <select
              value={taskType}
              onChange={(e) => handleTypeChange(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-2 text-sm text-white focus:border-blue-500 focus:outline-none"
            >
              {Object.entries(TASK_PRESETS).map(([key, meta]) => (
                <option key={key} value={key}>
                  {meta.label}
                </option>
              ))}
            </select>
            <p className="mt-1 text-[11px] text-slate-400">{TASK_PRESETS[taskType].desc}</p>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">Task Label (Optional)</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder={`e.g. DTU Demo ${TASK_PRESETS[taskType].label}`}
              className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-300 mb-1.5">Chunk Count (Auto if blank)</label>
            <input
              type="number"
              min={1}
              max={64}
              value={numChunks}
              onChange={(e) => setNumChunks(e.target.value)}
              placeholder="Auto (3× active workers)"
              className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-2 text-sm text-white placeholder-slate-500 focus:border-blue-500 focus:outline-none"
            />
          </div>
        </div>

        {/* Dynamic Parameter Inputs */}
        <div className="grid gap-4 sm:grid-cols-2 md:grid-cols-4 border-t border-slate-800/80 pt-4">
          {taskType === 'prime_count' && (
            <>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Start (≥ 1)</label>
                <input
                  type="number"
                  min={1}
                  max={20000000}
                  value={params.start}
                  onChange={(e) => setParams({ ...params, start: Number(e.target.value) })}
                  className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-1.5 font-mono text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">End (≤ 20,000,000)</label>
                <input
                  type="number"
                  min={2}
                  max={20000000}
                  value={params.end}
                  onChange={(e) => setParams({ ...params, end: Number(e.target.value) })}
                  className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-1.5 font-mono text-sm text-white"
                />
              </div>
            </>
          )}

          {taskType === 'summation' && (
            <>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Start (≥ 1)</label>
                <input
                  type="number"
                  min={1}
                  value={params.start}
                  onChange={(e) => setParams({ ...params, start: Number(e.target.value) })}
                  className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-1.5 font-mono text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">End (span ≤ 50,000,000)</label>
                <input
                  type="number"
                  min={1}
                  max={100000000}
                  value={params.end}
                  onChange={(e) => setParams({ ...params, end: Number(e.target.value) })}
                  className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-1.5 font-mono text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Power (1–4)</label>
                <input
                  type="number"
                  min={1}
                  max={4}
                  value={params.power}
                  onChange={(e) => setParams({ ...params, power: Number(e.target.value) })}
                  className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-1.5 font-mono text-sm text-white"
                />
              </div>
            </>
          )}

          {taskType === 'matrix_multiply' && (
            <>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Matrix Mode</label>
                <select
                  value={params.matrixMode || 'seeded'}
                  onChange={(e) => setParams({ ...params, matrixMode: e.target.value })}
                  className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-1.5 text-sm text-white"
                >
                  <option value="seeded">Seeded Benchmark (16–512)</option>
                  <option value="explicit">Custom Small Matrix (≤ 24×24)</option>
                </select>
              </div>
              {(params.matrixMode || 'seeded') === 'seeded' ? (
                <>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1">Dimension N×N (16–512)</label>
                    <input
                      type="number"
                      min={16}
                      max={512}
                      value={params.size}
                      onChange={(e) => setParams({ ...params, size: Number(e.target.value) })}
                      className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-1.5 font-mono text-sm text-white"
                    />
                  </div>
                  <div>
                    <label className="block text-xs text-slate-400 mb-1">Rounds (1–8)</label>
                    <input
                      type="number"
                      min={1}
                      max={8}
                      value={params.rounds}
                      onChange={(e) => setParams({ ...params, rounds: Number(e.target.value) })}
                      className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-1.5 font-mono text-sm text-white"
                    />
                  </div>
                  <div className="flex gap-2">
                    <div className="flex-1">
                      <label className="block text-xs text-slate-400 mb-1">Seed A</label>
                      <input
                        type="number"
                        value={params.seed_a}
                        onChange={(e) => setParams({ ...params, seed_a: Number(e.target.value) })}
                        className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-2 py-1.5 font-mono text-sm text-white"
                      />
                    </div>
                    <div className="flex-1">
                      <label className="block text-xs text-slate-400 mb-1">Seed B</label>
                      <input
                        type="number"
                        value={params.seed_b}
                        onChange={(e) => setParams({ ...params, seed_b: Number(e.target.value) })}
                        className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-2 py-1.5 font-mono text-sm text-white"
                      />
                    </div>
                  </div>
                </>
              ) : (
                <>
                  <div className="sm:col-span-1">
                    <label className="block text-xs text-slate-400 mb-1">Matrix A (2D JSON)</label>
                    <input
                      type="text"
                      value={params.matrix_a_json}
                      onChange={(e) => setParams({ ...params, matrix_a_json: e.target.value })}
                      className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-1.5 font-mono text-xs text-white"
                    />
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-xs text-slate-400 mb-1">Matrix B (2D JSON)</label>
                    <input
                      type="text"
                      value={params.matrix_b_json}
                      onChange={(e) => setParams({ ...params, matrix_b_json: e.target.value })}
                      className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-1.5 font-mono text-xs text-white"
                    />
                  </div>
                </>
              )}
            </>
          )}

          {taskType === 'numerical_simulation' && (
            <>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Simulation Mode</label>
                <select
                  value={params.simulation_type}
                  onChange={(e) => setParams({ ...params, simulation_type: e.target.value })}
                  className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-1.5 text-sm text-white"
                >
                  <option value="monte_carlo_pi">Monte Carlo Pi</option>
                  <option value="integral_approximation">Integral Approximation</option>
                </select>
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Iterations (10k–80M)</label>
                <input
                  type="number"
                  min={10000}
                  max={80000000}
                  value={params.iterations}
                  onChange={(e) => setParams({ ...params, iterations: Number(e.target.value) })}
                  className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-1.5 font-mono text-sm text-white"
                />
              </div>
              <div>
                <label className="block text-xs text-slate-400 mb-1">Seed</label>
                <input
                  type="number"
                  value={params.seed}
                  onChange={(e) => setParams({ ...params, seed: Number(e.target.value) })}
                  className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-3 py-1.5 font-mono text-sm text-white"
                />
              </div>
              {params.simulation_type === 'integral_approximation' && (
                <div className="flex gap-2">
                  <div className="flex-1">
                    <label className="block text-xs text-slate-400 mb-1">Bound a</label>
                    <input
                      type="number"
                      step="0.5"
                      value={params.a}
                      onChange={(e) => setParams({ ...params, a: Number(e.target.value) })}
                      className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-2 py-1.5 font-mono text-sm text-white"
                    />
                  </div>
                  <div className="flex-1">
                    <label className="block text-xs text-slate-400 mb-1">Bound b</label>
                    <input
                      type="number"
                      step="0.5"
                      value={params.b}
                      onChange={(e) => setParams({ ...params, b: Number(e.target.value) })}
                      className="w-full rounded-lg border border-slate-700 bg-[#080B14] px-2 py-1.5 font-mono text-sm text-white"
                    />
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white transition hover:bg-blue-500 disabled:opacity-50"
          >
            <Play className="h-4 w-4" />
            {submitting ? 'Partitioning & Dispatching...' : 'Distribute Task'}
          </button>
        </div>
      </form>

      {/* Task List & Inspector */}
      <div className="grid gap-5 lg:grid-cols-12">
        <div className="glass-panel rounded-xl p-5 lg:col-span-5">
          <h2 className="text-sm font-semibold text-white mb-4">Submitted Tasks</h2>
          <div className="max-h-[600px] space-y-2.5 overflow-y-auto pr-1">
            {tasks.length === 0 ? (
              <p className="text-xs text-slate-500 py-8 text-center">No tasks submitted yet.</p>
            ) : (
              tasks.map((t) => (
                <div
                  key={t.id}
                  onClick={() => handleSelectTask(t.id)}
                  className={`cursor-pointer rounded-xl border p-3.5 transition ${
                    selectedTaskId === t.id
                      ? 'border-blue-500/60 bg-blue-500/10'
                      : 'border-slate-800 bg-[#080B14]/70 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold text-slate-100">{t.title}</p>
                      <p className="font-mono text-[11px] text-slate-400">
                        {t.id} • {t.task_type}
                      </p>
                    </div>
                    <StatusBadge status={t.status} />
                  </div>

                  <div className="mt-2.5 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      className={`h-full transition-all ${
                        t.status === 'failed'
                          ? 'bg-rose-500'
                          : t.status === 'completed'
                          ? 'bg-emerald-500'
                          : 'bg-blue-500'
                      }`}
                      style={{ width: `${t.progress_percent}%` }}
                    />
                  </div>

                  <div className="mt-2 flex items-center justify-between text-[11px] font-mono text-slate-400">
                    <span>
                      {t.completed_chunks}/{t.total_chunks} chunks ({t.verified_chunks} verified)
                    </span>
                    <div className="flex items-center gap-2">
                      {t.execution_time_ms && <span>{t.execution_time_ms.toFixed(1)}ms</span>}
                      {['queued', 'running'].includes(t.status) && (
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            handleCancel(t.id);
                          }}
                          className="text-rose-400 hover:text-rose-300"
                        >
                          Cancel
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Task Detail Inspector */}
        <div className="glass-panel rounded-xl p-5 lg:col-span-7">
          {!taskDetail ? (
            <div className="flex h-64 items-center justify-center text-xs text-slate-500">
              Select a task to inspect chunk execution, verification, and aggregated output.
            </div>
          ) : (
            <div className="space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-800 pb-4">
                <div>
                  <div className="flex items-center gap-2">
                    <Eye className="h-4 w-4 text-blue-400" />
                    <h2 className="text-base font-bold text-white">{taskDetail.task.title}</h2>
                  </div>
                  <p className="mt-1 font-mono text-xs text-slate-400">
                    {taskDetail.task.id} • {taskDetail.task.task_type} • Workers:{' '}
                    {taskDetail.task.assigned_workers.join(', ') || 'Pending assignment'}
                  </p>
                </div>
                <StatusBadge status={taskDetail.task.status} />
              </div>

              {/* Aggregated Final Result */}
              {taskDetail.task.final_result && (
                <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/5 p-4">
                  <div className="flex items-center justify-between">
                    <span className="flex items-center gap-1.5 text-xs font-semibold text-emerald-300">
                      <CheckCircle2 className="h-4 w-4" />
                      Aggregated Final Result
                    </span>
                    {taskDetail.task.verification_summary && (
                      <span className="font-mono text-[11px] text-emerald-400">
                        {taskDetail.task.verification_summary.independently_recomputed} recomputed •{' '}
                        {taskDetail.task.verification_summary.rejected_attempts} rejected
                      </span>
                    )}
                  </div>
                  <pre className="mt-3 overflow-x-auto rounded-lg bg-[#080B14] p-3 font-mono text-xs text-slate-200">
                    {JSON.stringify(taskDetail.task.final_result, null, 2)}
                  </pre>
                </div>
              )}

              {taskDetail.task.error_message && (
                <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
                  {taskDetail.task.error_message}
                </div>
              )}

              {/* Chunks Table */}
              <div>
                <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Distributed Chunks ({taskDetail.chunks.length})
                </h3>
                <div className="max-h-56 overflow-y-auto rounded-lg border border-slate-800">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-[#080B14] font-mono text-[11px] text-slate-400">
                      <tr>
                        <th className="px-3 py-2">#</th>
                        <th className="px-3 py-2">Chunk ID</th>
                        <th className="px-3 py-2">Worker</th>
                        <th className="px-3 py-2">Retries</th>
                        <th className="px-3 py-2">Time</th>
                        <th className="px-3 py-2">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70 font-mono text-[11px]">
                      {taskDetail.chunks.map((c) => (
                        <tr key={c.id} className="hover:bg-slate-800/30">
                          <td className="px-3 py-2 text-slate-300">{c.chunk_index}</td>
                          <td className="px-3 py-2 text-slate-400">{c.id}</td>
                          <td className="px-3 py-2 text-blue-300">{c.assigned_worker_id || '—'}</td>
                          <td className="px-3 py-2 text-slate-300">{c.retry_count}</td>
                          <td className="px-3 py-2 text-slate-300">
                            {c.execution_time_ms ? `${c.execution_time_ms.toFixed(1)}ms` : '—'}
                          </td>
                          <td className="px-3 py-2">
                            <StatusBadge status={c.status} showDot={false} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Verification Audit */}
              <div>
                <h3 className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400">
                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
                  Verification & Recomputation Audit ({taskDetail.results.length})
                </h3>
                <div className="max-h-48 space-y-2 overflow-y-auto">
                  {taskDetail.results.map((r) => (
                    <div
                      key={r.id}
                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-800 bg-[#080B14]/70 px-3 py-2 text-xs"
                    >
                      <div>
                        <span className="font-mono text-slate-200">{r.chunk_id}</span>
                        <span className="mx-2 text-slate-600">•</span>
                        <span className="font-mono text-slate-400">{r.worker_id}</span>
                        <p className="mt-0.5 text-[11px] text-slate-400">
                          {r.verification_method}: {r.verification_notes}
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        {r.recomputed_match === true && (
                          <span className="rounded bg-blue-500/15 px-2 py-0.5 font-mono text-[10px] text-blue-300">
                            RECOMPUTED MATCH
                          </span>
                        )}
                        {r.verification_status === 'rejected' && <XCircle className="h-3.5 w-3.5 text-rose-400" />}
                        <StatusBadge status={r.verification_status} showDot={false} />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

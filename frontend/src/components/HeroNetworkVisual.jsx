import React from 'react';
import { motion } from 'framer-motion';
import { Cpu, HardDrive, Server, ShieldCheck } from 'lucide-react';

const NODES = [
  { id: 'W1', name: 'Node Alpha', spec: '8 Cores • 16 GB', chunk: 'Chunk #01', x: 75, y: 65, delay: 0 },
  { id: 'W2', name: 'Node Beta', spec: '12 Cores • 32 GB', chunk: 'Chunk #02', x: 525, y: 65, delay: 0.45 },
  { id: 'W3', name: 'Node Gamma', spec: '6 Cores • 16 GB', chunk: 'Chunk #03', x: 75, y: 315, delay: 0.9 },
  { id: 'W4', name: 'Node Delta', spec: '10 Cores • 24 GB', chunk: 'Chunk #04', x: 525, y: 315, delay: 1.35 },
];

const CENTER = { x: 300, y: 190 };

export default function HeroNetworkVisual() {
  return (
    <div className="relative mx-auto w-full max-w-[620px] rounded-2xl border border-slate-800/80 bg-[#0B101E]/90 p-4 shadow-2xl">
      <div className="mb-3 flex items-center justify-between border-b border-slate-800/80 pb-2.5 text-xs">
        <div className="flex items-center gap-2 font-mono text-slate-300">
          <span className="h-2 w-2 rounded-full bg-emerald-400" />
          CLUSTER TOPOLOGY // LIVE CHUNK DISTRIBUTION
        </div>
        <span className="rounded border border-blue-500/30 bg-blue-500/10 px-2 py-0.5 font-mono text-[11px] text-blue-300">
          4-WAY PARALLEL
        </span>
      </div>

      <div className="relative aspect-[600/380] w-full overflow-hidden rounded-xl bg-[#080B14] grid-backdrop">
        <svg viewBox="0 0 600 380" className="h-full w-full">
          <defs>
            <linearGradient id="linkGrad" x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#3B82F6" stopOpacity="0.65" />
              <stop offset="100%" stopColor="#8B5CF6" stopOpacity="0.65" />
            </linearGradient>
            <filter id="glow" x="-30%" y="-30%" width="160%" height="160%">
              <feGaussianBlur stdDeviation="3" result="blur" />
              <feMerge>
                <feMergeNode in="blur" />
                <feMergeNode in="SourceGraphic" />
              </feMerge>
            </filter>
          </defs>

          {/* Connections & animated packets */}
          {NODES.map((n) => (
            <g key={n.id}>
              <line
                x1={CENTER.x}
                y1={CENTER.y}
                x2={n.x}
                y2={n.y}
                stroke="url(#linkGrad)"
                strokeWidth="2"
                strokeDasharray="5 5"
              />
              {/* Outgoing task chunk packet */}
              <motion.circle
                r="5"
                fill="#3B82F6"
                filter="url(#glow)"
                initial={{ cx: CENTER.x, cy: CENTER.y, opacity: 0 }}
                animate={{
                  cx: [CENTER.x, n.x],
                  cy: [CENTER.y, n.y],
                  opacity: [0, 1, 1, 0],
                }}
                transition={{
                  duration: 2.2,
                  repeat: Infinity,
                  repeatDelay: 1.4,
                  delay: n.delay,
                  ease: 'easeInOut',
                }}
              />
              {/* Returning verified result packet */}
              <motion.circle
                r="4.5"
                fill="#10B981"
                filter="url(#glow)"
                initial={{ cx: n.x, cy: n.y, opacity: 0 }}
                animate={{
                  cx: [n.x, CENTER.x],
                  cy: [n.y, CENTER.y],
                  opacity: [0, 1, 1, 0],
                }}
                transition={{
                  duration: 2.2,
                  repeat: Infinity,
                  repeatDelay: 1.4,
                  delay: n.delay + 1.8,
                  ease: 'easeInOut',
                }}
              />
            </g>
          ))}
        </svg>

        {/* Central Coordinator Node */}
        <div
          style={{ left: '50%', top: '50%', transform: 'translate(-50%, -50%)' }}
          className="absolute z-10 flex w-44 flex-col items-center rounded-xl border border-blue-500/40 bg-[#111827]/95 px-3 py-2.5 text-center shadow-[0_0_28px_rgba(59,130,246,0.22)]"
        >
          <div className="flex items-center gap-1.5 text-xs font-semibold text-blue-400">
            <Server className="h-3.5 w-3.5" />
            Coordinator
          </div>
          <p className="mt-1 font-mono text-[10px] text-slate-300">Weighted Scheduler + Verifier</p>
          <div className="mt-1.5 flex items-center gap-1 rounded bg-emerald-500/10 px-2 py-0.5 text-[10px] text-emerald-400">
            <ShieldCheck className="h-3 w-3" />
            Aggregating Results
          </div>
        </div>

        {/* Worker Nodes */}
        {NODES.map((n) => (
          <div
            key={n.id}
            style={{
              left: `${(n.x / 600) * 100}%`,
              top: `${(n.y / 380) * 100}%`,
              transform: 'translate(-50%, -50%)',
            }}
            className="absolute z-10 w-36 rounded-lg border border-slate-700/80 bg-[#111827]/95 p-2 shadow-lg"
          >
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1 text-[11px] font-semibold text-slate-100">
                <Cpu className="h-3 w-3 text-purple-400" />
                {n.name}
              </span>
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
            </div>
            <p className="mt-0.5 font-mono text-[9px] text-slate-400">{n.spec}</p>
            <div className="mt-1.5 flex items-center justify-between rounded bg-slate-900/90 px-1.5 py-0.5 font-mono text-[9px] text-blue-300">
              <span>{n.chunk}</span>
              <HardDrive className="h-2.5 w-2.5 text-slate-500" />
            </div>
          </div>
        ))}
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
        <div className="flex items-center gap-4">
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-blue-500" />
            Chunk Dispatch
          </span>
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-emerald-500" />
            Verified Result
          </span>
        </div>
        <span className="font-mono text-slate-500">Fault-Tolerant • Spot-Checked</span>
      </div>
    </div>
  );
}

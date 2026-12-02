import React from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Activity,
  ArrowRight,
  BarChart3,
  Cpu,
  GitBranch,
  Layers,
  Lock,
  RefreshCw,
  Server,
  ShieldCheck,
  Terminal,
  Zap,
} from 'lucide-react';
import HeroNetworkVisual from '../components/HeroNetworkVisual';
import { useAuth } from '../hooks/useAuth';

const STEPS = [
  {
    num: '01',
    title: 'Connect Devices',
    desc: 'Authorize laptops, workstations, or lab nodes using signed JWT enrollment tokens and device secrets.',
  },
  {
    num: '02',
    title: 'Detect Available Resources',
    desc: 'Each worker agent samples CPU cores, free memory, and live utilization via psutil heartbeats.',
  },
  {
    num: '03',
    title: 'Distribute Workloads',
    desc: 'The weighted scheduler splits bounded tasks into independent chunks scored by capability and load.',
  },
  {
    num: '04',
    title: 'Process Simultaneously',
    desc: 'Multiple worker machines compute disjoint ranges, matrix stripes, and simulation batches in parallel.',
  },
  {
    num: '05',
    title: 'Collect & Verify Results',
    desc: 'The coordinator spot-checks chunks via independent recomputation, detects duplicates, and aggregates.',
  },
];

const FEATURES = [
  {
    icon: Cpu,
    title: 'Intelligent Task Scheduling',
    desc: 'Transparent weighted scoring across CPU headroom, free memory, active load, and historical reliability.',
    accent: 'text-blue-400 bg-blue-500/10 border-blue-500/20',
  },
  {
    icon: Layers,
    title: 'Dynamic Resource Allocation',
    desc: 'Heterogeneous machines receive proportional chunks rather than blind uniform round-robin splits.',
    accent: 'text-purple-400 bg-purple-500/10 border-purple-500/20',
  },
  {
    icon: Activity,
    title: 'Live Worker Monitoring',
    desc: 'Real-time WebSocket telemetry streams CPU, RAM, active chunks, and heartbeat latency per node.',
    accent: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/20',
  },
  {
    icon: RefreshCw,
    title: 'Automatic Failure Recovery',
    desc: 'Missing heartbeats mark stale workers offline and immediately reassign unfinished chunks to healthy peers.',
    accent: 'text-amber-400 bg-amber-500/10 border-amber-500/20',
  },
  {
    icon: ShieldCheck,
    title: 'Result Verification',
    desc: 'Domain bounds checks, duplicate filtering, checksum digests, and independent spot recomputation.',
    accent: 'text-emerald-400 bg-emerald-500/10 border-emerald-500/20',
  },
  {
    icon: BarChart3,
    title: 'Performance Analytics',
    desc: 'Live single-device vs distributed benchmarking measuring real Speedup, Parallel Efficiency, and throughput.',
    accent: 'text-blue-400 bg-blue-500/10 border-blue-500/20',
  },
];

const STACK = [
  { group: 'Frontend', items: ['React.js 18', 'Vite', 'Tailwind CSS', 'Framer Motion', 'Recharts', 'React Flow'] },
  { group: 'Coordinator Backend', items: ['Python 3', 'FastAPI', 'WebSockets', 'SQLite (WAL)', 'SQLAlchemy', 'Pydantic v2'] },
  { group: 'Worker & Security', items: ['psutil Telemetry', 'HTTPX + WS Client', 'JWT + bcrypt', 'Bounded Handlers', 'Pytest Suite'] },
];

export default function LandingPage() {
  const { user } = useAuth();

  return (
    <div className="min-h-screen bg-[#080B14] text-[#F8FAFC]">
      {/* Navbar */}
      <header className="sticky top-0 z-40 border-b border-slate-800/80 bg-[#080B14]/85 backdrop-blur-md">
        <div className="mx-auto flex h-16 max-w-7xl items-center justify-between px-4 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-blue-500 to-purple-600 shadow-lg shadow-blue-500/20">
              <Activity className="h-5 w-5 text-white" />
            </div>
            <div>
              <span className="text-base font-bold tracking-tight text-white">ComputeShare</span>
              <span className="ml-2 rounded border border-blue-500/30 bg-blue-500/10 px-1.5 py-0.5 font-mono text-[10px] text-blue-400">
                2.0
              </span>
            </div>
          </Link>

          <nav className="hidden md:flex items-center gap-7 text-sm text-slate-300">
            <a href="#concept" className="hover:text-white transition">Concept</a>
            <a href="#how-it-works" className="hover:text-white transition">How It Works</a>
            <a href="#features" className="hover:text-white transition">Features</a>
            <a href="#stack" className="hover:text-white transition">Tech Stack</a>
          </nav>

          <div className="flex items-center gap-3">
            {user ? (
              <Link
                to="/dashboard"
                className="inline-flex items-center gap-2 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-blue-500"
              >
                Open Control Center
                <ArrowRight className="h-4 w-4" />
              </Link>
            ) : (
              <>
                <Link
                  to="/login"
                  className="rounded-lg px-3.5 py-2 text-sm font-medium text-slate-300 transition hover:text-white"
                >
                  Sign In
                </Link>
                <Link
                  to="/register"
                  className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-blue-500"
                >
                  Get Started
                  <ArrowRight className="h-4 w-4" />
                </Link>
              </>
            )}
          </div>
        </div>
      </header>

      {/* Hero Section */}
      <section className="relative overflow-hidden border-b border-slate-800/70">
        <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,rgba(59,130,246,0.14),transparent_50%),radial-gradient(ellipse_at_bottom_left,rgba(139,92,246,0.12),transparent_50%)]" />
        <div className="mx-auto grid max-w-7xl items-center gap-12 px-4 py-16 sm:px-6 lg:grid-cols-12 lg:py-24">
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.45 }}
            className="lg:col-span-6"
          >
            <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-blue-500/30 bg-blue-500/10 px-3.5 py-1 text-xs font-medium text-blue-300">
              <Zap className="h-3.5 w-3.5 text-blue-400" />
              DTU CodeBuild 2.0 • Distributed Systems Platform
            </div>

            <h1 className="text-4xl font-extrabold tracking-tight text-white sm:text-5xl lg:leading-[1.1]">
              Your Idle Computing Power.{' '}
              <span className="bg-gradient-to-r from-blue-400 via-indigo-400 to-purple-400 bg-clip-text text-transparent">
                A Collective Supercomputer.
              </span>
            </h1>

            <p className="mt-5 max-w-xl text-base leading-relaxed text-slate-300 sm:text-lg">
              Connect computers. Share resources. Solve computational problems together.
            </p>
            <p className="mt-3 max-w-xl text-sm leading-relaxed text-slate-400">
              ComputeShare turns authorized laptops and workstations into a fault-tolerant, cryptographically verified
              parallel execution cluster with live resource scheduling and real-time network telemetry.
            </p>

            <div className="mt-8 flex flex-wrap items-center gap-4">
              <Link
                to={user ? '/dashboard' : '/register'}
                className="inline-flex items-center gap-2 rounded-xl bg-blue-600 px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-600/25 transition hover:bg-blue-500"
              >
                Get Started
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to={user ? '/network' : '/login'}
                className="inline-flex items-center gap-2 rounded-xl border border-slate-700 bg-[#111827] px-6 py-3 text-sm font-semibold text-slate-200 transition hover:border-slate-600 hover:bg-slate-800"
              >
                <GitBranch className="h-4 w-4 text-purple-400" />
                Explore Network
              </Link>
            </div>

            <div className="mt-8 grid grid-cols-3 gap-4 border-t border-slate-800/80 pt-6">
              <div>
                <p className="font-mono text-lg font-bold text-white">4 Workloads</p>
                <p className="text-xs text-slate-400">Bounded & Verified</p>
              </div>
              <div>
                <p className="font-mono text-lg font-bold text-emerald-400">Auto-Recover</p>
                <p className="text-xs text-slate-400">Heartbeat Failover</p>
              </div>
              <div>
                <p className="font-mono text-lg font-bold text-blue-400">WebSockets</p>
                <p className="text-xs text-slate-400">Live Telemetry</p>
              </div>
            </div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, scale: 0.97 }}
            animate={{ opacity: 1, scale: 1 }}
            transition={{ duration: 0.5, delay: 0.1 }}
            className="lg:col-span-6"
          >
            <HeroNetworkVisual />
          </motion.div>
        </div>
      </section>

      {/* Section A: What is ComputeShare? */}
      <section id="concept" className="mx-auto max-w-7xl px-4 py-20 sm:px-6">
        <div className="grid gap-10 lg:grid-cols-12 lg:items-center">
          <div className="lg:col-span-5">
            <p className="font-mono text-xs font-semibold uppercase tracking-widest text-blue-400">
              01 // The Core Concept
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-white">
              What is ComputeShare?
            </h2>
            <p className="mt-4 text-sm leading-relaxed text-slate-300">
              Instead of saturating one computer to crunch millions of prime numbers, matrix rows, or Monte Carlo
              samples sequentially, ComputeShare partitions each task into independent deterministic chunks and
              dispatches them across a pool of authorized machines simultaneously.
            </p>
            <div className="mt-6 flex items-center gap-3 rounded-xl border border-emerald-500/25 bg-emerald-500/5 p-4">
              <Lock className="h-5 w-5 shrink-0 text-emerald-400" />
              <p className="text-xs leading-relaxed text-slate-300">
                <strong className="text-emerald-300">Zero Arbitrary Execution:</strong> Workers only execute signed,
                bounded mathematical and numerical handlers—never arbitrary uploaded scripts or shell commands.
              </p>
            </div>
          </div>

          <div className="grid gap-4 sm:grid-cols-2 lg:col-span-7">
            <div className="glass-panel rounded-xl p-5">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-200">
                <Server className="h-4 w-4 text-slate-400" />
                Single-Computer Bottleneck
              </div>
              <p className="mt-2 text-xs leading-relaxed text-slate-400">
                One machine processes Chunk 1 → Chunk 2 → Chunk 3 → Chunk 4 sequentially while peer lab computers sit
                90% idle.
              </p>
              <div className="mt-4 space-y-2 font-mono text-[11px] text-slate-400">
                <div className="h-2 w-full rounded bg-slate-800 overflow-hidden">
                  <div className="h-full w-1/4 bg-slate-500" />
                </div>
                <p>Elapsed: 4× T_chunk</p>
              </div>
            </div>

            <div className="glass-panel rounded-xl border-blue-500/30 p-5">
              <div className="flex items-center gap-2 text-sm font-semibold text-blue-300">
                <Terminal className="h-4 w-4 text-blue-400" />
                ComputeShare Collective
              </div>
              <p className="mt-2 text-xs leading-relaxed text-slate-300">
                Four authorized workers execute Chunks 1–4 concurrently; the coordinator verifies digests and merges the
                final answer.
              </p>
              <div className="mt-4 space-y-2 font-mono text-[11px] text-emerald-400">
                <div className="grid grid-cols-4 gap-1">
                  <div className="h-2 rounded bg-blue-500" />
                  <div className="h-2 rounded bg-purple-500" />
                  <div className="h-2 rounded bg-emerald-500" />
                  <div className="h-2 rounded bg-blue-400" />
                </div>
                <p>Parallel Execution • Real Speedup</p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Section B: How It Works */}
      <section id="how-it-works" className="border-y border-slate-800/70 bg-[#0B101D]/60 py-20">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <div className="max-w-2xl">
            <p className="font-mono text-xs font-semibold uppercase tracking-widest text-purple-400">
              02 // Execution Lifecycle
            </p>
            <h2 className="mt-2 text-3xl font-bold tracking-tight text-white">How It Works</h2>
          </div>

          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {STEPS.map((s) => (
              <div key={s.num} className="glass-panel rounded-xl p-5 flex flex-col justify-between">
                <div>
                  <span className="font-mono text-xs font-bold text-blue-400">{s.num}</span>
                  <h3 className="mt-2 text-base font-semibold text-white">{s.title}</h3>
                  <p className="mt-2 text-xs leading-relaxed text-slate-400">{s.desc}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Section C: Key Features */}
      <section id="features" className="mx-auto max-w-7xl px-4 py-20 sm:px-6">
        <div className="max-w-2xl">
          <p className="font-mono text-xs font-semibold uppercase tracking-widest text-emerald-400">
            03 // Core Architecture
          </p>
          <h2 className="mt-2 text-3xl font-bold tracking-tight text-white">
            Engineered for Genuine Distributed Reliability
          </h2>
        </div>

        <div className="mt-10 grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f) => {
            const Icon = f.icon;
            return (
              <div key={f.title} className="glass-panel rounded-xl p-6 transition hover:border-slate-700">
                <div className={`inline-flex h-10 w-10 items-center justify-center rounded-lg border ${f.accent}`}>
                  <Icon className="h-5 w-5" />
                </div>
                <h3 className="mt-4 text-base font-semibold text-white">{f.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-400">{f.desc}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* Section D: Technology Stack */}
      <section id="stack" className="border-t border-slate-800/70 bg-[#0B101D]/60 py-16">
        <div className="mx-auto max-w-7xl px-4 sm:px-6">
          <p className="font-mono text-xs font-semibold uppercase tracking-widest text-blue-400">
            04 // Technology Stack
          </p>
          <h2 className="mt-2 text-2xl font-bold text-white">Open, Reliable, Local-First Infrastructure</h2>

          <div className="mt-8 grid gap-6 md:grid-cols-3">
            {STACK.map((col) => (
              <div key={col.group} className="glass-panel rounded-xl p-5">
                <h3 className="text-sm font-semibold text-slate-200">{col.group}</h3>
                <div className="mt-4 flex flex-wrap gap-2">
                  {col.items.map((item) => (
                    <span
                      key={item}
                      className="rounded-md border border-slate-700/80 bg-[#080B14] px-2.5 py-1 font-mono text-xs text-slate-300"
                    >
                      {item}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Section E: Footer */}
      <footer className="border-t border-slate-800/80 py-10">
        <div className="mx-auto flex max-w-7xl flex-col items-start justify-between gap-4 px-4 sm:flex-row sm:items-center sm:px-6">
          <div>
            <p className="text-sm font-semibold text-white">ComputeShare 2.0</p>
            <p className="mt-1 text-xs text-slate-400">
              Built for CodeBuild 2.0 (24-Hour Hackathon) • Delhi Technological University
            </p>
          </div>
          <div className="flex items-center gap-5 text-xs text-slate-400">
            <Link to="/login" className="hover:text-white">Sign In</Link>
            <Link to="/register" className="hover:text-white">Create Account</Link>
            <Link to="/dashboard" className="hover:text-white">Control Center</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}

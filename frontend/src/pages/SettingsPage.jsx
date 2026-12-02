import React, { useState } from 'react';
import { KeyRound, Shield, Terminal, User } from 'lucide-react';
import EnrollmentBanner from '../components/EnrollmentBanner';
import { useAuth } from '../hooks/useAuth';
import { api } from '../services/api';

export default function SettingsPage() {
  const { user, logout } = useAuth();
  const [tokenInfo, setTokenInfo] = useState(null);
  const [error, setError] = useState('');

  const handleIssueToken = async () => {
    setError('');
    try {
      const res = await api.auth.createEnrollmentToken();
      setTokenInfo(res);
    } catch (err) {
      setError(err.message || 'Failed to generate enrollment token');
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight text-white">Settings &amp; Security</h1>
        <p className="text-sm text-slate-400">
          Manage operator session credentials, worker enrollment tokens, and cluster security guardrails.
        </p>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-3.5 text-xs text-rose-300">
          {error}
        </div>
      )}

      <div className="grid gap-5 lg:grid-cols-2">
        {/* Operator Profile */}
        <div className="glass-panel rounded-xl p-5 space-y-4">
          <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
            <User className="h-4 w-4 text-blue-400" />
            <h2 className="text-sm font-semibold text-white">Operator Account</h2>
          </div>

          <div className="space-y-2.5 text-xs">
            <div className="flex justify-between">
              <span className="text-slate-400">Name</span>
              <span className="font-medium text-white">{user?.full_name}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Email</span>
              <span className="font-mono text-slate-200">{user?.email}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">Role</span>
              <span className="font-mono uppercase text-blue-400">{user?.role}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-slate-400">User ID</span>
              <span className="font-mono text-slate-400">{user?.id}</span>
            </div>
          </div>

          <button
            onClick={logout}
            className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-2 text-xs font-medium text-rose-300 hover:bg-rose-500/20"
          >
            Terminate Active Session
          </button>
        </div>

        {/* Security Posture */}
        <div className="glass-panel rounded-xl p-5 space-y-4">
          <div className="flex items-center gap-2 border-b border-slate-800 pb-3">
            <Shield className="h-4 w-4 text-emerald-400" />
            <h2 className="text-sm font-semibold text-white">Security &amp; Execution Guardrails</h2>
          </div>

          <ul className="space-y-2.5 text-xs text-slate-300">
            <li className="flex items-start gap-2">
              <span className="mt-1 h-1.5 w-1.5 rounded-full bg-emerald-400 shrink-0" />
              <span>
                <strong>Bounded Workload Registry:</strong> Only predefined summation, prime sieve, matrix
                multiplication, and numerical simulation handlers are permitted. Arbitrary code/shell execution is
                blocked at schema and worker level.
              </span>
            </li>
            <li className="flex items-start gap-2">
              <span className="mt-1 h-1.5 w-1.5 rounded-full bg-emerald-400 shrink-0" />
              <span>
                <strong>Device-Specific Credentials:</strong> Every worker node authenticates using signed registration
                JWTs and SHA-256 hashed high-entropy device secrets (<code className="font-mono">X-Worker-Secret</code>).
              </span>
            </li>
            <li className="flex items-start gap-2">
              <span className="mt-1 h-1.5 w-1.5 rounded-full bg-emerald-400 shrink-0" />
              <span>
                <strong>Independent Spot Verification:</strong> Coordinator independently recomputes chunk subsets and
                rejects duplicate or tampered results.
              </span>
            </li>
          </ul>
        </div>
      </div>

      {/* Worker Enrollment CLI */}
      <div className="glass-panel rounded-xl p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3">
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-purple-400" />
            <h2 className="text-sm font-semibold text-white">Worker Enrollment Token &amp; CLI</h2>
          </div>
          <button
            onClick={handleIssueToken}
            className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-blue-500"
          >
            <Terminal className="h-3.5 w-3.5" />
            Generate Enrollment Token
          </button>
        </div>

        <p className="text-xs text-slate-400">
          Use an enrollment token to connect external computers on your LAN or launch multiple local worker processes
          with distinct <code className="font-mono text-slate-200">--name</code> flags.
        </p>

        <EnrollmentBanner enrollData={tokenInfo} />
      </div>
    </div>
  );
}

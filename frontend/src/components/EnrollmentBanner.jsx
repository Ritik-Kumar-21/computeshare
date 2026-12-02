import React, { useState } from 'react';
import { Check, Copy, Laptop, Server, X } from 'lucide-react';

function CopyCommandRow({ label, hint, command, icon: Icon }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    if (!command) return;
    navigator.clipboard.writeText(command);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="inline-flex items-center gap-1.5 font-semibold text-slate-200">
          <Icon className="h-3.5 w-3.5 text-blue-400" />
          {label}
        </span>
        <span className="text-[11px] text-slate-400">{hint}</span>
      </div>
      <div className="flex items-center justify-between gap-2 rounded-lg border border-slate-800 bg-[#080B14] p-2.5">
        <code className="overflow-x-auto font-mono text-xs text-emerald-300 whitespace-nowrap">
          {command}
        </code>
        <button
          type="button"
          onClick={handleCopy}
          className="shrink-0 inline-flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-800 px-2.5 py-1 text-xs font-medium text-slate-200 hover:bg-slate-700"
        >
          {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
          {copied ? 'Copied' : 'Copy'}
        </button>
      </div>
    </div>
  );
}

export default function EnrollmentBanner({ enrollData, onClose }) {
  if (!enrollData) return null;

  return (
    <div className="glass-panel rounded-xl border-blue-500/30 p-5 space-y-4">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h2 className="text-sm font-semibold text-blue-300">Worker Enrollment Commands Ready</h2>
          <p className="mt-1 text-xs text-slate-400">
            Add <code className="font-mono text-slate-200">--name Laptop-02</code> to label each machine. Token
            expires in {enrollData.expires_in_hours}h.
          </p>
        </div>
        {onClose && (
          <button onClick={onClose} className="text-slate-400 hover:text-white">
            <X className="h-4 w-4" />
          </button>
        )}
      </div>

      <CopyCommandRow
        icon={Laptop}
        label="Remote Computer on LAN / Wi-Fi"
        hint={`Connects to ${enrollData.coordinator_url}`}
        command={enrollData.cli_command}
      />

      {enrollData.local_cli_command && (
        <CopyCommandRow
          icon={Server}
          label="Local Terminal on Coordinator Machine"
          hint={`Connects to ${enrollData.local_coordinator_url}`}
          command={enrollData.local_cli_command}
        />
      )}
    </div>
  );
}

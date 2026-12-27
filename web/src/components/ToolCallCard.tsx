"use client";

import { useState } from "react";
import { ChevronDown, ChevronRight, CheckCircle2, AlertTriangle, Loader2, Wrench } from "lucide-react";
import type { ToolCallTrace } from "@/lib/types";

export function ToolCallCard({ trace }: { trace: ToolCallTrace }) {
  const [open, setOpen] = useState(trace.status === "error");

  const statusColor =
    trace.status === "running"
      ? "border-amber-200 bg-amber-50/70"
      : trace.status === "error"
      ? "border-red-200 bg-red-50/70"
      : "border-emerald-200 bg-emerald-50/50";

  return (
    <div className={`rounded-lg border text-xs ${statusColor} overflow-hidden`}>
      <button
        type="button"
        onClick={() => setOpen(!open)}
        className="w-full flex items-center justify-between px-3 py-2 text-left hover:bg-black/5 transition"
      >
        <div className="flex items-center gap-2 min-w-0">
          {trace.status === "running" ? (
            <Loader2 className="w-3.5 h-3.5 animate-spin text-amber-600 shrink-0" />
          ) : trace.status === "error" ? (
            <AlertTriangle className="w-3.5 h-3.5 text-red-600 shrink-0" />
          ) : (
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
          )}
          <Wrench className="w-3 h-3 text-stone-500 shrink-0" />
          <span className="font-mono font-semibold text-stone-800 truncate">{trace.name}</span>
          {trace.latency_ms !== undefined && (
            <span className="text-[11px] text-stone-500 shrink-0">{trace.latency_ms}ms</span>
          )}
        </div>
        {open ? (
          <ChevronDown className="w-3.5 h-3.5 text-stone-500 shrink-0" />
        ) : (
          <ChevronRight className="w-3.5 h-3.5 text-stone-500 shrink-0" />
        )}
      </button>

      {open && (
        <div className="border-t border-black/10 bg-white/80 p-3 space-y-2">
          <div>
            <div className="text-[10px] font-semibold uppercase tracking-wide text-stone-400 mb-1">
              Input Args
            </div>
            <pre className="text-[11px] font-mono bg-stone-50 border border-stone-200 rounded p-2 overflow-x-auto max-h-36">
              {JSON.stringify(trace.args, null, 2)}
            </pre>
          </div>
          {trace.result !== undefined && (
            <div>
              <div className="text-[10px] font-semibold uppercase tracking-wide text-stone-400 mb-1">
                Output
              </div>
              <pre className="text-[11px] font-mono bg-stone-50 border border-stone-200 rounded p-2 overflow-x-auto max-h-48">
                {JSON.stringify(trace.result, null, 2)}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

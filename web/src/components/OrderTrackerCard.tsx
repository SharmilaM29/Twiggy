"use client";

import { useEffect, useState } from "react";
import { FastForward, XCircle, CheckCircle2, Truck, ChefHat, ClipboardCheck, Package } from "lucide-react";
import { API_BASE, api, getStoredToken } from "@/lib/api";
import type { Order } from "@/lib/types";

const STAGES = [
  { key: "PLACED", label: "Placed", icon: ClipboardCheck },
  { key: "ACCEPTED", label: "Accepted", icon: CheckCircle2 },
  { key: "PREPARING", label: "Preparing", icon: ChefHat },
  { key: "OUT_FOR_DELIVERY", label: "On the way", icon: Truck },
  { key: "DELIVERED", label: "Delivered", icon: Package },
];

export function OrderTrackerCard({
  initialOrder,
  onOrderUpdated,
}: {
  initialOrder: Order;
  onOrderUpdated?: (order: Order) => void;
}) {
  const [order, setOrder] = useState<Order>(initialOrder);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setOrder(initialOrder);
  }, [initialOrder]);

  // G3: Live order tracking via SSE
  useEffect(() => {
    if (order.status === "DELIVERED" || order.status === "CANCELLED") return;
    const token = getStoredToken();
    if (!token) return;

    const url = `${API_BASE}/api/orders/${encodeURIComponent(order.id)}/stream?token=${encodeURIComponent(
      token
    )}`;
    const es = new EventSource(url);
    es.addEventListener("status", (ev) => {
      try {
        const updated: Order = JSON.parse((ev as MessageEvent).data);
        setOrder(updated);
        onOrderUpdated?.(updated);
        if (updated.status === "DELIVERED" || updated.status === "CANCELLED") {
          es.close();
        }
      } catch {
        // ignore malformed event
      }
    });
    es.onerror = () => {
      es.close();
    };
    return () => es.close();
  }, [order.id, order.status, onOrderUpdated]);

  const currentIdx = STAGES.findIndex((s) => s.key === order.status);
  const isCancelled = order.status === "CANCELLED";

  const handleAdvance = async () => {
    setBusy(true);
    try {
      const updated = await api.advanceOrder(order.id);
      setOrder(updated);
      onOrderUpdated?.(updated);
    } finally {
      setBusy(false);
    }
  };

  const handleCancel = async () => {
    setBusy(true);
    try {
      const updated = await api.cancelOrder(order.id);
      setOrder(updated);
      onOrderUpdated?.(updated);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-xl border border-stone-200 bg-white shadow-sm p-4 space-y-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-xs font-bold text-stone-700">{order.id}</span>
            <span
              className={`text-[10px] font-semibold uppercase px-2 py-0.5 rounded-full ${
                isCancelled
                  ? "bg-red-100 text-red-700"
                  : order.status === "DELIVERED"
                  ? "bg-emerald-100 text-emerald-700"
                  : "bg-twiggy-100 text-twiggy-700"
              }`}
            >
              {order.status.replace(/_/g, " ")}
            </span>
          </div>
          <h4 className="font-semibold text-stone-900 mt-0.5">{order.restaurant_name}</h4>
          <p className="text-xs text-stone-500">
            ₹{order.total} · ETA {order.eta_minutes} min · {order.delivery_address}
          </p>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          {!isCancelled && order.status !== "DELIVERED" && (
            <button
              type="button"
              disabled={busy}
              onClick={handleAdvance}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[11px] font-medium bg-stone-100 hover:bg-stone-200 text-stone-700 transition"
              title="Advance simulator status"
            >
              <FastForward className="w-3 h-3" /> Next
            </button>
          )}
          {order.cancellable && (
            <button
              type="button"
              disabled={busy}
              onClick={handleCancel}
              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[11px] font-medium bg-red-50 hover:bg-red-100 text-red-700 transition"
            >
              <XCircle className="w-3 h-3" /> Cancel
            </button>
          )}
        </div>
      </div>

      {!isCancelled && (
        <div className="flex items-center justify-between gap-1 pt-1">
          {STAGES.map((stage, idx) => {
            const Icon = stage.icon;
            const done = idx <= currentIdx;
            return (
              <div key={stage.key} className="flex-1 flex flex-col items-center text-center gap-1">
                <div
                  className={`w-7 h-7 rounded-full flex items-center justify-center transition ${
                    done ? "bg-twiggy-500 text-white" : "bg-stone-100 text-stone-400"
                  }`}
                >
                  <Icon className="w-3.5 h-3.5" />
                </div>
                <span
                  className={`text-[10px] leading-tight ${
                    done ? "text-stone-800 font-medium" : "text-stone-400"
                  }`}
                >
                  {stage.label}
                </span>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

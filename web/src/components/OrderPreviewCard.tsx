"use client";

import { useState } from "react";
import { ShieldAlert, Clock, MapPin, CheckCircle } from "lucide-react";
import type { OrderPreview } from "@/lib/types";

interface Props {
  preview: OrderPreview;
  onConfirm: (preview: OrderPreview, highValueConfirmed: boolean) => Promise<void>;
  disabled?: boolean;
}

export function OrderPreviewCard({ preview, onConfirm, disabled }: Props) {
  const [highValueAck, setHighValueAck] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const needsExtra = preview.requires_extra_confirmation;
  const canSubmit = !disabled && !submitting && (!needsExtra || highValueAck);

  const handleConfirm = async () => {
    setSubmitting(true);
    try {
      await onConfirm(preview, needsExtra ? highValueAck : false);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="rounded-xl border border-twiggy-200 bg-white shadow-sm p-4 space-y-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <span className="inline-block text-[10px] font-semibold uppercase tracking-wider bg-twiggy-100 text-twiggy-700 px-2 py-0.5 rounded-full">
            Order Preview
          </span>
          <h4 className="font-semibold text-stone-900 mt-1">{preview.restaurant_name}</h4>
          <div className="flex items-center gap-3 text-xs text-stone-500 mt-0.5">
            <span className="flex items-center gap-1">
              <Clock className="w-3 h-3" /> {preview.eta_minutes} min
            </span>
            <span className="flex items-center gap-1 truncate max-w-[200px]">
              <MapPin className="w-3 h-3 shrink-0" /> {preview.delivery_address}
            </span>
          </div>
        </div>
        <div className="text-right">
          <div className="text-xs text-stone-400">Total</div>
          <div className="text-lg font-bold text-stone-900">₹{preview.total}</div>
        </div>
      </div>

      <div className="divide-y divide-stone-100 border-y border-stone-100 py-1">
        {preview.items.map((item) => (
          <div key={item.dish_id} className="flex items-center justify-between py-1.5 text-sm">
            <span className="text-stone-800">
              {item.quantity} × {item.name}
            </span>
            <span className="font-medium text-stone-700">₹{item.line_total}</span>
          </div>
        ))}
      </div>

      <div className="text-xs text-stone-500 space-y-1">
        <div className="flex justify-between">
          <span>Subtotal</span>
          <span>₹{preview.subtotal}</span>
        </div>
        <div className="flex justify-between">
          <span>Delivery fee</span>
          <span>{preview.delivery_fee === 0 ? "FREE" : `₹${preview.delivery_fee}`}</span>
        </div>
        <div className="flex justify-between">
          <span>Taxes (5%)</span>
          <span>₹{preview.tax}</span>
        </div>
      </div>

      {needsExtra && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 space-y-2">
          <div className="flex items-start gap-2 text-xs text-amber-900">
            <ShieldAlert className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
            <p>
              <strong>High-value order check:</strong> Total ₹{preview.total} exceeds ₹
              {preview.extra_confirmation_threshold.toLocaleString("en-IN")}. Please double-confirm
              before placing.
            </p>
          </div>
          <label className="flex items-center gap-2 text-xs font-medium text-amber-950 cursor-pointer">
            <input
              type="checkbox"
              checked={highValueAck}
              onChange={(e) => setHighValueAck(e.target.checked)}
              className="rounded border-amber-400 text-twiggy-600 focus:ring-twiggy-500"
            />
            Yes, I confirm placing this ₹{preview.total} order.
          </label>
        </div>
      )}

      <div className="flex items-center justify-between gap-2 pt-1">
        <span className="font-mono text-[10px] text-stone-400 truncate">
          ID: {preview.confirmation_id}
        </span>
        <button
          type="button"
          onClick={handleConfirm}
          disabled={!canSubmit}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg text-sm font-semibold bg-twiggy-500 text-white hover:bg-twiggy-600 disabled:opacity-45 disabled:cursor-not-allowed transition shrink-0"
        >
          <CheckCircle className="w-4 h-4" />
          {submitting ? "Placing..." : "Yes, Place Order"}
        </button>
      </div>
    </div>
  );
}

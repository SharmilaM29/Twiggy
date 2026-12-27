"use client";

import { ShoppingBag, Minus, Plus, Trash2, ShieldAlert, Clock } from "lucide-react";
import type { Cart } from "@/lib/types";

interface Props {
  cart: Cart | null;
  loading?: boolean;
  onUpdateQty: (dishId: string, quantity: number) => Promise<void>;
  onClear: () => Promise<void>;
  onPreview: () => Promise<void>;
}

export function CartPanel({ cart, loading, onUpdateQty, onClear, onPreview }: Props) {
  const hasItems = cart && cart.items.length > 0;

  return (
    <div className="flex flex-col h-full">
      <div className="flex items-center justify-between pb-3 border-b border-stone-200">
        <div className="flex items-center gap-2">
          <ShoppingBag className="w-4 h-4 text-twiggy-600" />
          <h3 className="font-semibold text-stone-900">Live Cart</h3>
          {hasItems && (
            <span className="text-xs font-semibold bg-twiggy-100 text-twiggy-700 px-2 py-0.5 rounded-full">
              {cart.item_count}
            </span>
          )}
        </div>
        {hasItems && (
          <button
            type="button"
            onClick={onClear}
            className="text-xs text-stone-400 hover:text-red-600 flex items-center gap-1 transition"
          >
            <Trash2 className="w-3.5 h-3.5" /> Clear
          </button>
        )}
      </div>

      {!hasItems ? (
        <div className="flex-1 flex flex-col items-center justify-center text-center py-10 px-4 text-stone-400">
          <ShoppingBag className="w-10 h-10 mb-2 opacity-30" />
          <p className="text-sm font-medium text-stone-500">Your cart is empty</p>
          <p className="text-xs mt-1">
            Ask Genie to find dishes matching your diet, allergens, and budget.
          </p>
        </div>
      ) : (
        <div className="flex-1 flex flex-col justify-between pt-3 space-y-4 overflow-y-auto scrollbar-thin">
          <div className="space-y-3">
            <div className="flex items-center justify-between bg-stone-50 rounded-lg px-3 py-2">
              <div className="min-w-0">
                <div className="text-xs text-stone-500">Ordering from</div>
                <div className="text-sm font-semibold text-stone-900 truncate">
                  {cart.restaurant_name}
                </div>
              </div>
              {cart.eta_minutes && (
                <div className="text-xs font-medium text-stone-600 flex items-center gap-1 shrink-0">
                  <Clock className="w-3.5 h-3.5 text-twiggy-500" />
                  {cart.eta_minutes}m
                </div>
              )}
            </div>

            <div className="divide-y divide-stone-100">
              {cart.items.map((item) => (
                <div key={item.dish_id} className="py-2.5 flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span
                        className={`w-2.5 h-2.5 rounded-sm border shrink-0 flex items-center justify-center ${
                          item.veg_type === "veg"
                            ? "border-emerald-600"
                            : item.veg_type === "egg"
                            ? "border-amber-500"
                            : "border-red-600"
                        }`}
                      >
                        <span
                          className={`w-1.5 h-1.5 rounded-full ${
                            item.veg_type === "veg"
                              ? "bg-emerald-600"
                              : item.veg_type === "egg"
                              ? "bg-amber-500"
                              : "bg-red-600"
                          }`}
                        />
                      </span>
                      <span className="text-sm font-medium text-stone-900 truncate">
                        {item.name}
                      </span>
                    </div>
                    <div className="text-[11px] text-stone-500 mt-0.5 pl-4">
                      ₹{item.unit_price} each · Spice {item.spice_level}/5
                      {item.jain_friendly ? " · Jain" : ""}
                    </div>
                  </div>
                  <div className="flex flex-col items-end gap-1 shrink-0">
                    <div className="inline-flex items-center border border-stone-200 rounded-md overflow-hidden bg-white">
                      <button
                        type="button"
                        onClick={() => onUpdateQty(item.dish_id, item.quantity - 1)}
                        className="p-1 hover:bg-stone-100 text-stone-600"
                        aria-label="Decrease quantity"
                      >
                        <Minus className="w-3 h-3" />
                      </button>
                      <span className="px-2 text-xs font-semibold text-stone-800">
                        {item.quantity}
                      </span>
                      <button
                        type="button"
                        onClick={() => onUpdateQty(item.dish_id, item.quantity + 1)}
                        className="p-1 hover:bg-stone-100 text-stone-600"
                        aria-label="Increase quantity"
                      >
                        <Plus className="w-3 h-3" />
                      </button>
                    </div>
                    <span className="text-xs font-semibold text-stone-700">₹{item.line_total}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="border-t border-stone-200 pt-3 space-y-2.5">
            {cart.requires_extra_confirmation && (
              <div className="flex items-start gap-2 rounded-lg border border-amber-300 bg-amber-50 p-2.5 text-[11px] text-amber-900">
                <ShieldAlert className="w-4 h-4 text-amber-600 shrink-0" />
                <span>Total exceeds ₹2,000 — extra confirmation required before placing.</span>
              </div>
            )}

            {cart.budget && !cart.within_budget && (
              <div className="text-[11px] text-orange-700 bg-orange-50 border border-orange-200 rounded-lg px-2.5 py-1.5">
                Above your default budget of ₹{cart.budget}.
              </div>
            )}

            <div className="space-y-1 text-xs text-stone-600">
              <div className="flex justify-between">
                <span>Subtotal</span>
                <span>₹{cart.subtotal}</span>
              </div>
              <div className="flex justify-between">
                <span>Delivery fee</span>
                <span>{cart.delivery_fee === 0 ? "FREE" : `₹${cart.delivery_fee}`}</span>
              </div>
              <div className="flex justify-between">
                <span>Tax (5%)</span>
                <span>₹{cart.tax}</span>
              </div>
              <div className="flex justify-between text-sm font-bold text-stone-900 pt-1 border-t border-stone-100">
                <span>Total</span>
                <span>₹{cart.total}</span>
              </div>
            </div>

            <button
              type="button"
              disabled={loading}
              onClick={onPreview}
              className="w-full py-2.5 rounded-xl bg-twiggy-500 hover:bg-twiggy-600 text-white font-semibold text-sm transition disabled:opacity-50"
            >
              Preview Order & Confirm
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

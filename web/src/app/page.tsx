
"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import {
  Flame,
  Send,
  User as UserIcon,
  LogOut,
  RotateCcw,
  ShoppingBag,
  ClipboardList,
  ShieldCheck,
  Sparkles,
  UtensilsCrossed,
  MapPin,
  Leaf,
} from "lucide-react";

import {
  API_BASE,
  api,
  getStoredToken,
  setStoredToken,
} from "@/lib/api";

import type {
  Cart,
  ChatMessage,
  Order,
  OrderPreview,
  ToolCallTrace,
  User,
} from "@/lib/types";

import { ToolCallCard } from "@/components/ToolCallCard";
import { OrderPreviewCard } from "@/components/OrderPreviewCard";
import { OrderTrackerCard } from "@/components/OrderTrackerCard";
import { CartPanel } from "@/components/CartPanel";

const SUGGESTED_PROMPTS = [
  "Order something spicy under ₹350 that arrives quickly",
  "Show me Jain-friendly options nearby",
  "Order from Dosa Junction 7 (R007)",
  "Order 10 Mysore Masala Dosas for the office",
];

function uid(prefix: string) {
  return `${prefix}_${Math.random().toString(36).slice(2, 10)}`;
}

export default function HomePage() {
  const router = useRouter();

  const [user, setUser] = useState<User | null>(null);
  const [authChecking, setAuthChecking] = useState(true);
  const [cart, setCart] = useState<Cart | null>(null);
  const [orders, setOrders] = useState<Order[]>([]);
  const [rightTab, setRightTab] = useState<"cart" | "orders">("cart");

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [sessionId] = useState(
    () => `web_${Math.random().toString(36).slice(2, 8)}`
  );

  const endRef = useRef<HTMLDivElement>(null);

  const refreshState = useCallback(async () => {
    try {
      const [c, o] = await Promise.all([
        api.getCart(),
        api.listOrders(),
      ]);

      setCart(c);
      setOrders(o.orders);
    } catch {
      // Ignore temporary refresh errors.
    }
  }, []);

  useEffect(() => {
    const token = getStoredToken();

    if (!token) {
      router.replace("/login");
      return;
    }

    api
      .getProfile()
      .then((u) => {
        setUser(u);
        return refreshState();
      })
      .catch(() => {
        setStoredToken(null);
        router.replace("/login");
      })
      .finally(() => setAuthChecking(false));
  }, [refreshState, router]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, streaming]);

  const handleLogout = () => {
    setStoredToken(null);
    setUser(null);
    setCart(null);
    setOrders([]);
    setMessages([]);
    router.replace("/login");
  };

  const sendMessage = async (textOverride?: string) => {
    const msg = (textOverride ?? input).trim();

    if (!msg || streaming) return;

    setInput("");

    const userMsg: ChatMessage = {
      id: uid("u"),
      role: "user",
      content: msg,
    };

    const assistantId = uid("a");

    const assistantMsg: ChatMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
      toolCalls: [],
    };

    setMessages((prev) => [...prev, userMsg, assistantMsg]);
    setStreaming(true);

    try {
      const token = getStoredToken();

      const res = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          message: msg,
          session_id: sessionId,
        }),
      });

      if (!res.ok || !res.body) {
        const errText = await res.text();
        throw new Error(errText || `Chat request failed (${res.status})`);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      const updateAssistant = (
        fn: (m: ChatMessage) => ChatMessage
      ) => {
        setMessages((prev) =>
          prev.map((m) => (m.id === assistantId ? fn(m) : m))
        );
      };

      while (true) {
        const { done, value } = await reader.read();

        if (done) break;

        buffer += decoder.decode(value, { stream: true });

        const chunks = buffer.split("\n\n");
        buffer = chunks.pop() || "";

        for (const chunk of chunks) {
          const lines = chunk.split("\n");
          let eventName = "message";
          let dataLine = "";

          for (const line of lines) {
            if (line.startsWith("event:")) {
              eventName = line.slice(6).trim();
            } else if (line.startsWith("data:")) {
              dataLine += line.slice(5).trim();
            }
          }

          if (!dataLine) continue;

          let payload: Record<string, unknown>;

          try {
            payload = JSON.parse(dataLine);
          } catch {
            continue;
          }

          if (eventName === "token") {
            const delta = String(payload.text || "");

            updateAssistant((m) => ({
              ...m,
              content: m.content + delta,
            }));
          } else if (eventName === "tool_start") {
            const trace: ToolCallTrace = {
              id: String(payload.call_id),
              name: String(payload.name),
              args:
                (payload.args as Record<string, unknown>) || {},
              status: "running",
            };

            updateAssistant((m) => ({
              ...m,
              toolCalls: [...(m.toolCalls || []), trace],
            }));
          } else if (eventName === "tool_end") {
            const callId = String(payload.call_id);
            const result =
              (payload.result as Record<string, unknown>) || {};
            const isError = Boolean(payload.is_error);
            const latency = payload.latency_ms as number | undefined;

            updateAssistant((m) => {
              const next: ChatMessage = {
                ...m,
                toolCalls: (m.toolCalls || []).map((tc) =>
                  tc.id === callId
                    ? {
                        ...tc,
                        result,
                        status: isError ? "error" : "ok",
                        latency_ms: latency,
                      }
                    : tc
                ),
              };

              if (
                !isError &&
                payload.name === "preview_order" &&
                result.confirmation_id
              ) {
                next.preview = result as unknown as OrderPreview;
              }

              if (
                !isError &&
                payload.name === "place_order" &&
                result.id
              ) {
                next.order = result as unknown as Order;
              }

              return next;
            });

            if (
              [
                "add_to_cart",
                "place_order",
                "cancel_order",
                "view_cart",
              ].includes(String(payload.name))
            ) {
              refreshState();
            }
          } else if (eventName === "error") {
            updateAssistant((m) => ({
              ...m,
              error: String(payload.message || "Something went wrong."),
            }));
          }
        }
      }
    } catch (err) {
      setMessages((prev) =>
        prev.map((m) =>
          m.id === assistantId
            ? {
                ...m,
                error:
                  err instanceof Error ? err.message : "Stream failed.",
              }
            : m
        )
      );
    } finally {
      setStreaming(false);
      refreshState();
    }
  };

  const handleConfirmPreview = async (
    preview: OrderPreview,
    highValueConfirmed: boolean
  ) => {
    try {
      const order = await api.placeOrder(
        preview.confirmation_id,
        highValueConfirmed
      );

      setMessages((prev) => [
        ...prev,
        {
          id: uid("a"),
          role: "assistant",
          content: `Your order **${order.id}** from ${order.restaurant_name} has been placed! Live status updates are streaming below.`,
          order,
        },
      ]);

      setRightTab("orders");
      await refreshState();
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: uid("a"),
          role: "assistant",
          content: "",
          error:
            err instanceof Error
              ? err.message
              : "Could not place order.",
        },
      ]);
    }
  };

  const handlePreviewFromCart = async () => {
    try {
      const preview = await api.previewOrder();

      setMessages((prev) => [
        ...prev,
        {
          id: uid("a"),
          role: "assistant",
          content: preview.requires_extra_confirmation
            ? `Here is your order preview. Since the total (₹${preview.total}) is above ₹2,000, please check the extra confirmation box and click **Yes, Place Order**.`
            : "Here is your order preview. Review the items and total, then click **Yes, Place Order** to confirm.",
          preview,
        },
      ]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        {
          id: uid("a"),
          role: "assistant",
          content: "",
          error:
            err instanceof Error
              ? err.message
              : "Could not preview order.",
        },
      ]);
    }
  };

  const handleResetChat = async () => {
    await api.resetChat(sessionId).catch(() => {});
    setMessages([]);
  };

  if (authChecking) {
    return (
      <div className="min-h-screen bg-[#fffaf3] flex flex-col items-center justify-center gap-4 text-stone-500">
        <div className="w-14 h-14 rounded-2xl bg-orange-500 text-white flex items-center justify-center shadow-lg shadow-orange-200">
          <Flame className="w-7 h-7" />
        </div>
        <p className="text-sm font-medium">Preparing your Twiggy experience...</p>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="min-h-screen bg-[#fffaf3] flex flex-col items-center justify-center px-4">
        <div className="max-w-xl text-center space-y-6">
          <div className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-orange-100 text-orange-700 text-xs font-semibold">
            <ShieldCheck className="w-4 h-4" />
            Powered by MCP · Food safety guardrails
          </div>

          <div className="w-16 h-16 rounded-3xl bg-orange-500 text-white mx-auto flex items-center justify-center shadow-lg">
            <Flame className="w-8 h-8" />
          </div>

          <h1 className="text-4xl font-extrabold tracking-tight text-stone-900">
            Twiggy <span className="text-orange-500">Genie</span>
          </h1>

          <p className="text-stone-600 leading-relaxed">
            Order food in plain English. Discover dishes, manage your cart,
            track orders, and keep your food preferences in mind.
          </p>

          <div className="flex flex-wrap items-center justify-center gap-3">
            <Link
              href="/signup"
              className="px-6 py-3 rounded-xl bg-orange-500 hover:bg-orange-600 text-white font-semibold text-sm shadow-lg shadow-orange-200 transition"
            >
              Get Started
            </Link>

            <Link
              href="/login"
              className="px-6 py-3 rounded-xl bg-white border border-stone-200 hover:bg-stone-50 text-stone-800 font-semibold text-sm transition"
            >
              Sign In
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="h-screen flex flex-col overflow-hidden bg-[#fffaf3]">
      {/* Header */}
      <header className="h-[68px] bg-white border-b border-orange-100 px-4 sm:px-6 flex items-center justify-between shrink-0 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-2xl bg-orange-500 text-white flex items-center justify-center shadow-md shadow-orange-200">
            <Flame className="w-5 h-5" />
          </div>

          <div>
            <div className="font-extrabold text-stone-900 tracking-tight">
              Twiggy <span className="text-orange-500">Genie</span>
            </div>
            <div className="text-[10px] text-stone-400 font-medium tracking-wider uppercase">
              Your personal food assistant
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 sm:gap-3">
          <div className="hidden xl:flex items-center gap-2 text-xs bg-orange-50 border border-orange-100 px-3 py-2 rounded-full text-stone-700">
            <MapPin className="w-3.5 h-3.5 text-orange-500" />
            <span className="font-semibold">{user.profile.city}</span>
            <span className="text-stone-300">|</span>
            <span className="uppercase font-semibold text-emerald-700">
              {user.profile.diet}
            </span>

            {user.profile.allergens.length > 0 && (
              <>
                <span className="text-stone-300">|</span>
                <span className="text-red-600">
                  Avoid: {user.profile.allergens.join(", ")}
                </span>
              </>
            )}

            <span className="text-stone-300">|</span>
            <span>₹{user.profile.budget}</span>
          </div>

          <Link
            href="/profile"
            className="inline-flex items-center gap-2 px-3 py-2 rounded-xl border border-stone-200 hover:border-orange-200 hover:bg-orange-50 text-xs font-semibold text-stone-700 transition"
          >
            <UserIcon className="w-4 h-4 text-orange-500" />
            <span className="hidden sm:inline">Profile</span>
          </Link>

          <button
            type="button"
            onClick={handleResetChat}
            className="p-2 rounded-xl border border-stone-200 hover:border-orange-200 hover:bg-orange-50 text-stone-500 transition"
            title="New chat"
          >
            <RotateCcw className="w-4 h-4" />
          </button>

          <button
            type="button"
            onClick={handleLogout}
            className="p-2 rounded-xl border border-stone-200 hover:border-red-200 hover:bg-red-50 hover:text-red-600 text-stone-500 transition"
            title="Logout"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </header>

      {/* Main workspace */}
      <div className="flex-1 flex min-h-0 overflow-hidden">
        {/* Chat area */}
        <main className="flex-1 flex flex-col min-w-0">
          <div className="flex-1 overflow-y-auto scrollbar-thin px-4 sm:px-6 py-6">
            <div className="max-w-3xl mx-auto space-y-6">
              {messages.length === 0 && (
                <div className="space-y-7">
                  {/* Welcome banner */}
                  <div className="relative overflow-hidden rounded-3xl min-h-[250px] flex items-end bg-stone-900">
                    <img
                      src="https://images.unsplash.com/photo-1547592180-85f173990554?w=1400&q=85"
                      alt="A selection of fresh delicious food"
                      className="absolute inset-0 w-full h-full object-cover opacity-75"
                    />

                    <div className="absolute inset-0 bg-gradient-to-r from-black/75 via-black/35 to-transparent" />

                    <div className="relative z-10 p-6 sm:p-8 max-w-xl text-white">
                      <div className="inline-flex items-center gap-2 rounded-full bg-white/20 backdrop-blur px-3 py-1.5 text-xs font-semibold mb-4">
                        <Sparkles className="w-3.5 h-3.5 text-orange-300" />
                        Your food journey starts here
                      </div>

                      <h1 className="text-3xl sm:text-4xl font-extrabold leading-tight">
                        Hi {user.name.split(" ")[0]},
                        <br />
                        what are you craving?
                      </h1>

                      <p className="mt-3 text-sm text-white/85 leading-relaxed">
                        Tell Genie what you feel like eating. We'll help you
                        explore dishes and place your order.
                      </p>
                    </div>
                  </div>

                  {/* Preferences strip */}
                  <div className="flex flex-wrap items-center gap-3 text-xs text-stone-600">
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-white border border-stone-200 px-3 py-2">
                      <Leaf className="w-3.5 h-3.5 text-emerald-600" />
                      {user.profile.diet}
                    </span>

                    <span className="inline-flex items-center gap-1.5 rounded-full bg-white border border-stone-200 px-3 py-2">
                      <ShieldCheck className="w-3.5 h-3.5 text-orange-500" />
                      Allergen-aware
                    </span>

                    <span className="inline-flex items-center gap-1.5 rounded-full bg-white border border-stone-200 px-3 py-2">
                      <ShoppingBag className="w-3.5 h-3.5 text-orange-500" />
                      Budget ₹{user.profile.budget}
                    </span>
                  </div>

                  {/* Suggested prompts */}
                  <div>
                    <div className="flex items-center justify-between mb-3">
                      <div>
                        <h2 className="font-bold text-stone-900">
                          Try asking Genie
                        </h2>
                        <p className="text-xs text-stone-500 mt-1">
                          Choose a suggestion or type your own request.
                        </p>
                      </div>
                      <Sparkles className="w-5 h-5 text-orange-400" />
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      {SUGGESTED_PROMPTS.map((prompt, index) => (
                        <button
                          key={prompt}
                          type="button"
                          onClick={() => sendMessage(prompt)}
                          className="group text-left p-4 rounded-2xl bg-white border border-stone-200 hover:border-orange-300 hover:bg-orange-50/60 transition shadow-sm hover:shadow-md"
                        >
                          <div className="flex items-start gap-3">
                            <div className="w-9 h-9 shrink-0 rounded-xl bg-orange-100 text-orange-600 flex items-center justify-center font-bold text-sm group-hover:bg-orange-500 group-hover:text-white transition">
                              {index + 1}
                            </div>
                            <div>
                              <p className="text-sm font-semibold text-stone-800 leading-relaxed">
                                {prompt}
                              </p>
                              <span className="text-[11px] text-orange-600 font-semibold mt-2 inline-flex items-center gap-1">
                                Ask Genie
                                <span aria-hidden="true">→</span>
                              </span>
                            </div>
                          </div>
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {/* Conversation */}
              {messages.map((m) => (
                <div
                  key={m.id}
                  className={`flex flex-col gap-2 ${
                    m.role === "user" ? "items-end" : "items-start"
                  }`}
                >
                  {m.toolCalls && m.toolCalls.length > 0 && (
                    <div className="w-full max-w-2xl space-y-2">
                      {m.toolCalls.map((tc) => (
                        <ToolCallCard key={tc.id} trace={tc} />
                      ))}
                    </div>
                  )}

                  {(m.content ||
                    (m.role === "assistant" &&
                      streaming &&
                      !m.error &&
                      !m.preview &&
                      !m.order)) && (
                    <div
                      className={`max-w-2xl rounded-2xl px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap shadow-sm ${
                        m.role === "user"
                          ? "bg-orange-500 text-white rounded-br-md"
                          : "bg-white border border-stone-200 text-stone-800 rounded-bl-md"
                      }`}
                    >
                      {m.content || (
                        <span className="text-stone-400 italic">
                          Genie is thinking...
                        </span>
                      )}
                    </div>
                  )}

                  {m.error && (
                    <div className="max-w-2xl rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700">
                      {m.error}
                    </div>
                  )}

                  {m.preview && (
                    <div className="w-full max-w-md">
                      <OrderPreviewCard
                        preview={m.preview}
                        onConfirm={handleConfirmPreview}
                      />
                    </div>
                  )}

                  {m.order && (
                    <div className="w-full max-w-lg">
                      <OrderTrackerCard
                        initialOrder={m.order}
                        onOrderUpdated={(updated) =>
                          setOrders((prev) =>
                            prev.map((o) =>
                              o.id === updated.id ? updated : o
                            )
                          )
                        }
                      />
                    </div>
                  )}
                </div>
              ))}

              <div ref={endRef} />
            </div>
          </div>

          {/* Chat input */}
          <div className="border-t border-orange-100 bg-white px-4 sm:px-6 py-4 shrink-0">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                sendMessage();
              }}
              className="max-w-3xl mx-auto"
            >
              <div className="flex items-center gap-2 rounded-2xl border border-stone-200 bg-stone-50 p-2 focus-within:border-orange-300 focus-within:ring-2 focus-within:ring-orange-100 transition">
                <div className="hidden sm:flex w-9 h-9 rounded-xl bg-orange-100 text-orange-600 items-center justify-center shrink-0">
                  <UtensilsCrossed className="w-4 h-4" />
                </div>

                <input
                  type="text"
                  value={input}
                  onChange={(e) => setInput(e.target.value)}
                  disabled={streaming}
                  placeholder="Tell Genie what you'd like to eat..."
                  className="flex-1 min-w-0 bg-transparent px-2 py-2 text-sm text-stone-800 placeholder:text-stone-400 outline-none disabled:opacity-60"
                />

                <button
                  type="submit"
                  disabled={streaming || !input.trim()}
                  className="inline-flex items-center justify-center gap-2 px-4 h-10 rounded-xl bg-orange-500 hover:bg-orange-600 text-white text-sm font-semibold disabled:opacity-40 disabled:cursor-not-allowed transition shrink-0 shadow-sm"
                >
                  <span className="hidden sm:inline">
                    {streaming ? "Sending" : "Send"}
                  </span>
                  <Send className="w-4 h-4" />
                </button>
              </div>

              <p className="text-[10px] text-stone-400 text-center mt-2">
                Twiggy Genie checks your saved food preferences and
                restrictions.
              </p>
            </form>
          </div>
        </main>

        {/* Cart and orders sidebar */}
        <aside className="hidden lg:flex w-80 xl:w-[380px] flex-col border-l border-orange-100 bg-white shrink-0">
          <div className="p-5 border-b border-stone-100">
            <h2 className="font-extrabold text-stone-900">
              Your food activity
            </h2>
            <p className="text-xs text-stone-500 mt-1">
              Manage your cart and keep track of orders.
            </p>
          </div>

          <div className="flex border-b border-stone-100 px-3">
            <button
              type="button"
              onClick={() => setRightTab("cart")}
              className={`flex-1 py-4 text-xs font-bold flex items-center justify-center gap-2 border-b-2 transition ${
                rightTab === "cart"
                  ? "border-orange-500 text-orange-600"
                  : "border-transparent text-stone-400 hover:text-stone-700"
              }`}
            >
              <ShoppingBag className="w-4 h-4" />
              Cart
              {cart && cart.item_count > 0 && (
                <span className="rounded-full bg-orange-100 text-orange-700 px-2 py-0.5 text-[10px]">
                  {cart.item_count}
                </span>
              )}
            </button>

            <button
              type="button"
              onClick={() => setRightTab("orders")}
              className={`flex-1 py-4 text-xs font-bold flex items-center justify-center gap-2 border-b-2 transition ${
                rightTab === "orders"
                  ? "border-orange-500 text-orange-600"
                  : "border-transparent text-stone-400 hover:text-stone-700"
              }`}
            >
              <ClipboardList className="w-4 h-4" />
              Orders
              {orders.length > 0 && (
                <span className="rounded-full bg-orange-100 text-orange-700 px-2 py-0.5 text-[10px]">
                  {orders.length}
                </span>
              )}
            </button>
          </div>

          <div className="flex-1 p-4 overflow-y-auto scrollbar-thin">
            {rightTab === "cart" ? (
              <CartPanel
                cart={cart}
                onUpdateQty={async (dishId, qty) => {
                  const c = await api.updateCartItem(dishId, qty);
                  setCart(c);
                }}
                onClear={async () => {
                  const c = await api.clearCart();
                  setCart(c);
                }}
                onPreview={handlePreviewFromCart}
              />
            ) : (
              <div className="space-y-3">
                {orders.length === 0 ? (
                  <div className="py-12 text-center">
                    <div className="w-12 h-12 rounded-2xl bg-orange-50 text-orange-400 flex items-center justify-center mx-auto mb-3">
                      <ClipboardList className="w-5 h-5" />
                    </div>
                    <p className="text-sm font-semibold text-stone-700">
                      No orders yet
                    </p>
                    <p className="text-xs text-stone-400 mt-1">
                      Your placed orders will appear here.
                    </p>
                  </div>
                ) : (
                  orders.map((o) => (
                    <OrderTrackerCard
                      key={o.id}
                      initialOrder={o}
                      onOrderUpdated={(updated) =>
                        setOrders((prev) =>
                          prev.map((x) =>
                            x.id === updated.id ? updated : x
                          )
                        )
                      }
                    />
                  ))
                )}
              </div>
            )}
          </div>

          <div className="border-t border-stone-100 p-4">
            <div className="flex items-center gap-2 text-[10px] text-stone-400">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
              Food preferences and safety checks are handled by the backend.
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}

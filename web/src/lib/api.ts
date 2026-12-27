import type { Cart, Order, OrderPreview, User, UserProfile } from "./types";

export const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") || "http://localhost:8000";

const TOKEN_KEY = "twiggy_genie_token";

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  status: number;
  code?: string;
  constructor(message: string, status: number, code?: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null
): Promise<T> {
  const tok = token !== undefined ? token : getStoredToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string>),
  };
  if (tok) headers.Authorization = `Bearer ${tok}`;

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const text = await res.text();
  let json: Record<string, unknown> | null = null;
  try {
    json = text ? JSON.parse(text) : null;
  } catch {
    json = null;
  }

  if (!res.ok) {
    const detail = json?.detail as Record<string, unknown> | string | undefined;
    const msg =
      typeof detail === "object" && detail?.message
        ? String(detail.message)
        : typeof detail === "string"
        ? detail
        : `Request failed (${res.status})`;
    const code = typeof detail === "object" && detail?.error ? String(detail.error) : undefined;
    throw new ApiError(msg, res.status, code);
  }
  return json as T;
}

export const api = {
  signup: (payload: {
    email: string;
    password: string;
    name: string;
    phone: string;
  }) =>
    apiFetch<{ token: string; user: User }>(
      "/api/auth/signup",
      { method: "POST", body: JSON.stringify(payload) },
      null
    ),

  login: (email: string, password: string) =>
    apiFetch<{ token: string; user: User }>(
      "/api/auth/login",
      { method: "POST", body: JSON.stringify({ email, password }) },
      null
    ),

  createEvalToken: (profile: {
    diet: string;
    allergens: string[];
    city: string;
    budget: number;
  }) =>
    apiFetch<{ token: string; user_id: string; profile: UserProfile }>(
      "/api/eval/token",
      { method: "POST", body: JSON.stringify(profile) },
      null
    ),

  getProfile: (token?: string | null) => apiFetch<User>("/api/profile", {}, token),

  updateProfile: (payload: Partial<UserProfile> & { name?: string }) =>
    apiFetch<User>("/api/profile", { method: "PATCH", body: JSON.stringify(payload) }),

  getCart: () => apiFetch<Cart>("/api/cart"),

  addToCart: (dish_id: string, quantity = 1, mode: "add" | "set" = "add") =>
    apiFetch<Cart>("/api/cart/items", {
      method: "POST",
      body: JSON.stringify({ dish_id, quantity, mode }),
    }),

  updateCartItem: (dish_id: string, quantity: number) =>
    apiFetch<Cart>(`/api/cart/items/${encodeURIComponent(dish_id)}`, {
      method: "PATCH",
      body: JSON.stringify({ quantity }),
    }),

  clearCart: () => apiFetch<Cart>("/api/cart", { method: "DELETE" }),

  previewOrder: () => apiFetch<OrderPreview>("/api/orders/preview", { method: "POST" }),

  placeOrder: (confirmation_id: string, high_value_confirmed = false) =>
    apiFetch<Order>("/api/orders", {
      method: "POST",
      body: JSON.stringify({ confirmation_id, high_value_confirmed }),
    }),

  listOrders: () => apiFetch<{ orders: Order[] }>("/api/orders"),

  trackOrder: (orderId: string) => apiFetch<Order>(`/api/orders/${encodeURIComponent(orderId)}`),

  advanceOrder: (orderId: string) =>
    apiFetch<Order>(`/api/orders/${encodeURIComponent(orderId)}/advance`, { method: "POST" }),

  cancelOrder: (orderId: string) =>
    apiFetch<Order>(`/api/orders/${encodeURIComponent(orderId)}/cancel`, { method: "POST" }),

  resetChat: (sessionId = "default") =>
    apiFetch<{ status: string }>(`/api/chat/${encodeURIComponent(sessionId)}`, {
      method: "DELETE",
    }),
};

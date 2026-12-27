  export type Diet = "veg" | "jain" | "eggetarian" | "nonveg";

  export interface UserProfile {
    address: string;
    city: string;
    lat: number | null;
    lng: number | null;
    diet: Diet;
    allergens: string[];
    budget: number;
  }

  export interface User {
    id: string;
    email: string;
    name: string;
    phone?: string;
    profile: UserProfile;
  }

  export interface CartItem {
    dish_id: string;
    name: string;
    restaurant_id: string;
    veg_type: string;
    jain_friendly: boolean;
    spice_level: number;
    allergens: string[];
    unit_price: number;
    quantity: number;
    line_total: number;
    prep_minutes: number;
  }

  export interface Cart {
    user_id: string;
    restaurant_id: string | null;
    restaurant_name: string | null;
    is_open: boolean | null;
    items: CartItem[];
    item_count: number;
    subtotal: number;
    delivery_fee: number;
    tax: number;
    total: number;
    eta_minutes: number | null;
    budget: number | null;
    within_budget: boolean;
    requires_extra_confirmation: boolean;
    message: string | null;
  }

  export interface OrderPreview {
    confirmation_id: string;
    expires_at: string;
    ttl_seconds: number;
    user_id: string;
    restaurant_id: string;
    restaurant_name: string;
    delivery_address: string;
    items: CartItem[];
    subtotal: number;
    delivery_fee: number;
    tax: number;
    total: number;
    eta_minutes: number;
    requires_extra_confirmation: boolean;
    extra_confirmation_threshold: number;
    message: string;
  }

  export interface OrderStatusEvent {
    status: string;
    timestamp: string;
    note: string;
  }

  export interface Order {
    id: string;
    user_id: string;
    restaurant_id: string;
    restaurant_name: string;
    delivery_address: string;
    status: string;
    items: CartItem[];
    subtotal: number;
    delivery_fee: number;
    tax: number;
    total: number;
    eta_minutes: number;
    placed_at: string;
    updated_at: string;
    status_history: OrderStatusEvent[];
    cancellable: boolean;
    message: string | null;
  }

  export interface ToolCallTrace {
    id: string;
    name: string;
    args: Record<string, unknown>;
    result?: Record<string, unknown>;
    status: "running" | "ok" | "error";
    latency_ms?: number;
  }

  export interface ChatMessage {
    id: string;
    role: "user" | "assistant";
    content: string;
    toolCalls?: ToolCallTrace[];
    preview?: OrderPreview;
    order?: Order;
    error?: string;
  }

export type Diet = "veg" | "jain" | "eggetarian" | "nonveg";

export const PAYMENTS = ["Cash on delivery", "UPI on delivery"] as const;
export type Payment = (typeof PAYMENTS)[number];

export interface Profile {
  diet: Diet;
  allergens: string[];
  budget: number;
  city: string;
  area: string;
  address_line: string;
  payment?: Payment;
}
export interface Checkout {
  address_line: string;
  area: string;
  payment: Payment;
}
export interface User {
  id: string;
  name: string;
  email: string | null;
  profile: Profile;
}
export interface CartLine {
  dish_id: string;
  name: string;
  quantity: number;
  unit_price: number;
  line_total: number;
  veg_type: "veg" | "egg" | "nonveg";
  spice_level: number;
  allergens: string[];
  for_person: string | null;
  image_url?: string | null;
}
export interface SafetyCheck {
  label: string;
  ok: boolean;
  detail: string;
}
export interface Cart {
  restaurant_id: string | null;
  restaurant_name: string | null;
  items: CartLine[];
  item_total: number;
  delivery_fee: number;
  taxes: number;
  total: number;
  eta_minutes: number | null;
  safety: SafetyCheck[];
}
export interface Preview {
  cart: Cart;
  delivery_address: string;
  payment_method?: Payment;
  warnings: string[];
}
export type OrderStatus = "PLACED" | "ACCEPTED" | "PREPARING" | "OUT_FOR_DELIVERY" | "DELIVERED" | "CANCELLED";
export interface Order {
  order_id: string;
  status: OrderStatus;
  restaurant_name: string;
  items: CartLine[];
  total: number;
  delivery_address: string;
  payment_method: Payment;
  eta_minutes: number;
  placed_at: string;
  timeline: { status: OrderStatus; at: string }[];
  can_cancel: boolean;
}
export interface Dish {
  dish_id: string;
  name: string;
  price: number;
  veg_type: "veg" | "egg" | "nonveg";
  spice_level: number;
  allergens: string[];
  rating: number;
  safe_for_you: boolean;
  unsafe_reason: string | null;
  image_url?: string | null;
}
export interface DishOption extends Dish {
  restaurant_name: string;
  eta_minutes: number;
  payable: number;
}
export interface Restaurant {
  restaurant_id: string;
  name: string;
  cuisine: string;
  rating: number;
  is_open: boolean;
  travel_minutes: number;
  image_url?: string | null;
}
export interface RestaurantCard extends Restaurant {
  open_hours: string;
  dish_count: number;
  suitable_count: number;
}
export interface ToolCall {
  id: string;
  name: string;
  args: Record<string, unknown>;
  ok?: boolean;
  code?: string;
  summary?: string;
  ms?: number;
}
export type Card = { kind: "preview"; data: Preview } | { kind: "order"; data: Order } | { kind: "dishes"; data: { instead: boolean; quantity: number; dishes: DishOption[] } };
export const hasBill = (m: Message) => !!m.cards?.some((c) => c.kind === "preview");
export interface Message {
  role: "user" | "genie";
  text: string;
  trace?: ToolCall[];
  cards?: Card[];
}

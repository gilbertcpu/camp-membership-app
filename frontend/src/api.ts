export type Role = "member" | "admin" | "owner";

export interface Reminders {
  remind_package_7d: boolean;
  remind_package_1d: boolean;
  remind_private_1d: boolean;
  remind_private_2h: boolean;
}
export interface User extends Reminders {
  id: number;
  name: string;
  email: string;
  phone: string | null;
  photo_url: string | null;
  role: Role;
  admin_branch_id: number | null;
  has_password: boolean;
}
export interface AppConfig {
  google: boolean;
  payments: "off" | "simulasi";
}
export interface Branch {
  id: number;
  code: string;
  name: string;
}
export interface OpenBlock {
  weekday: number;
  opens_at: string;
  closes_at: string;
}
export interface BranchInfo extends Branch {
  address: string | null;
  whatsapp: string | null;
  latitude: number | null;
  longitude: number | null;
  hours: OpenBlock[];
}
export type Category = "regular" | "kids" | "visit" | "unlimited" | "private";
export interface Package {
  id: number;
  code: string;
  category: Category;
  name: string;
  sessions_per_period: number;
  period_unit: "30_hari" | "bulan" | "sesi";
  period_count: number;
  group_size: number;
}
export interface BranchPackage {
  id: number;
  branch_id: number;
  price: number;
  package: Package;
}
export interface GymClass {
  id: number;
  category: "regular" | "kids";
  discipline: string;
  weekday: number;
  start_time: string;
  end_time: string;
  note: string | null;
}
export interface CoachPick {
  id: number;
  name: string;
}
export interface Coach extends CoachPick {
  photo_url: string | null;
  bio: string | null;
  record: string | null;
  disciplines: string[];
  branch_ids: number[];
  price_from: number | null;
}
export interface PrivateDiscipline {
  id: number;
  name: string;
  coaches: CoachPick[];
  prices: { people: number; branch_package_id: number; price: number }[];
}
export interface SlotDay {
  day: string;
  slots: { starts_at: string; free: boolean }[];
}
export interface Membership {
  id: number;
  branch: Branch;
  package: Package;
  starts_on: string;
  ends_on: string;
  status: "active" | "upcoming" | "used_up" | "ended";
  sessions_total: number;
  sessions_used: number;
  sessions_left: number;
}
export interface PrivateSession {
  id: number;
  status: "held" | "booked" | "needs_new_time" | "cancelled" | "released";
  branch: Branch;
  coach: CoachPick;
  discipline: string;
  people: number;
  paid: number;
  starts_at: string;
  ends_at: string;
  change_until: string;
  can_change: boolean;
}
export type Method = "qris" | "va" | "front_desk";
export interface Payment {
  id: number;
  status: "pending" | "paid" | "expired" | "cancelled";
  method: Method;
  amount: number;
  name: string;
  category: Category;
  branch: Branch;
  member_name: string;
  pay_code: string | null;
  receipt_no: string | null;
  created_at: string;
  expires_at: string;
  seconds_left: number;
  closed_at: string | null;
  membership: Membership | null;
  private: PrivateSession | null;
}
export interface Profile {
  total_checkins: number;
  memberships: Membership[];
  privates: PrivateSession[];
  checkins: { id: number; checked_in_at: string; name: string; branch: Branch }[];
}
export interface Moved {
  package_name: string;
  old_starts_on: string;
  old_ends_on: string;
  starts_on: string;
  ends_on: string;
}
export interface Scan {
  result:
    | "ok"
    | "already_in"
    | "choose"
    | "wrong_branch"
    | "ended"
    | "no_sessions"
    | "no_package"
    | "old_code"
    | "unknown";
  at: string;
  branch: Branch | null;
  user_id?: number | null;
  member_name: string | null;
  member_photo?: string | null;
  checkin_id: number | null;
  membership: Membership | null;
  private: PrivateSession | null;
  moved: Moved | null;
  last_at: string | null;
  can_repeat: boolean;
  choices: Membership[];
  private_choices: PrivateSession[];
}
export interface Announcement {
  id: number;
  branch_id: number | null;
  title: string;
  message: string;
  ends_at: string;
}
export interface Notice {
  id: number;
  kind: string;
  title: string;
  body: string;
  sent_at: string;
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

export async function api<T>(
  path: string,
  options: { method?: HttpMethod; body?: unknown } = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method: options.method ?? "GET",
      headers: options.body === undefined ? undefined : { "Content-Type": "application/json" },
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    });
  } catch {
    throw new ApiError(0, "Can’t reach the server. Check your internet connection.");
  }
  if (response.status === 204) return undefined as T;
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = (data as { detail?: unknown } | null)?.detail;
    throw new ApiError(
      response.status,
      typeof detail === "string"
        ? detail
        : response.status === 429
          ? "Too many tries. Wait a moment, then try again."
          : "Something went wrong on our side. Try again in a moment.",
    );
  }
  return data as T;
}

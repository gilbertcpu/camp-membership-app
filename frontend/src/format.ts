import type { Method, OpenBlock, Package } from "./api";

const timeZone = "Asia/Jakarta";

/** Tanggal polos ("2026-12-31") dibaca sebagai tengah hari WIB supaya tidak bergeser hari. */
const read = (value: string) => new Date(value.length === 10 ? `${value}T12:00:00+07:00` : value);

function parts(value: string) {
  const list = new Intl.DateTimeFormat("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone,
  }).formatToParts(read(value));
  const get = (type: string) => list.find((p) => p.type === type)?.value ?? "";
  // en-GB menulis "Sept"; mockup memakai tiga huruf.
  return {
    ...{ weekday: get("weekday"), day: get("day"), month: get("month").slice(0, 3) },
    year: get("year"),
    time: `${get("hour")}:${get("minute")}`,
  };
}

/** 31 Dec 2026 */
export const longDate = (v: string) => {
  const p = parts(v);
  return `${p.day} ${p.month} ${p.year}`;
};
/** 31 Dec */
export const shortDate = (v: string) => {
  const p = parts(v);
  return `${p.day} ${p.month}`;
};
/** Mon 28 Dec */
export const dayDate = (v: string) => {
  const p = parts(v);
  return `${p.weekday} ${p.day} ${p.month}`;
};
/** Mon 28 */
export const dayNumber = (v: string) => {
  const p = parts(v);
  return `${p.weekday} ${p.day}`;
};
/** 10:30 */
export const clock = (v: string) => parts(v).time;
export const monthYear = (v: string) =>
  new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric", timeZone }).format(read(v));

export const rupiah = (value: number) => `Rp${number(value)}`;
export const number = (value: number) => value.toLocaleString("id-ID");
export const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;

/** "2026-12-31" menurut WIB. */
export const today = () =>
  new Intl.DateTimeFormat("en-CA", { timeZone, dateStyle: "short" }).format(new Date());
/** 1 = Senin ... 7 = Minggu, menurut WIB. */
export function weekday(): number {
  return DAYS.indexOf(parts(new Date().toISOString()).weekday) + 1;
}
/** "17:28" menurut WIB. */
export const timeNow = () => clock(new Date().toISOString());
export const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function daysUntil(day: string): number {
  return Math.round((read(day).getTime() - read(today()).getTime()) / 86_400_000);
}
export function addDays(day: string, n: number): string {
  return new Date(read(day).getTime() + n * 86_400_000).toISOString().slice(0, 10);
}

/** 8x, 30 days */
export function contents(p: Package): string {
  if (p.period_unit === "bulan") return `${p.sessions_per_period}x per month`;
  if (p.period_unit === "sesi") return "60 minutes";
  return `${p.sessions_per_period}x, 30 days`;
}

/** Hari terakhir kalau paket mulai pada tanggal ini. Sama dengan last_day() di server:
 *  hari mulai dihitung sebagai hari pertama, jadi 30 hari dari 1 Des berakhir 30 Des. */
export function lastDay(start: string, p: Package): string {
  if (p.period_unit === "30_hari") return addDays(start, 30 * p.period_count - 1);
  const [year, month, day] = start.split("-").map(Number) as [number, number, number];
  const first = new Date(Date.UTC(year, month - 1 + p.period_count, 1));
  const longest = new Date(
    Date.UTC(first.getUTCFullYear(), first.getUTCMonth() + 1, 0),
  ).getUTCDate();
  first.setUTCDate(Math.min(day, longest));
  return addDays(first.toISOString().slice(0, 10), -1);
}

export const METHODS: Record<Method, string> = {
  qris: "QRIS",
  va: "Virtual account",
  front_desk: "Front desk",
};

/** Regular Black jadi "Black", Unlimited 1 month jadi "1 month". Visit tetap "Visit". */
export const shortName = (p: Package) => p.name.replace(/^(Regular|Kids|Unlimited) /, "");

/** Jam buka seminggu, hari yang jamnya sama digabung: "Mon to Fri 08:30 to 20:30". */
export function openingHours(hours: OpenBlock[]): { label: string; text: string }[] {
  const names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
  const days = names.map((_, i) => hours.filter((h) => h.weekday === i + 1));
  const same = (a: OpenBlock[], b: OpenBlock[]) =>
    a.map((h) => h.opens_at + h.closes_at).join() === b.map((h) => h.opens_at + h.closes_at).join();
  const rows: { label: string; text: string }[] = [];
  for (let i = 0; i < 7; ) {
    let end = i;
    while (end < 6 && same(days[end + 1] ?? [], days[i] ?? [])) end++;
    const blocks = days[i] ?? [];
    const label = end === i ? (names[i] as string) : `${DAYS[i]} to ${DAYS[end]}`;
    const first = blocks[0];
    const last = blocks.at(-1);
    rows.push({
      label,
      text: first && last ? `${hm(first.opens_at)} to ${hm(last.closes_at)}` : "Closed",
    });
    for (let k = 1; k < blocks.length; k++)
      rows.push({
        label: "Break",
        text: `${hm(blocks[k - 1]?.closes_at)} to ${hm(blocks[k]?.opens_at)}`,
      });
    i = end + 1;
  }
  return rows;
}
/** "18:00:00" menjadi "18:00" */
export const hm = (value = "") => value.slice(0, 5);

export const isOpen = (hours: OpenBlock[]) => {
  const now = timeNow();
  return hours.some(
    (h) => h.weekday === weekday() && hm(h.opens_at) <= now && now < hm(h.closes_at),
  );
};

export const initials = (name: string) =>
  name
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("");

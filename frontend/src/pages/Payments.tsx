import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { api, type Payment } from "../api";
import {
  clock,
  count,
  dayDate,
  longDate,
  METHODS,
  monthYear,
  number,
  rupiah,
  shortDate,
} from "../format";
import { Actions, Chevron, ErrorNote, Rows, Screen, Segments, SmallHeader } from "../ui";

export const STATUS: Record<Payment["status"], { text: string; color: string }> = {
  paid: { text: "Paid", color: "" },
  expired: { text: "Not paid in time", color: "text-danger" },
  cancelled: { text: "Cancelled", color: "text-muted" },
  pending: { text: "Waiting", color: "text-soft" },
};
export type PaidFilter = "all" | "paid" | "unpaid";
export const FILTERS: { value: PaidFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "paid", label: "Paid" },
  { value: "unpaid", label: "Not paid" },
];
export const matches = (p: Payment, filter: PaidFilter) =>
  filter === "all" || (filter === "paid") === (p.status === "paid");

/** Baris pembayaran di riwayat member dan di halaman admin. */
export function PaymentLine({
  title,
  detail,
  payment,
}: {
  title: string;
  detail: string;
  payment: Payment;
}) {
  const status = STATUS[payment.status];
  return (
    <>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-[17px] tracking-[-0.01em]">{title}</span>
        <span className="mt-0.5 block text-muted text-sm">{detail}</span>
      </span>
      <span className="text-right">
        <span className={`block ${payment.status === "paid" ? "" : "text-muted"}`}>
          {number(payment.amount)}
        </span>
        <span className={`mt-0.5 block text-sm ${status.color}`}>{status.text}</span>
      </span>
    </>
  );
}

export function usePayments() {
  return useQuery({ queryKey: ["payments"], queryFn: () => api<Payment[]>("/payments") });
}

export function Payments() {
  const { data = [], error, isPending } = usePayments();
  const [filter, setFilter] = useState<PaidFilter>("all");
  const shown = data.filter((p) => matches(p, filter));
  const months = [...new Set(shown.map((p) => monthYear(p.created_at)))];
  return (
    <Screen tone="fog" className="gap-3 px-6 pt-7 pb-5">
      <SmallHeader to="/profile">Payments</SmallHeader>
      <Segments label="Show" dark options={FILTERS} value={filter} onChange={setFilter} />
      <ErrorNote error={error} />
      {!isPending && shown.length === 0 && (
        <p className="px-5 pt-4 text-muted">Nothing here yet.</p>
      )}
      {months.map((month) => (
        <section key={month} className="mt-1.5 flex flex-col gap-2">
          <h2 className="font-normal text-[15px] text-muted">{month}</h2>
          <div className="panel pr-4 pl-5">
            {shown
              .filter((p) => monthYear(p.created_at) === month)
              .map((p) => (
                <Link
                  key={p.id}
                  to={p.status === "pending" ? `/pay/${p.id}` : `/payments/${p.id}`}
                  className="flex min-h-[74px] items-center gap-2.5 border-line not-first:border-t"
                >
                  <PaymentLine
                    title={p.name}
                    detail={`${shortDate(p.created_at)}, ${clock(p.created_at)}`}
                    payment={p}
                  />
                  <Chevron />
                </Link>
              ))}
          </div>
        </section>
      ))}
    </Screen>
  );
}

export function Receipt() {
  const { id } = useParams();
  const { data: p, error } = useQuery({
    queryKey: ["payment", id],
    queryFn: () => api<Payment>(`/payments/${id}`),
  });
  const [shared, setShared] = useState(false);
  if (error)
    return (
      <Screen tone="fog" className="gap-3 px-6 py-7">
        <SmallHeader to="/payments">Receipt</SmallHeader>
        <ErrorNote error={error} />
      </Screen>
    );
  if (!p) return null;
  if (p.status !== "paid") return <NotPaid payment={p} />;

  const m = p.membership;
  const s = p.private;
  const bought: [string, string | number][] = s
    ? [
        ["Private", `${s.discipline}, ${count(s.people, "person", "people")}`],
        ["Coach", s.coach.name],
        ["Branch", s.branch.code],
        ["Session", `${dayDate(s.starts_at)}, ${clock(s.starts_at)}`],
      ]
    : [
        ["Package", p.name],
        ["Branch", p.branch.code],
        ...((m
          ? [
              ["Sessions", m.sessions_total],
              ["Valid", `${shortDate(m.starts_on)} to ${longDate(m.ends_on)}`],
            ]
          : []) as [string, string | number][]),
      ];
  const paid: [string, string][] = [
    ["Paid with", METHODS[p.method]],
    ["Paid on", p.closed_at ? `${longDate(p.closed_at)}, ${clock(p.closed_at)}` : ""],
    ["Member", p.member_name],
    ["Receipt no.", p.receipt_no ?? ""],
  ];
  const text = [
    `Receipt ${rupiah(p.amount)}`,
    ...[...bought, ...paid].map((r) => r.join(": ")),
  ].join("\n");
  const share = () =>
    navigator.share
      ? navigator.share({ title: "Receipt", text }).catch(() => undefined)
      : navigator.clipboard?.writeText(text).then(
          () => setShared(true),
          () => undefined,
        );
  return (
    <Screen tone="fog" className="gap-3 px-6 pt-7 pb-5">
      <SmallHeader to="/payments">Receipt</SmallHeader>
      <div className="panel flex flex-col px-5 py-[22px]">
        <div className="flex items-center justify-between">
          <img src="/icon.svg" alt="Camp logo" className="size-10 rounded-full" />
          <span className="flex h-8 items-center rounded-full bg-yellow px-3.5 font-medium text-[15px]">
            Paid
          </span>
        </div>
        <p className="mt-[18px] text-[38px] leading-none tracking-[-0.035em]">{rupiah(p.amount)}</p>
        <hr className="my-4 border-[#b9b9b3] border-dashed" />
        <Rows rows={bought} />
        <hr className="my-4 border-[#b9b9b3] border-dashed" />
        <Rows rows={paid} />
      </div>
      <Actions tight>
        <button type="button" className="pill pill-ink" onClick={share}>
          {shared ? "Copied" : "Share receipt"}
        </button>
        <button type="button" className="pill pill-text" onClick={() => window.print()}>
          Save as PDF
        </button>
      </Actions>
    </Screen>
  );
}

function NotPaid({ payment: p }: { payment: Payment }) {
  const late = p.status === "expired";
  const frontDesk = p.method === "front_desk";
  const at = (iso: string) => `${shortDate(iso)}, ${clock(iso)}`;
  return (
    <Screen tone="fog" className="gap-3 px-6 pt-7 pb-5">
      <SmallHeader to="/payments">{late ? "Not paid in time" : "Cancelled"}</SmallHeader>
      <div className="panel px-5 py-[22px]">
        <p className="text-[38px] text-muted leading-none tracking-[-0.035em]">
          {rupiah(p.amount)}
        </p>
        <hr className="my-4 border-[#b9b9b3] border-dashed" />
        <Rows
          rows={[
            ["For", p.name],
            ["Method", METHODS[p.method]],
            ["Started", at(p.created_at)],
            ...((p.closed_at && !frontDesk
              ? [[late ? "Time ran out" : "Cancelled", at(p.closed_at)]]
              : []) as [string, string][]),
            ["Charged", "Rp0"],
          ]}
        />
      </div>
      <p className="px-5 pt-1 text-[15px] text-soft leading-normal">
        {!late
          ? "You cancelled this checkout before paying, so no money was taken."
          : frontDesk
            ? "This front desk bill was never paid, so no money was taken."
            : "The payment number stopped working after 10 minutes, so no money was taken."}
      </p>
      <Actions tight>
        <Link to={p.category === "private" ? "/private" : "/packages"} className="pill pill-ink">
          Try again
        </Link>
        <Link to="/payments" className="pill pill-text">
          Back to payments
        </Link>
      </Actions>
    </Screen>
  );
}

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { api, type Payment } from "../api";
import { clock, dayDate, rupiah, today } from "../format";
import { useStaffBranch } from "../hooks";
import { FILTERS, matches, type PaidFilter, PaymentLine } from "../pages/Payments";
import { ErrorNote, Screen, Segments, SmallHeader } from "../ui";

const SHORT = { qris: "QRIS", va: "VA", front_desk: "Front desk" };

export function AdminPayments() {
  const { branch } = useStaffBranch();
  const [filter, setFilter] = useState<PaidFilter>("all");
  const { data = [], error } = useQuery({
    queryKey: ["branch-payments", branch.id],
    queryFn: () => api<Payment[]>(`/admin/branches/${branch.id}/payments`),
    refetchInterval: 15_000,
  });
  const paid = data.filter((p) => p.status === "paid");
  const shown = data.filter((p) => matches(p, filter));
  return (
    <Screen tone="fog" className="gap-3 px-6 pt-7 pb-5">
      <SmallHeader to="/admin">Payments</SmallHeader>
      <div className="rounded-[18px] bg-yellow px-5 py-[18px] text-[15px]">
        <div>
          Today, {dayDate(today())}, {branch.name}
        </div>
        <div className="mt-2 text-[32px] leading-none tracking-[-0.035em]">
          {rupiah(paid.reduce((sum, p) => sum + p.amount, 0))}
        </div>
        <div className="mt-2">
          {paid.length} paid, {data.length - paid.length} not paid
        </div>
      </div>
      <Segments label="Show" dark options={FILTERS} value={filter} onChange={setFilter} />
      <ErrorNote error={error} />
      {shown.length > 0 ? (
        <div className="panel px-5">
          {shown.map((p) => (
            <div
              key={p.id}
              className="flex min-h-[74px] items-center gap-2.5 border-line not-first:border-t"
            >
              <PaymentLine
                title={p.member_name}
                detail={`${p.name}, ${SHORT[p.method]}, ${clock(p.closed_at ?? p.created_at)}`}
                payment={p}
              />
            </div>
          ))}
        </div>
      ) : (
        <p className="px-5 pt-4 text-muted">No payments to show yet today.</p>
      )}
    </Screen>
  );
}

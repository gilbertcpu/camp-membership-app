import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { QRCodeSVG } from "qrcode.react";
import { useEffect, useState } from "react";
import { Link, Navigate, useParams } from "react-router";
import { api, type Payment } from "../api";
import { Clock, Stamp } from "../art";
import { clock, dayDate, longDate, rupiah } from "../format";
import { useConfig, useCountdown } from "../hooks";
import { Actions, ErrorNote, Screen } from "../ui";

export function Pay() {
  const { id } = useParams();
  const queryClient = useQueryClient();
  const key = ["payment", id];
  const query = useQuery({
    queryKey: key,
    queryFn: () => api<Payment>(`/payments/${id}`),
    refetchInterval: (q) => (q.state.data?.status === "pending" ? 3000 : false),
    staleTime: 0,
  });
  const payment = query.data;
  const status = payment?.status;
  useEffect(() => {
    // Paket, riwayat, dan jam coach ikut berubah begitu checkout selesai.
    if (status && status !== "pending")
      for (const name of ["profile", "payments", "slots", "notices"])
        queryClient.invalidateQueries({ queryKey: [name] });
  }, [status, queryClient]);

  if (query.error)
    return (
      <Screen>
        <h1 className="title-lg mt-16">Can’t open this.</h1>
        <ErrorNote error={query.error} />
        <Actions>
          <Link to="/" className="pill pill-ink">
            Home
          </Link>
        </Actions>
      </Screen>
    );
  if (!payment) return null;
  if (payment.method === "front_desk") return <Navigate to={`/payments/${payment.id}`} replace />;
  if (payment.status === "paid") return <Paid payment={payment} />;
  if (payment.status !== "pending") return <Closed payment={payment} />;
  return (
    <Waiting
      payment={payment}
      loadedAt={query.dataUpdatedAt}
      onChange={(next) => queryClient.setQueryData(key, next)}
    />
  );
}

function Waiting({
  payment,
  loadedAt,
  onChange,
}: {
  payment: Payment;
  loadedAt: number;
  onChange: (payment: Payment) => void;
}) {
  const left = useCountdown(payment.seconds_left, loadedAt);
  const config = useConfig();
  const [copied, setCopied] = useState(false);
  const act = useMutation({
    mutationFn: (action: "check" | "cancel") =>
      api<Payment>(`/payments/${payment.id}/${action}`, { method: "POST" }),
    onSuccess: onChange,
  });
  const notYet = act.isSuccess && act.variables === "check" && act.data.status === "pending";
  const code = payment.pay_code ?? "";
  const people = payment.private?.people ?? 0;
  return (
    <Screen tone="yellow" className="gap-8 px-6 pt-13 pb-5">
      <div>
        <p className="text-xl leading-tight tracking-[-0.01em]">
          {payment.name}
          {payment.private && `, ${people} ${people > 1 ? "people" : "person"}`}
        </p>
        <p className="mt-2 text-[38px] leading-none tracking-[-0.035em]">
          {rupiah(payment.amount)}
        </p>
      </div>
      <div>
        <div className="flex items-baseline justify-between gap-3">
          <h1 className="text-[17px]">Time left to pay</h1>
          <span
            role="timer"
            aria-label="Time left to pay"
            className="font-medium text-[#b01008] text-xl tabular-nums leading-none"
          >
            {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}
          </span>
        </div>
        <div className="mt-3 h-px bg-ink/20">
          <div className="h-px bg-[#b01008]" style={{ width: `${Math.min(100, left / 6)}%` }} />
        </div>
      </div>
      <div className="flex min-h-[268px] flex-col items-center justify-center gap-3.5 rounded-3xl bg-white p-[22px] text-center text-[15px]">
        {payment.method === "qris" ? (
          <>
            <QRCodeSVG value={code} size={196} level="M" title="Payment QR code" />
            <p>
              {config?.payments === "simulasi"
                ? "Test QR. It can’t be paid with a real app."
                : "Scan with any app that supports QRIS"}
            </p>
          </>
        ) : (
          <>
            <p className="text-soft">Virtual account number</p>
            <p className="whitespace-nowrap text-2xl tracking-[-0.02em]">
              {code.replace(/(.{4})(?=.)/g, "$1 ")}
            </p>
            <p className="text-soft">Transfer exactly {rupiah(payment.amount)}</p>
            <button
              type="button"
              className="min-h-11 rounded-full border border-ink px-[22px] font-medium"
              onClick={() =>
                navigator.clipboard?.writeText(code).then(
                  () => setCopied(true),
                  () => setCopied(false),
                )
              }
            >
              {copied ? "Copied" : "Copy number"}
            </button>
          </>
        )}
      </div>
      {notYet && (
        <p role="status" className="text-center text-[15px]">
          We haven’t received it yet. It can take a minute.
        </p>
      )}
      {act.error && (
        <p role="alert" className="text-center text-[15px]">
          {act.error.message}
        </p>
      )}
      <Actions tight>
        <button
          type="button"
          className="pill pill-ink"
          disabled={act.isPending}
          onClick={() => act.mutate("check")}
        >
          I’ve paid
        </button>
        <button
          type="button"
          className="pill font-normal"
          disabled={act.isPending}
          onClick={() => act.mutate("cancel")}
        >
          Cancel checkout
        </button>
      </Actions>
    </Screen>
  );
}

function Closed({ payment }: { payment: Payment }) {
  const late = payment.status === "expired";
  const session = payment.private;
  return (
    <Screen tone="ink">
      <div className="mt-15">
        <Clock />
      </div>
      <h1 className="mt-4 text-[62px] leading-[1.04] tracking-[-0.045em]">
        {late ? "Time’s up." : "Cancelled."}
      </h1>
      <p className="text-lg text-pale leading-normal">
        {late
          ? "This checkout was cancelled because it wasn’t paid within 10 minutes. "
          : "You cancelled this checkout. "}
        {session
          ? `Your spot on ${dayDate(session.starts_at)}, ${clock(session.starts_at)} is open again.`
          : "You haven’t been charged."}
      </p>
      <Actions>
        <Link to={session ? "/private" : "/packages"} replace className="pill pill-yellow">
          Try again
        </Link>
        <Link to="/" replace className="pill pill-line">
          Home
        </Link>
      </Actions>
    </Screen>
  );
}

function Paid({ payment }: { payment: Payment }) {
  const { membership: m, private: session } = payment;
  const waiting = session?.status === "needs_new_time";
  return (
    <Screen tone="yellow">
      <div className="mt-15">
        <Stamp mark="ok" size={150} />
      </div>
      <h1 className="mt-4 text-[62px] leading-[1.04] tracking-[-0.035em]">Paid.</h1>
      <p className="text-lg leading-normal">
        {session
          ? waiting
            ? "Your time is no longer free. Pick another one with the same coach, at no extra cost."
            : `See you ${dayDate(session.starts_at)}, ${clock(session.starts_at)}.`
          : m &&
            (m.status === "upcoming"
              ? `Your new package starts ${longDate(m.starts_on)} at ${m.branch.name} and runs until ${longDate(m.ends_on)}.`
              : `Your package is active at ${m.branch.name} until ${longDate(m.ends_on)}.`)}
      </p>
      <Actions>
        {session ? (
          <Link to={`/private/${session.id}`} replace className="pill pill-ink">
            {waiting ? "Pick a new time" : "View session"}
          </Link>
        ) : (
          <Link to="/check-in" replace className="pill pill-ink">
            Open check-in QR
          </Link>
        )}
        <Link to="/" replace className="pill pill-line">
          Home
        </Link>
        <Link to={`/payments/${payment.id}`} className="pill pill-text">
          View receipt
        </Link>
      </Actions>
    </Screen>
  );
}

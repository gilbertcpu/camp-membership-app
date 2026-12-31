import { useMutation } from "@tanstack/react-query";
import { type ReactNode, useRef, useState } from "react";
import { useNavigate } from "react-router";
import { api, type Payment } from "../api";
import { METHODS, number, rupiah } from "../format";
import { useConfig } from "../hooks";
import { Chevron, ErrorNote, Icon, Radio, Rows, Screen, Sheet, SmallHeader } from "../ui";

export type PayMethod = "qris" | "va";

/** Layar checkout, dipakai bersama oleh paket dan private. */
export function Checkout({
  cardLabel,
  cardText,
  onCard,
  onBack,
  rows,
  total,
  note,
  order,
}: {
  cardLabel: string;
  cardText: string;
  onCard: () => void;
  onBack: () => void;
  rows: [string, ReactNode][];
  total: number;
  note?: string;
  order: Record<string, unknown>;
}) {
  const navigate = useNavigate();
  const [method, setMethod] = useState<PayMethod>("qris");
  const [choosing, setChoosing] = useState(false);
  const config = useConfig();
  const pay = useMutation({
    mutationFn: () => api<Payment>("/checkouts", { method: "POST", body: { ...order, method } }),
    onSuccess: (payment) => navigate(`/pay/${payment.id}`, { replace: true }),
  });
  const card = (label: string, text: string, onClick: () => void) => (
    <button
      type="button"
      onClick={onClick}
      className="panel flex min-h-[72px] items-center justify-between gap-3 pr-4 pl-5 text-left"
    >
      <span>
        <span className="block text-[13px] text-muted">{label}</span>
        <span className="mt-0.5 block text-[17px] tracking-[-0.01em]">{text}</span>
      </span>
      <Chevron size={20} />
    </button>
  );
  return (
    <Screen tone="fog" className="gap-3 px-6 py-7">
      <SmallHeader onBack={onBack}>Checkout</SmallHeader>
      {card(cardLabel, cardText, onCard)}
      {card("Payment method", METHODS[method], () => setChoosing(true))}
      <div className="panel flex flex-col gap-4 px-5 pt-[18px] pb-5">
        <Rows rows={rows} />
        <div className="flex items-baseline justify-between gap-3 text-[23px] leading-[1.1] tracking-[-0.025em]">
          <span>Total</span>
          <span>{rupiah(total)}</span>
        </div>
      </div>
      {note && <p className="px-5 pt-1 text-muted text-sm leading-normal">{note}</p>}
      <div className="mt-auto flex flex-col gap-3">
        <ErrorNote error={pay.error} />
        <p className="pb-1 text-center text-muted text-sm">
          {config?.payments === "simulasi"
            ? "Test mode: no real money is taken."
            : "Unpaid checkout is cancelled in 10 minutes."}
        </p>
        <SlideToPay total={total} busy={pay.isPending} onPay={() => pay.mutate()} />
      </div>
      {choosing && (
        <Sheet title="Payment method" onClose={() => setChoosing(false)}>
          {(["qris", "va"] as const).map((m) => (
            <button
              key={m}
              type="button"
              aria-pressed={m === method}
              onClick={() => {
                setMethod(m);
                setChoosing(false);
              }}
              className="flex h-16 items-center justify-between border-line border-t text-[17px]"
            >
              {METHODS[m]}
              <Radio on={m === method} />
            </button>
          ))}
        </Sheet>
      )}
    </Screen>
  );
}

const KNOB = 84; // lebar tombol geser ditambah jarak tepinya

/** Geser sampai ujung untuk setuju. Dilepas sebelum itu, tombolnya kembali ke awal. */
function SlideToPay({ total, busy, onPay }: { total: number; busy: boolean; onPay: () => void }) {
  const track = useRef<HTMLDivElement>(null);
  const from = useRef<number | null>(null);
  const [x, setX] = useState(0);
  const [dragging, setDragging] = useState(false);
  const room = () => Math.max(1, (track.current?.clientWidth ?? 342) - KNOB);
  const release = () => {
    if (from.current === null) return;
    from.current = null;
    setDragging(false);
    if (x >= room() * 0.85) onPay();
    setX(0);
  };
  const shift = busy ? room() : x;
  return (
    <div
      ref={track}
      className="relative h-15 shrink-0 overflow-hidden rounded-full bg-ink text-[17px] text-paper"
    >
      <div
        className="absolute inset-y-0 right-6 left-21 flex items-center justify-center"
        style={{ opacity: Math.max(0, 1 - shift / 150) }}
      >
        Slide to pay
      </div>
      {busy && (
        <div className="absolute inset-y-0 right-21 left-6 flex items-center justify-center">
          One moment
        </div>
      )}
      <button
        type="button"
        disabled={busy}
        aria-label={`Slide to pay Rp${number(total)}, or press Enter`}
        className="absolute top-1 left-1 flex h-13 w-19 cursor-grab touch-none items-center justify-center rounded-full bg-yellow text-ink"
        style={{
          transform: `translateX(${shift}px)`,
          transition: dragging ? "none" : "transform 0.28s cubic-bezier(0.2, 0.8, 0.2, 1)",
        }}
        onPointerDown={(event) => {
          event.currentTarget.setPointerCapture(event.pointerId);
          from.current = event.clientX;
          setDragging(true);
        }}
        onPointerMove={(event) => {
          if (from.current !== null)
            setX(Math.max(0, Math.min(room(), event.clientX - from.current)));
        }}
        onPointerUp={release}
        onPointerCancel={() => {
          from.current = null;
          setDragging(false);
          setX(0);
        }}
        // Keyboard dan pembaca layar: detail bernilai 0. Ketukan biasa tidak membayar.
        onClick={(event) => event.detail === 0 && onPay()}
      >
        <Icon d="M6 6l6 6-6 6M13 6l6 6-6 6" width={2} />
      </button>
    </div>
  );
}

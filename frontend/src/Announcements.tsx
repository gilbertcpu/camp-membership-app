import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { type Announcement, api } from "./api";

/** Muncul setiap kali aplikasi dibuka: yang sudah ditutup hanya diingat sampai halaman dimuat ulang. */
const closed = new Set<number>();

export function Announcements() {
  const [, redraw] = useState(0);
  const { data = [] } = useQuery({
    queryKey: ["announcements"],
    queryFn: () => api<Announcement[]>("/me/announcements"),
    staleTime: 5 * 60_000,
  });
  const current = data.find((a) => !closed.has(a.id));
  if (!current) return null;
  const close = () => {
    closed.add(current.id);
    redraw((n) => n + 1);
  };
  return (
    <div className="fixed inset-0 z-30 flex items-center justify-center p-6">
      <button
        type="button"
        aria-label="Close"
        onClick={close}
        className="absolute inset-0 bg-ink/55"
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Announcement"
        className="relative flex max-h-full w-full max-w-[382px] animate-rise flex-col overflow-y-auto rounded-[28px] bg-paper p-6"
      >
        <div className="text-[15px] text-muted">Announcement</div>
        <h2 className="mt-3.5 break-words font-normal text-[40px] leading-[1.04] tracking-[-0.04em]">
          {current.title}
        </h2>
        <p className="mt-3.5 whitespace-pre-line text-[17px] text-soft leading-normal">
          {current.message}
        </p>
        <button type="button" onClick={close} className="pill pill-ink mt-7">
          Got it
        </button>
      </div>
    </div>
  );
}

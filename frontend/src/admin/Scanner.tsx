import { BrowserQRCodeReader, type IScannerControls } from "@zxing/browser";
import { useEffect, useRef, useState } from "react";

/**
 * Kamera pembaca QR di dalam bingkai. `paused`: hasil sedang tampil, jadi kode diabaikan
 * tetapi kamera tetap menyala. Kode yang sama tidak dikirim ulang selama masih di depan kamera.
 */
export function Scanner({ onScan, paused }: { onScan: (text: string) => void; paused: boolean }) {
  const video = useRef<HTMLVideoElement>(null);
  const latest = useRef({ onScan, paused });
  latest.current = { onScan, paused };
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState<"starting" | "on" | "failed">("starting");

  useEffect(() => {
    if (!video.current) return;
    let stopped = false;
    let controls: IScannerControls | undefined;
    let last = { text: "", at: 0 };
    setState("starting");
    new BrowserQRCodeReader()
      .decodeFromConstraints({ video: { facingMode: "environment" } }, video.current, (result) => {
        if (stopped || !result) return;
        const text = result.getText();
        const now = Date.now();
        const repeated = text === last.text && now - last.at < 5000;
        last = { text, at: now };
        if (!repeated && !latest.current.paused) latest.current.onScan(text);
      })
      .then((c) => {
        if (stopped) c.stop();
        else {
          controls = c;
          setState("on");
        }
      })
      .catch(() => {
        if (!stopped) setState("failed");
      });
    return () => {
      stopped = true;
      controls?.stop();
    };
  }, [attempt]);

  return (
    <>
      <div className="relative mx-auto mt-11 aspect-square w-full max-w-[300px]">
        <video
          ref={video}
          className={`absolute inset-2.5 size-[calc(100%-20px)] rounded-[24px] object-cover ${state === "on" ? "" : "hidden"}`}
          muted
          playsInline
        />
        <svg
          aria-hidden="true"
          viewBox="0 0 300 300"
          fill="none"
          stroke="currentColor"
          strokeWidth="2.5"
          strokeLinecap="round"
          className="absolute inset-0 size-full"
        >
          <path d="M2 58V32A30 30 0 0 1 32 2h26M242 2h26a30 30 0 0 1 30 30v26M298 242v26a30 30 0 0 1-30 30h-26M58 298H32a30 30 0 0 1-30-30v-26" />
          {state === "on" && (
            <path className="animate-scan" stroke="var(--color-yellow)" d="M24 150h252" />
          )}
        </svg>
        {state === "failed" && (
          <div className="absolute inset-0 flex items-center justify-center p-9">
            <button
              type="button"
              className="pill pill-yellow"
              onClick={() => setAttempt(attempt + 1)}
            >
              Open camera
            </button>
          </div>
        )}
      </div>
      <p role="status" className="mt-7 text-center text-pale">
        {state === "failed"
          ? "The camera didn’t open. Allow camera access in the browser, or find the member by name."
          : state === "starting"
            ? "Opening the camera."
            : "Hold the member’s QR inside the frame."}
      </p>
    </>
  );
}

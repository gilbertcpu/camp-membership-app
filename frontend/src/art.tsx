/** Gambar garis dari mockup. */

const BAG_LINES = "M206 254h112M206 266h112M206 504h112M206 516h112";
const BAG_CHAIN = "M262 118v66M262 184l-46 40M262 184l46 40";

/** Samsak berayun. `mini`: versi kecil di kartu Home. */
export function Bag({ mini = false }: { mini?: boolean }) {
  const trace = mini ? "" : "animate-trace";
  const bag = (angle: number) => (
    <g
      key={angle}
      className={angle && !mini ? "animate-swing" : ""}
      style={{ transform: `rotate(${angle}deg)`, transformOrigin: "262px 118px" }}
    >
      <path className={angle ? "" : trace} pathLength="1" d={BAG_CHAIN} />
      <rect
        className={`fill-yellow ${angle ? "" : trace}`}
        pathLength="1"
        x="206"
        y="222"
        width="112"
        height="326"
        rx="18"
      />
      <path className={angle ? "" : trace} pathLength="1" d={BAG_LINES} />
      {!angle && (
        <rect className={trace} pathLength="1" x="246" y="318" width="32" height="132" rx="16" />
      )}
    </g>
  );
  return (
    <svg
      aria-hidden="true"
      viewBox={mini ? "0 110 352 445" : "0 0 390 844"}
      preserveAspectRatio="xMidYMin meet"
      fill="none"
      stroke="currentColor"
      strokeWidth={mini ? 5 : 1.25}
      strokeLinejoin="round"
      className={mini ? "-mt-1 h-[106px] w-[84px]" : "absolute inset-x-0 top-0 w-full"}
    >
      <path className={trace} pathLength="1" d="M0 118h390" />
      {[24, 16, 8, 0].map(bag)}
      <circle className="fill-yellow" cx="262" cy="118" r="6" />
    </svg>
  );
}

const PAD = "M-44 72C-70 50-78 10-73-28C-68-74-38-96 0-96C38-96 68-74 73-28C78 10 70 50 44 72Z";

/** Sepasang target tinju. */
export function Pads({ className = "absolute inset-x-0 top-0 w-full" }: { className?: string }) {
  const line = { className: "animate-trace", pathLength: 1 };
  const pad = (
    <>
      <rect {...line} x="-38" y="66" width="76" height="62" rx="12" fill="var(--color-ink)" />
      <path {...line} d="M-38 90h76M-38 104h76" />
      <path {...line} d={PAD} fill="var(--color-ink)" />
      <path {...line} d={PAD} transform="translate(0 -1.5) scale(.87)" />
      <circle {...line} cx="0" cy="-14" r="34" />
    </>
  );
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 390 560"
      fill="none"
      stroke="var(--color-paper)"
      strokeWidth="1.25"
      strokeLinecap="round"
      strokeLinejoin="round"
      className={className}
    >
      {[112, 130, 148].map((r, i) => (
        <circle key={r} {...line} cx="262" cy="226" r={r} opacity={[0.6, 0.4, 0.25][i]} />
      ))}
      <g transform="translate(122 392) rotate(-16)">
        {pad}
        <circle {...line} cx="0" cy="-14" r="13" />
      </g>
      <g transform="translate(260 240) rotate(12)">
        {pad}
        <circle className="animate-show fill-yellow" cx="0" cy="-14" r="13" stroke="none" />
      </g>
    </svg>
  );
}

const RING = [
  "M55 350L195 280L335 350L195 420Z",
  "M55 350L55 386L195 456L335 386L335 350M195 420v36",
  "M69 318L195 255L321 318L195 381Z",
  "M69 292L195 229L321 292L195 355Z",
  "M69 266L195 203L321 266L195 329Z",
];
const POSTS = ["M69 350L69 254", "M195 287L195 191", "M321 350L321 254", "M195 413L195 317"];

/** Ring di dalam bingkai scan. */
export function FightRing() {
  const line = { className: "animate-trace", pathLength: 1 };
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 390 560"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.25"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="absolute inset-x-0 top-0 w-full"
    >
      <path
        className="animate-show fill-yellow"
        d="M89 350L195 297L301 350L195 403Z"
        stroke="none"
      />
      {RING.map((d) => (
        <path key={d} {...line} d={d} />
      ))}
      {POSTS.map((d) => (
        <path key={d} {...line} d={d} strokeWidth="3" />
      ))}
      <path
        {...line}
        strokeWidth="2.5"
        d="M28 188v-22a26 26 0 0 1 26-26h22M314 140h22a26 26 0 0 1 26 26v22M362 474v22a26 26 0 0 1-26 26h-22M76 522h-22a26 26 0 0 1-26-26v-22"
      />
    </svg>
  );
}

const TRACE_BAG =
  "M512 950L565 950C590 965 600 985 602 1010C610 1120 640 1260 655 1360C664 1430 664 1500 662 1538L522 1538C520 1400 500 1250 480 1120C472 1060 468 1020 472 1000C480 975 495 965 512 950Z";

/** Ayunan samsak yang digambar di atas foto Welcome. Letaknya mengikuti potongan foto. */
export function PhotoSwing() {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 1020 2208"
      preserveAspectRatio="xMidYMid slice"
      fill="none"
      stroke="var(--color-paper)"
      strokeWidth="3.2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="pointer-events-none absolute inset-0 size-full"
    >
      <defs>
        <mask id="tas" maskUnits="userSpaceOnUse" x="0" y="0" width="1020" height="2208">
          <rect width="1020" height="2208" fill="#fff" stroke="none" />
          <path d={TRACE_BAG} fill="#000" stroke="none" />
        </mask>
      </defs>
      <g mask="url(#tas)">
        {[33, 22, 11].map((angle, i) => (
          <g
            key={angle}
            className="animate-swing"
            strokeOpacity={[0.45, 0.65, 0.85][i]}
            style={{ transform: `rotate(${angle}deg)`, transformOrigin: "523px 772px" }}
          >
            <path className="animate-trace" pathLength="1" d="M523 772L523 950" />
            <path className="animate-trace" pathLength="1" d={TRACE_BAG} />
          </g>
        ))}
      </g>
    </svg>
  );
}

/** Lingkaran sisa sesi: satu ruas per sesi, yang tebal masih tersisa. */
export function SessionRing({
  left,
  total,
  size = 104,
}: {
  left: number;
  total: number;
  size?: number;
}) {
  const around = 2 * Math.PI * 46;
  const step = around / total;
  const gap = total === 1 ? 0 : Math.min(6, step / 4);
  return (
    <svg
      role="img"
      aria-label={`${left} of ${total} sessions left`}
      width={size}
      height={size}
      viewBox="0 0 104 104"
      fill="none"
      stroke="currentColor"
      className="-mt-1 -mr-1 shrink-0"
    >
      {Array.from({ length: total }, (_, i) => (
        <circle
          key={i}
          cx="52"
          cy="52"
          r="46"
          strokeWidth={i < left ? 9 : 1.5}
          strokeDasharray={`${step - gap} ${around}`}
          transform={`rotate(${-90 + ((gap / 2 + step * i) / around) * 360} 52 52)`}
        />
      ))}
    </svg>
  );
}

const MARKS = {
  ok: "M54 77l15 15 28-33",
  no: "M57 57l36 36M93 57L57 93",
  wait: "M75 50v32M75 98v.5",
};

/** Cap bulat di layar hasil. */
export function Stamp({ mark, size = 120 }: { mark: keyof typeof MARKS; size?: number }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 150 150"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.5"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="shrink-0"
    >
      <circle cx="75" cy="75" r="72" />
      <circle cx="75" cy="75" r="56" opacity="0.6" />
      <path d={MARKS[mark]} strokeWidth={mark === "wait" ? 3 : 2.5} />
    </svg>
  );
}

/** Jam untuk checkout yang lewat waktu. */
export function Clock() {
  return (
    <svg
      aria-hidden="true"
      width="150"
      height="150"
      viewBox="0 0 150 150"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.25"
      strokeLinecap="round"
      className="shrink-0"
    >
      <circle cx="75" cy="75" r="72" />
      <circle cx="75" cy="75" r="58" opacity="0.6" />
      <path d="M75 17v8M75 125v8M17 75h8M125 75h8" />
      <path d="M75 75V34M75 75L58 46" strokeWidth="2.5" />
      <circle cx="75" cy="75" r="4" className="fill-yellow" stroke="none" />
    </svg>
  );
}

/** Logo resmi Google, sesuai aturan tombol "Continue with Google". */
export function GoogleLogo() {
  return (
    <svg aria-hidden="true" width="20" height="20" viewBox="0 0 48 48">
      <path
        fill="#EA4335"
        d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"
      />
      <path
        fill="#4285F4"
        d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"
      />
      <path
        fill="#FBBC05"
        d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"
      />
      <path
        fill="#34A853"
        d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"
      />
    </svg>
  );
}

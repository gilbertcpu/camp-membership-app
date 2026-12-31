import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from "react";
import { useId, useState } from "react";
import { Link, NavLink, useNavigate } from "react-router";
import { useBranch } from "./hooks";

// ── Kerangka layar ──

const TONES = {
  paper: "bg-paper text-ink",
  fog: "bg-fog text-ink",
  yellow: "bg-yellow text-ink",
  ink: "bg-ink text-paper",
};
export type Tone = keyof typeof TONES;

/** Satu layar penuh. Isinya selebar HP, warnanya selebar jendela. */
export function Screen({
  tone = "paper",
  nav = false,
  className = "",
  children,
}: {
  tone?: Tone;
  nav?: boolean;
  className?: string;
  children: ReactNode;
}) {
  return (
    <div className={`flex min-h-dvh flex-col ${TONES[tone]}`}>
      <main
        className={`mx-auto flex w-full max-w-[430px] flex-1 flex-col ${className || "gap-5 px-6 pt-5 pb-7"}`}
      >
        {children}
      </main>
      {nav && <Nav />}
    </div>
  );
}

const TABS = [
  { to: "/", label: "Home", icon: "M4 11l8-7 8 7v9h-5v-6H9v6H4z" },
  { to: "/schedule", label: "Schedule", icon: "M4 6h16v14H4zM4 10h16M8 3v5M16 3v5" },
  {
    to: "/check-in",
    label: "Check-in",
    icon: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 18h2v2h-2z",
  },
  {
    to: "/coaches",
    label: "Coaches",
    icon: "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c0-4 3-7 7-7s7 3 7 7M16 3.5a4 4 0 0 1 0 7M18 14.5c2.5 1 4 3.5 4 6.5",
  },
  {
    to: "/profile",
    label: "Profile",
    icon: "M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c0-4 3.5-7 8-7s8 3 8 7",
  },
];

function Nav() {
  return (
    <nav
      aria-label="Main menu"
      className="sticky bottom-0 z-10 border-line border-t bg-paper pb-[env(safe-area-inset-bottom)] text-ink"
    >
      <div className="mx-auto grid h-[74px] max-w-[430px] grid-cols-5 text-xs">
        {TABS.map((tab) => (
          <NavLink
            key={tab.to}
            to={tab.to}
            end={tab.to === "/"}
            className={({ isActive }) =>
              `flex flex-col items-center justify-center gap-1.5 ${isActive ? "font-medium text-ink" : "text-muted"}`
            }
          >
            <Icon d={tab.icon} size={22} />
            {tab.label}
          </NavLink>
        ))}
      </div>
    </nav>
  );
}

export function Icon({ d, size = 24, width = 1.5 }: { d: string; size?: number; width?: number }) {
  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={width}
      strokeLinecap="round"
      strokeLinejoin="round"
      className="shrink-0"
    >
      <path d={d} />
    </svg>
  );
}
export const Chevron = ({ size = 18 }: { size?: number }) => (
  <Icon d="M9 5l7 7-7 7" size={size} width={2} />
);

/** Tombol kembali. `round`: lingkaran putih, dipakai di layar berlatar abu-abu dan hitam. */
export function Back({
  to,
  onClick,
  round,
}: {
  to?: string;
  onClick?: () => void;
  round?: "light" | "dark";
}) {
  const navigate = useNavigate();
  const shape = round
    ? `rounded-full ${round === "light" ? "bg-white" : "bg-[#2a2a26]"}`
    : "-ml-2.5";
  const className = `print:hidden flex size-11 shrink-0 items-center justify-center ${shape}`;
  const icon = round ? (
    <Icon d="M15 5l-7 7 7 7" size={20} width={2} />
  ) : (
    <Icon d="M20 12H4M11 5l-7 7 7 7" size={26} />
  );
  return onClick ? (
    <button type="button" aria-label="Back" className={className} onClick={onClick}>
      {icon}
    </button>
  ) : (
    <Link
      aria-label="Back"
      to={to ?? "/"}
      className={className}
      onClick={(event) => {
        // Kembali ke layar sebelumnya kalau ada, supaya tombol Back HP juga wajar.
        if (window.history.state?.idx > 0) {
          event.preventDefault();
          navigate(-1);
        }
      }}
    >
      {icon}
    </Link>
  );
}

/** Judul kecil untuk layar abu-abu: tombol bulat, lalu judul. */
export function SmallHeader({
  children,
  to,
  onBack,
}: {
  children: ReactNode;
  to?: string;
  onBack?: () => void;
}) {
  return (
    <>
      <Back to={to} onClick={onBack} round="light" />
      <h1 className="title-sm mt-6 mb-2">{children}</h1>
    </>
  );
}

/** Tombol di dasar layar. */
export function Actions({ children, tight }: { children: ReactNode; tight?: boolean }) {
  return (
    <div className={`print:hidden mt-auto flex flex-col ${tight ? "gap-1" : "gap-2.5"}`}>
      {children}
    </div>
  );
}

// ── Pilihan ──

/** Pil abu-abu berisi 2 atau 3 pilihan. */
export function Segments<T extends string | number>({
  options,
  value,
  onChange,
  label,
  dark = false,
}: {
  options: { value: T; label: string }[];
  value: T;
  onChange: (value: T) => void;
  label: string;
  dark?: boolean;
}) {
  return (
    <div
      role="group"
      aria-label={label}
      className={`grid auto-cols-fr grid-flow-col gap-1 rounded-full p-1 ${dark ? "bg-[#e6e6e2]" : "bg-mist"}`}
    >
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
          className={`h-11 whitespace-nowrap rounded-full px-1 font-medium text-[15px] ${option.value === value ? "bg-white" : ""}`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

export function BranchSwitch({ dark }: { dark?: boolean }) {
  const { branches, branch, choose } = useBranch();
  return (
    <Segments
      label="Branch"
      dark={dark}
      options={branches.map((b) => ({ value: b.id, label: b.name }))}
      value={branch.id}
      onChange={choose}
    />
  );
}

/** Tombol pilihan kecil: disiplin, tanggal, dan jam private. */
export function Choice({
  on,
  off,
  solid,
  className = "",
  ...props
}: { on: boolean; off?: boolean; solid?: boolean } & ButtonHTMLAttributes<HTMLButtonElement>) {
  const color = on
    ? "border-ink bg-ink text-paper"
    : off
      ? "border-[#e6e6e2] text-[#73736c] line-through"
      : solid
        ? "border-white bg-white"
        : "border-[#b9b9b3]";
  return (
    <button
      type="button"
      aria-pressed={on}
      disabled={off}
      className={`min-h-[46px] whitespace-nowrap rounded-full border p-0.5 text-[15px] leading-tight ${color} ${className}`}
      {...props}
    />
  );
}

export function Radio({ on }: { on: boolean }) {
  return (
    <span
      aria-hidden="true"
      className={`size-[22px] shrink-0 rounded-full border-ink ${on ? "border-[7px]" : "border"}`}
    />
  );
}

/** Lembar dari bawah layar. */
export function Sheet({
  title,
  onClose,
  children,
}: {
  title: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-20 flex flex-col justify-end">
      <button
        type="button"
        aria-label="Close"
        onClick={onClose}
        className="absolute inset-0 bg-ink/45"
      />
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onKeyDown={(event) => event.key === "Escape" && onClose()}
        className="relative mx-auto flex max-h-[92dvh] w-full max-w-[430px] animate-rise flex-col overflow-y-auto rounded-t-[28px] bg-white px-6 pt-7 pb-[max(24px,env(safe-area-inset-bottom))] text-ink"
      >
        <h2 className="mb-3.5 font-normal text-2xl tracking-tight">{title}</h2>
        {children}
      </div>
    </div>
  );
}

// ── Isian ──

export function Field({
  label,
  error,
  hint,
  ...input
}: {
  label: string;
  error?: string | null;
  hint?: string;
} & InputHTMLAttributes<HTMLInputElement>) {
  const id = useId();
  const [visible, setVisible] = useState(false);
  const secret = input.type === "password";
  return (
    <div className="flex flex-col">
      <label htmlFor={id} className="text-[15px] text-muted">
        {label}
      </label>
      <div className={`flex border-b ${error ? "border-danger" : "border-edge"}`}>
        <input
          id={id}
          aria-invalid={!!error}
          aria-describedby={error || hint ? `${id}-note` : undefined}
          {...input}
          type={secret && visible ? "text" : input.type}
          className="h-12 min-w-0 flex-1 bg-transparent text-[21px] tracking-[-0.01em] outline-none"
        />
        {secret && (
          <button
            type="button"
            aria-pressed={visible}
            className="h-12 pl-3.5 font-medium text-[15px]"
            onClick={() => setVisible(!visible)}
          >
            {visible ? "Hide" : "Show"}
          </button>
        )}
      </div>
      {(error || hint) && (
        <p id={`${id}-note`} className={`pt-1.5 text-sm ${error ? "text-danger" : "text-muted"}`}>
          {error || hint}
        </p>
      )}
    </div>
  );
}

/** Isian di dalam kartu putih. */
export function PanelField({
  label,
  ...input
}: { label: string } & InputHTMLAttributes<HTMLInputElement>) {
  const id = useId();
  return (
    <div className="border-line pt-3 pb-1.5 not-first:border-t">
      <label htmlFor={id} className="text-[13px] text-muted">
        {label}
      </label>
      <input
        id={id}
        {...input}
        className="block h-9 w-full bg-transparent text-lg tracking-[-0.01em] outline-none"
      />
    </div>
  );
}

// ── Isi ──

export function Rows({
  rows,
  tone = "panel",
}: {
  rows: [label: string, value: ReactNode][];
  tone?: "panel" | "yellow" | "ink";
}) {
  if (tone === "panel")
    return (
      <dl className="flex flex-col gap-2.5">
        {rows.map(([label, value]) => (
          <div key={label} className="flex justify-between gap-4 text-base">
            <dt className="shrink-0 text-muted">{label}</dt>
            <dd className="text-right">{value}</dd>
          </div>
        ))}
      </dl>
    );
  return (
    <dl className="flex flex-col">
      {rows.map(([label, value]) => (
        <div
          key={label}
          className={`flex justify-between gap-3 border-t py-3.5 text-base ${tone === "ink" ? "border-[#44443f]" : "border-ink/35"}`}
        >
          <dt>{label}</dt>
          <dd className="text-right">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Avatar({
  name,
  photo,
  size,
}: {
  name: string;
  photo?: string | null;
  size: number;
}) {
  return photo ? (
    <img
      src={photo}
      alt=""
      className="shrink-0 rounded-full object-cover"
      style={{ width: size, height: size }}
    />
  ) : (
    <span
      aria-hidden="true"
      className="flex shrink-0 items-center justify-center rounded-full bg-[#e4e4e0] font-medium text-soft"
      style={{ width: size, height: size, fontSize: size / 3 }}
    >
      {name
        .split(/\s+/)
        .slice(0, 2)
        .map((word) => word[0]?.toUpperCase())
        .join("")}
    </span>
  );
}

export function ErrorNote({ error, dark }: { error: Error | null; dark?: boolean }) {
  if (!error) return null;
  return (
    <p role="alert" className={`text-[15px] leading-snug ${dark ? "text-yellow" : "text-danger"}`}>
      {error.message}
    </p>
  );
}

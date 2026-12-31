import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, useDeferredValue, useState } from "react";
import { Link } from "react-router";
import { api, type Membership, type PrivateSession, type Scan } from "../api";
import { Stamp } from "../art";
import { clock, count, longDate } from "../format";
import { useStaffBranch } from "../hooks";
import { Actions, Avatar, ErrorNote, Icon, Rows, Screen, SmallHeader, type Tone } from "../ui";
import { Scanner } from "./Scanner";

interface ScanRequest {
  code?: string;
  user_id?: number;
  membership_id?: number;
  private_session_id?: number;
  again?: boolean;
}

/** Halaman utama admin: scan, cari nama, dan hasilnya. */
export function Door() {
  const { branch } = useStaffBranch();
  const queryClient = useQueryClient();
  const [finding, setFinding] = useState(false);
  const [result, setResult] = useState<Scan | null>(null);
  const today = useQuery({
    queryKey: ["door", branch.id],
    queryFn: () => api<{ checkins_today: number }>(`/admin/branches/${branch.id}/door`),
    refetchInterval: 30_000,
  });
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["door"] });
    queryClient.invalidateQueries({ queryKey: ["find"] });
  };
  const scan = useMutation({
    mutationFn: (request: ScanRequest) =>
      api<Scan>("/admin/checkins", { method: "POST", body: { branch_id: branch.id, ...request } }),
    onSuccess: (next) => {
      setResult(next);
      refresh();
    },
  });
  const undo = useMutation({
    mutationFn: (id: number) => api<void>(`/admin/checkins/${id}/undo`, { method: "POST" }),
    onSuccess: () => {
      next();
      refresh();
    },
  });
  function next() {
    setResult(null);
    setFinding(false);
    undo.reset();
    scan.reset();
  }
  const busy = scan.isPending || undo.isPending;

  return (
    <>
      <Screen tone="ink" className="px-6 pt-7 pb-5">
        <div className="flex h-11 items-center justify-between gap-3">
          <span className="font-medium">{branch.name}</span>
          <span className="text-pale">{today.data?.checkins_today ?? 0} today</span>
        </div>
        <h1 className="mt-7 text-[46px] leading-[1.04] tracking-[-0.04em]">Scan a member.</h1>
        <Scanner
          paused={busy || finding || result !== null}
          onScan={(code) => scan.mutate({ code })}
        />
        <div className="mt-3 min-h-6 text-center">
          <ErrorNote error={finding ? null : scan.error} dark />
        </div>
        <Actions tight>
          <button type="button" className="pill pill-line" onClick={() => setFinding(true)}>
            Find by name
          </button>
          <div className="flex justify-between gap-2">
            <Link to="/admin/payments" className="pill-text flex items-center justify-center">
              Payments
            </Link>
            <Link to="/admin/announcement" className="pill-text flex items-center justify-center">
              Announcement
            </Link>
            <Link to="/admin/more" className="pill-text flex items-center justify-center">
              More
            </Link>
          </div>
        </Actions>
      </Screen>
      {/* Kamera di bawahnya tetap menyala, jadi member berikutnya bisa langsung di-scan. */}
      {(finding || result) && (
        <div className="fixed inset-0 z-20 overflow-y-auto">
          {result ? (
            <Result
              key={`${result.at}${result.result}`}
              scan={result}
              here={branch.name}
              busy={busy}
              error={scan.error ?? undo.error}
              onNext={next}
              onFind={() => {
                setResult(null);
                setFinding(true);
              }}
              onUndo={() => result.checkin_id && undo.mutate(result.checkin_id)}
              onAgain={(choice) =>
                result.user_id && scan.mutate({ user_id: result.user_id, ...choice })
              }
            />
          ) : (
            <Find
              branchId={branch.id}
              busy={busy}
              error={scan.error}
              onBack={next}
              onPick={(user_id) => scan.mutate({ user_id })}
            />
          )}
        </div>
      )}
    </>
  );
}

interface Found {
  id: number;
  name: string;
  package: string | null;
  status: string;
  problem: boolean;
}

function Find({
  branchId,
  busy,
  error,
  onBack,
  onPick,
}: {
  branchId: number;
  busy: boolean;
  error: Error | null;
  onBack: () => void;
  onPick: (userId: number) => void;
}) {
  const [text, setText] = useState("");
  const q = useDeferredValue(text.trim());
  const found = useQuery({
    queryKey: ["find", branchId, q],
    queryFn: () => api<Found[]>(`/admin/branches/${branchId}/members?q=${encodeURIComponent(q)}`),
    placeholderData: (previous) => previous,
  });
  return (
    <Screen tone="fog" className="gap-3 px-6 py-7">
      <SmallHeader onBack={onBack}>Find a member</SmallHeader>
      <label className="panel flex h-14 items-center gap-3 px-5">
        <span className="text-muted">
          <Icon size={20} width={1.75} d="M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM16.5 16.5L21 21" />
        </span>
        <input
          type="search"
          aria-label="Name or phone number"
          placeholder="Name or phone number"
          value={text}
          onChange={(e) => setText(e.target.value)}
          className="h-full min-w-0 flex-1 bg-transparent text-[17px] outline-none"
        />
      </label>
      <ErrorNote error={error ?? found.error} />
      {found.data && (
        <div className="panel px-5 py-1">
          {found.data.map((m) => (
            <button
              key={m.id}
              type="button"
              disabled={busy}
              onClick={() => onPick(m.id)}
              className="flex min-h-[72px] w-full items-center justify-between gap-3 border-line text-left not-first:border-t"
            >
              <span>
                <span className="block text-[17px] tracking-[-0.01em]">{m.name}</span>
                <span className="mt-0.5 block text-muted text-sm">{m.package}</span>
              </span>
              <span className={`whitespace-nowrap text-sm ${m.problem ? "text-danger" : ""}`}>
                {m.status}
              </span>
            </button>
          ))}
          {found.data.length === 0 && (
            <p className="py-5 text-muted">
              {q
                ? "No member matches that. Check the spelling or try the phone number."
                : "Members who check in here will show up. Type a name to search everyone."}
            </p>
          )}
        </div>
      )}
    </Screen>
  );
}

type Choice = Pick<ScanRequest, "membership_id" | "private_session_id" | "again">;

function Result({
  scan,
  here,
  busy,
  error,
  onNext,
  onFind,
  onUndo,
  onAgain,
}: {
  scan: Scan;
  here: string;
  busy: boolean;
  error: Error | null;
  onNext: () => void;
  onFind: () => void;
  onUndo: () => void;
  onAgain: (choice: Choice) => void;
}) {
  const m = scan.membership;
  const p = scan.private;
  const first = scan.member_name?.split(" ")[0] ?? "This member";
  const minutes = scan.last_at
    ? Math.max(0, Math.round((Date.parse(scan.at) - Date.parse(scan.last_at)) / 60_000))
    : 0;
  const nextButton = (style = "pill-ink") => (
    <button type="button" className={`pill ${style}`} onClick={onNext}>
      Scan next
    </button>
  );
  const second = (label: string, onClick: () => void) => (
    <button type="button" className="pill pill-text" disabled={busy} onClick={onClick}>
      {label}
    </button>
  );
  const page = (
    tone: Tone,
    mark: "ok" | "no" | "wait",
    title: string,
    text: string,
    buttons: ReactNode,
    details?: ReactNode,
  ) => (
    <Screen tone={tone} className="gap-[18px] px-6 pt-14 pb-5">
      <Stamp mark={mark} size={104} />
      <h1 role="status" className="mt-2 text-[46px] leading-[1.04] tracking-[-0.04em]">
        {title}
      </h1>
      <p className={`text-lg leading-[1.45] ${tone === "ink" ? "text-pale" : ""}`}>{text}</p>
      {details ??
        (scan.member_name && (
          <MemberCard scan={scan} checkedIn={scan.result === "ok" ? clock(scan.at) : null} />
        ))}
      <ErrorNote error={error} dark={tone === "ink"} />
      <Actions tight>{buttons}</Actions>
    </Screen>
  );

  if (scan.result === "ok")
    return page(
      "yellow",
      "ok",
      "Checked in.",
      p
        ? `Private with Coach ${p.coach.name} at ${clock(p.starts_at)}.`
        : scan.moved
          ? `That was the last session. The next ${scan.moved.package_name} starts today.`
          : m?.sessions_left === 0
            ? "That was the last session."
            : `${count(m?.sessions_left ?? 0, "session")} left.`,
      <>
        {nextButton()}
        {second("Undo", onUndo)}
      </>,
    );
  if (scan.result === "already_in")
    return page(
      "fog",
      "wait",
      "Already in.",
      `${first} checked in at ${scan.last_at ? clock(scan.last_at) : ""}, ${minutes < 1 ? "just now" : `${count(minutes, "minute")} ago`}.${
        scan.can_repeat ? " Check in again only for another class. It uses 1 more session." : ""
      }`,
      <>
        {nextButton()}
        {scan.can_repeat &&
          second("Check in again", () =>
            onAgain({ again: true, membership_id: m?.id, private_session_id: p?.id }),
          )}
      </>,
    );
  if (scan.result === "choose")
    return page(
      "fog",
      "wait",
      "Which one?",
      `${first} has more than one thing to check in for.`,
      second("Cancel", onNext),
      <div className="panel px-5 py-1">
        {scan.private_choices.map((s) => (
          <PickRow
            key={`p${s.id}`}
            title={`Private ${s.discipline}, ${clock(s.starts_at)}`}
            detail={`Coach ${s.coach.name}`}
            busy={busy}
            onClick={() => onAgain({ private_session_id: s.id })}
          />
        ))}
        {scan.choices.map((c) => (
          <PickRow
            key={c.id}
            title={c.package.name}
            detail={`${count(c.sessions_left, "session")} left`}
            busy={busy}
            onClick={() => onAgain({ membership_id: c.id })}
          />
        ))}
      </div>,
    );

  const [title, text] = {
    wrong_branch: [
      "Wrong branch.",
      `${first}’s package only works at ${m?.branch.name}. No session was used.`,
    ],
    no_sessions: [
      "No sessions left.",
      m?.status === "active"
        ? `${first} has used all sessions for this month.`
        : `${first} has used all ${count(m?.sessions_total ?? 0, "session")} and needs a new package.`,
    ],
    ended: [
      "Package ended.",
      `${first}’s package ended on ${m ? longDate(m.ends_on) : ""} and needs renewing.`,
    ],
    no_package: ["No package.", `${first} has no package at ${here}. They can buy one in the app.`],
    old_code: [
      "Old code.",
      "This QR has expired, so it may be a screenshot. Ask the member to open Check-in in the app.",
    ],
    unknown: ["Unknown code.", "This QR isn’t from the camp app."],
  }[scan.result];
  return page(
    "ink",
    "no",
    title ?? "",
    text ?? "",
    <>
      {nextButton("pill-yellow")}
      {second("Find by name", onFind)}
    </>,
  );
}

function PickRow({
  title,
  detail,
  busy,
  onClick,
}: {
  title: string;
  detail: string;
  busy: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      disabled={busy}
      onClick={onClick}
      className="flex min-h-[72px] w-full items-center justify-between gap-3 border-line text-left not-first:border-t"
    >
      <span className="text-[17px]">{title}</span>
      <span className="text-muted text-sm">{detail}</span>
    </button>
  );
}

function MemberCard({ scan, checkedIn }: { scan: Scan; checkedIn: string | null }) {
  const m = scan.membership;
  const p = scan.private;
  const rows: [string, ReactNode][] = [
    ...(m ? about(m) : p ? aboutPrivate(p) : []),
    ...(checkedIn ? ([["Checked in", checkedIn]] as [string, string][]) : []),
  ];
  return (
    <div className="panel flex flex-col gap-3.5 px-5 py-[18px] text-ink">
      <div className="flex items-center gap-3.5">
        <Avatar name={scan.member_name ?? ""} photo={scan.member_photo} size={48} />
        <div>
          <div className="text-xl tracking-[-0.02em]">{scan.member_name}</div>
          <div className="mt-0.5 text-[15px] text-muted">
            {m
              ? `${m.package.name}, ${m.branch.name}`
              : p
                ? `Private ${p.discipline}, ${p.branch.name}`
                : "No package yet"}
          </div>
        </div>
      </div>
      {rows.length > 0 && <Rows rows={rows} />}
    </div>
  );
}
const about = (m: Membership): [string, string][] => [
  ["Sessions", `${m.sessions_left} of ${m.sessions_total} left`],
  [m.status === "ended" ? "Ended" : "Ends", longDate(m.ends_on)],
];
const aboutPrivate = (p: PrivateSession): [string, string | number][] => [
  ["Coach", p.coach.name],
  ["Starts", clock(p.starts_at)],
  ["People", p.people],
];

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { QRCodeSVG } from "qrcode.react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { api, type Moved, type Scan } from "../api";
import { SessionRing, Stamp } from "../art";
import { clock, count, dayDate, longDate, shortDate } from "../format";
import { useBranch, useCountdown, useProfile, useUser } from "../hooks";
import { Actions, Rows, Screen } from "../ui";

/** QR berganti tiap 30 detik. Begitu admin men-scan, hasilnya muncul di layar ini. */
export function Checkin() {
  const user = useUser();
  const navigate = useNavigate();
  const { branch } = useBranch();
  const { data: profile } = useProfile();
  const [result, setResult] = useState<Scan | null>(null);

  const qr = useQuery({
    queryKey: ["qr"],
    queryFn: () => api<{ code: string; seconds_left: number }>("/me/qr"),
    refetchInterval: (query) => (query.state.data?.seconds_left ?? 5) * 1000 + 300,
    staleTime: 0,
    gcTime: 0,
  });
  const left = useCountdown(qr.data?.seconds_left ?? 0, qr.dataUpdatedAt);

  // Hasil scan yang sudah ada sebelum layar ini dibuka tidak ditampilkan lagi.
  const scan = useQuery({
    queryKey: ["last-scan"],
    queryFn: () => api<Scan | null>("/me/last-scan"),
    refetchInterval: 2000,
    staleTime: 0,
    gcTime: 0,
  });
  const queryClient = useQueryClient();
  const before = useRef<string | null | undefined>(undefined);
  useEffect(() => {
    if (scan.data === undefined) return;
    const at = scan.data?.at ?? null;
    if (before.current === undefined) before.current = at;
    else if (scan.data && at !== before.current) {
      before.current = at;
      setResult(scan.data);
      queryClient.invalidateQueries({ queryKey: ["profile"] });
    }
  }, [scan.data, queryClient]);

  if (result) return <ScanResult scan={result} onDone={() => navigate("/")} />;

  const active = profile?.memberships.filter(
    (m) => m.branch.id === branch.id && m.status === "active",
  );
  return (
    <Screen tone="yellow" nav className="gap-5 px-6 pt-9 pb-6">
      <h1 className="title-xl">
        Show this
        <br />
        to the admin.
      </h1>
      <div className="mt-1.5 flex flex-col items-center self-center">
        <div className="rounded-[32px] bg-white p-[34px]">
          {qr.data && left > 0 ? (
            <QRCodeSVG value={qr.data.code} size={232} level="M" title="Your member QR code" />
          ) : (
            <div className="flex size-[232px] items-center justify-center text-center text-muted">
              {qr.error ? qr.error.message : "Getting a new code"}
            </div>
          )}
        </div>
        <div className="mt-5 text-[17px] tabular-nums">New code in {left}s</div>
        <div className="mt-2.5 h-0.5 w-[232px] bg-ink/20">
          <div className="h-0.5 bg-ink" style={{ width: `${(left / 30) * 100}%` }} />
        </div>
      </div>
      <div className="mt-auto flex flex-col gap-3">
        <div className="text-[22px] tracking-[-0.02em]">{user.name}</div>
        {active?.map((m) => (
          <div key={m.id} className="flex items-end justify-between gap-3">
            <div className="mono">
              {m.package.name}, {m.branch.name}
            </div>
            <div className="whitespace-nowrap text-lg leading-none tracking-[-0.01em]">
              {count(m.sessions_left, "session")} left
            </div>
          </div>
        ))}
        {active?.length === 0 && <div className="mono">No active package at {branch.name}</div>}
      </div>
      <p className="border-ink border-t pt-3.5 text-[15px] leading-normal">
        1 check-in uses 1 session. Screenshots don’t work, so open the app when you arrive.
      </p>
    </Screen>
  );
}

function ScanResult({ scan, onDone }: { scan: Scan; onDone: () => void }) {
  const [showMoved, setShowMoved] = useState(false);
  const m = scan.membership;
  const here = scan.branch?.name ?? "this branch";

  if (scan.result === "ok" && showMoved && scan.moved)
    return <StartingSooner moved={scan.moved} used={m?.sessions_total ?? 0} onDone={onDone} />;

  if (scan.result === "ok")
    return (
      <Screen tone="yellow" className="gap-5 px-6 pt-21 pb-7">
        {m ? (
          <SessionRing left={m.sessions_left} total={m.sessions_total} size={150} />
        ) : (
          <Stamp mark="ok" size={130} />
        )}
        <h1 className="mt-4 text-[56px] leading-[1.02] tracking-[-0.045em]">You’re in.</h1>
        <p className="text-lg leading-normal">
          {m
            ? `${count(m.sessions_left, "session")} left on ${m.package.name}.`
            : `Private ${scan.private?.discipline} with Coach ${scan.private?.coach.name}.`}
        </p>
        <div className="mt-2">
          <Rows
            tone="yellow"
            rows={[
              ["Checked in", `${dayDate(scan.at)}, ${clock(scan.at)}`],
              ["Branch", scan.branch?.code],
              ...(m ? ([["Package ends", longDate(m.ends_on)]] as [string, ReactNode][]) : []),
            ]}
          />
        </div>
        <Actions>
          <button
            type="button"
            className="pill pill-ink"
            onClick={() => (scan.moved ? setShowMoved(true) : onDone())}
          >
            Done
          </button>
        </Actions>
      </Screen>
    );

  const refusals: Partial<Record<Scan["result"], { title: string; text: string; buy: string }>> = {
    wrong_branch: {
      title: "Wrong branch.",
      text: `Your package is for ${m?.branch.name}, and you’re at ${here}. No session was used.`,
      buy: `Buy a ${here} package`,
    },
    no_sessions: {
      title: "No sessions left.",
      text:
        m?.status === "active"
          ? `You’ve used all ${m.sessions_total} sessions for this month on ${m.package.name}.`
          : `You’ve used all ${count(m?.sessions_total ?? 0, "session")} on ${m?.package.name}. Buy a new package and it starts today.`,
      buy: "Buy a package",
    },
    ended: {
      title: "Package ended.",
      text: `Your ${m?.package.name} ended on ${m ? longDate(m.ends_on) : ""}. Renew it and you can train today.`,
      buy: "Renew",
    },
    no_package: {
      title: "No package yet.",
      text: `You don’t have a package at ${here}. Buy one and it starts today.`,
      buy: "Buy a package",
    },
  };
  const refusal = refusals[scan.result];
  if (!refusal) return null;
  return (
    <Screen tone="ink" className="gap-5 px-6 pt-21 pb-5">
      <Stamp mark="no" size={130} />
      <h1 className="mt-4 text-[56px] leading-[1.02] tracking-[-0.045em]">{refusal.title}</h1>
      <p className="text-lg text-pale leading-normal">{refusal.text}</p>
      <Actions tight>
        <Link to="/packages" state={{ branch: scan.branch?.id }} className="pill pill-yellow">
          {refusal.buy}
        </Link>
        <Link to="/" className="pill pill-text">
          Home
        </Link>
      </Actions>
    </Screen>
  );
}

function StartingSooner({
  moved,
  used,
  onDone,
}: {
  moved: Moved;
  used: number;
  onDone: () => void;
}) {
  const span = (from: string, to: string) => `${shortDate(from)} to ${shortDate(to)}`;
  const bar = "absolute flex h-[46px] w-[79%] items-center justify-center rounded-full";
  return (
    <Screen className="gap-[22px] px-6 pt-14 pb-7">
      <h1 className="text-[58px] leading-none tracking-[-0.045em]">
        Starting
        <br />
        sooner.
      </h1>
      <p className="text-lg text-soft leading-normal">
        You’ve used all {count(used, "session")}, so your next {moved.package_name} starts today.
      </p>
      <div
        role="img"
        aria-label={`The new package moves from ${span(moved.old_starts_on, moved.old_ends_on)}, to ${span(moved.starts_on, moved.ends_on)}`}
        className="relative mt-2.5 h-[158px] border-ink border-l"
      >
        <span className="absolute left-2.5 text-sm leading-none">
          Last session, {shortDate(moved.starts_on)}
        </span>
        <span
          className={`${bar} top-[34px] left-[21%] border border-edge border-dashed text-muted`}
        >
          {span(moved.old_starts_on, moved.old_ends_on)}
        </span>
        <span className={`${bar} top-24 left-0 animate-sooner bg-yellow font-medium`}>
          {span(moved.starts_on, moved.ends_on)}
        </span>
      </div>
      <dl className="grid grid-cols-2 gap-3 border-line border-t pt-[18px]">
        {(
          [
            ["Starts", moved.starts_on, moved.old_starts_on],
            ["Expires", moved.ends_on, moved.old_ends_on],
          ] as const
        ).map(([label, now, old]) => (
          <div key={label}>
            <dt className="text-[15px] text-soft">{label}</dt>
            <dd className="mt-1 whitespace-nowrap text-[25px] leading-[1.1] tracking-[-0.03em]">
              {longDate(now)}
            </dd>
            <dd className="mt-1 text-[15px] text-muted">
              <s>{longDate(old)}</s>
            </dd>
          </div>
        ))}
      </dl>
      <Actions>
        <button type="button" className="pill pill-ink" onClick={onDone}>
          Got it
        </button>
      </Actions>
    </Screen>
  );
}

import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { api, type GymClass, type Membership } from "../api";
import { Bag, SessionRing } from "../art";
import {
  count,
  DAYS,
  dayDate,
  clock,
  hm,
  longDate,
  rupiah,
  shortDate,
  timeNow,
  weekday,
} from "../format";
import { useBranch, usePackages, useProfile, useUser } from "../hooks";
import { BranchSwitch, Chevron, ErrorNote, Icon, Screen } from "../ui";

export function Home() {
  const user = useUser();
  const { branch } = useBranch();
  const { data: profile, error } = useProfile();
  const here = profile?.memberships.filter((m) => m.branch.id === branch.id) ?? [];
  const active = here.filter((m) => m.status === "active");
  const next = here.filter((m) => m.status === "upcoming");
  const isNew = profile?.memberships.length === 0;
  const moving = profile?.privates.filter((p) => p.status === "needs_new_time") ?? [];

  return (
    <Screen nav className="gap-[22px] px-6 pt-7 pb-6">
      <div className="flex items-center justify-between">
        <h1 className="text-[28px] leading-[1.15] tracking-[-0.02em]">
          Hi, {user.name.split(" ")[0]}.
        </h1>
        <Link
          to="/reminders"
          aria-label="Reminders"
          className="-mr-2.5 flex size-11 items-center justify-center"
        >
          <Icon d="M6 9a6 6 0 0 1 12 0c0 6 2 7 2 7H4s2-1 2-7M10 20h4" />
        </Link>
      </div>
      <BranchSwitch />
      <ErrorNote error={error} />
      {moving.map((p) => (
        <Link
          key={p.id}
          to={`/private/${p.id}`}
          className="flex items-center justify-between gap-3 rounded-[20px] bg-ink px-[22px] py-4 text-paper"
        >
          <span>
            <span className="block font-medium">Coach {p.coach.name} can’t make it</span>
            <span className="mt-0.5 block text-pale text-sm">
              Pick a new time for {dayDate(p.starts_at)}, {clock(p.starts_at)}
            </span>
          </span>
          <Chevron />
        </Link>
      ))}
      {profile && (
        <div className="flex flex-col gap-2">
          {active.map((m) => (
            <PackageCard key={m.id} membership={m} compact={active.length + next.length > 1} />
          ))}
          {isNew && <FirstPackage />}
          {!isNew && active.length === 0 && (
            <NoPackage
              here={here}
              elsewhere={profile.memberships.find((m) => m.status === "active")}
            />
          )}
          {next.map((m) => (
            <NextPackage key={m.id} membership={m} />
          ))}
        </div>
      )}
      <div className="grid grid-cols-2 gap-2.5">
        <Link to="/packages" className="pill pill-ink min-h-[54px] text-base">
          {active.length > 0 ? "Renew" : "Buy package"}
        </Link>
        <Link to="/private" className="pill pill-line min-h-[54px] text-base">
          Book private
        </Link>
      </div>
      {isNew ? <HowItWorks /> : <UpNext branchId={branch.id} />}
    </Screen>
  );
}

export function PackageCard({
  membership: m,
  compact,
}: {
  membership: Membership;
  compact?: boolean;
}) {
  return (
    <section
      className={`flex flex-col justify-between rounded-3xl bg-yellow p-[22px] ${compact ? "min-h-[222px]" : "min-h-[252px]"}`}
    >
      <div className="flex items-start justify-between">
        <h2 className="text-[19px] tracking-[-0.01em]">{m.package.name}</h2>
        <SessionRing left={m.sessions_left} total={m.sessions_total} />
      </div>
      <div>
        <p className="text-[42px] leading-none tracking-[-0.04em]">
          {count(m.sessions_left, "session")} left.
        </p>
        <p className="mono mt-3">
          {m.sessions_used === 0
            ? `Started ${longDate(m.starts_on)}`
            : `${m.sessions_used} of ${m.sessions_total} used`}
          <br />
          Ends {longDate(m.ends_on)}
        </p>
      </div>
    </section>
  );
}

function NextPackage({ membership: m }: { membership: Membership }) {
  return (
    <div className="flex min-h-16 items-center justify-between gap-3 rounded-[20px] border border-ink px-[22px] py-2">
      <div>
        <div className="font-medium">Next: {m.package.name}</div>
        <div className="mt-0.5 text-sm text-soft">Sooner if your sessions run out</div>
      </div>
      <div className="whitespace-nowrap text-xl tracking-[-0.02em]">{shortDate(m.starts_on)}</div>
    </div>
  );
}

function FirstPackage() {
  const { branch } = useBranch();
  const { data } = usePackages(branch.id);
  const visit = data?.find((i) => i.package.category === "visit");
  return (
    <section className="flex min-h-[252px] flex-col justify-between rounded-3xl bg-yellow p-[22px]">
      <div className="flex items-start justify-between">
        <h2 className="text-[19px] tracking-[-0.01em]">No package yet</h2>
        <Bag mini />
      </div>
      <div>
        <p className="text-[38px] leading-none tracking-[-0.04em]">
          Pick your first
          <br />
          package.
        </p>
        <p className="mono mt-3">{visit ? `One visit from ${rupiah(visit.price)}` : " "}</p>
      </div>
    </section>
  );
}

function NoPackage({ here, elsewhere }: { here: Membership[]; elsewhere?: Membership }) {
  const { branch } = useBranch();
  const last = here.filter((m) => m.status !== "upcoming").at(-1);
  return (
    <section className="flex min-h-[252px] flex-col justify-between rounded-3xl border border-ink p-[22px]">
      <p className="text-[34px] leading-[1.08] tracking-[-0.03em]">
        {last?.status === "used_up"
          ? "No sessions left."
          : last
            ? "Package ended."
            : `No package at ${branch.name} yet.`}
      </p>
      <p className="text-soft leading-normal">
        {last?.status === "used_up"
          ? `You’ve used all ${last.sessions_total} sessions on ${last.package.name}. A new package starts today.`
          : last
            ? `Your ${last.package.name} ended on ${longDate(last.ends_on)}.`
            : elsewhere
              ? `Your ${elsewhere.branch.name} package doesn’t work here.`
              : "Buy one and start training today."}
      </p>
    </section>
  );
}

function HowItWorks() {
  const steps = [
    "Buy a package for your branch",
    "Show your QR at the front desk",
    "Join any class, any time",
  ];
  return (
    <section>
      <div className="flex items-center justify-between">
        <h2>How it works</h2>
        <Link to="/schedule" className="flex h-11 items-center text-[15px] text-soft">
          See schedule
        </Link>
      </div>
      <ol>
        {steps.map((text, i) => (
          <li key={text} className="flex h-[46px] items-center gap-5 border-line border-t">
            <span className="w-[18px] text-muted">{i + 1}</span>
            {text}
          </li>
        ))}
      </ol>
    </section>
  );
}

export function useClasses(branchId: number) {
  return useQuery({
    queryKey: ["classes", branchId],
    queryFn: () => api<GymClass[]>(`/branches/${branchId}/classes`),
    staleTime: 5 * 60_000,
  });
}

/** Kelas berikutnya hari ini, atau di hari buka berikutnya. */
function UpNext({ branchId }: { branchId: number }) {
  const { data = [] } = useClasses(branchId);
  const today = weekday();
  const now = timeNow();
  let day = today;
  let rows = data.filter((c) => c.weekday === today && hm(c.end_time) > now);
  for (let i = 1; rows.length === 0 && i <= 7; i++) {
    day = ((today - 1 + i) % 7) + 1;
    rows = data.filter((c) => c.weekday === day);
  }
  return (
    <section>
      <div className="flex items-center justify-between">
        <h2>
          Up next
          {day !== today && rows.length > 0 && (
            <span className="font-normal text-soft">, {DAYS[day - 1]}</span>
          )}
        </h2>
        <Link to="/schedule" className="flex h-11 items-center text-[15px] text-soft">
          See all
        </Link>
      </div>
      <ul>
        {rows.slice(0, 3).map((c) => (
          <li key={c.id} className="flex h-[46px] items-center gap-5 border-line border-t">
            <span className="w-[50px]">{hm(c.start_time)}</span>
            <span className="flex-1">{c.category === "kids" ? "Kids" : c.discipline}</span>
            {c.note && (
              <span className="text-[15px] text-muted first-letter:uppercase">{c.note}</span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

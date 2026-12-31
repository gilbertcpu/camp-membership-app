import type { ReactNode } from "react";
import { Link } from "react-router";
import type { Membership } from "../api";
import { clock, count, dayDate, longDate, number } from "../format";
import { useBranch, useLogout, useProfile, useUser } from "../hooks";
import { Avatar, Chevron, ErrorNote, Screen } from "../ui";
import { STATUS, usePayments } from "./Payments";

export function Profile() {
  const user = useUser();
  const logout = useLogout();
  const { branches, choose } = useBranch();
  const { data: profile, error } = useProfile();
  const { data: payments = [] } = usePayments();
  const active = profile?.memberships.filter((m) => m.status === "active") ?? [];
  const missing = branches.find((b) => !active.some((m) => m.branch.id === b.id));
  const [first, ...rest] = user.name.split(" ");
  return (
    <Screen nav className="gap-[22px] px-6 pt-9 pb-3">
      <div className="flex items-center justify-between gap-4">
        <div className="min-w-0">
          <h1 className="break-words text-[42px] leading-[1.04] tracking-[-0.035em]">
            {first}
            {rest.length > 0 && (
              <>
                <br />
                {rest.join(" ")}
              </>
            )}
            .
          </h1>
          <p className="mt-3 text-[17px] text-soft">
            {count(profile?.total_checkins ?? 0, "class", "classes")} attended
          </p>
        </div>
        <div className="flex shrink-0 flex-col items-center">
          <Avatar name={user.name} photo={user.photo_url} size={84} />
          <Link to="/account" className="flex h-11 items-center font-medium text-[15px]">
            Edit profile
          </Link>
        </div>
      </div>
      <ErrorNote error={error} />
      {active.map((m) => (
        <Numbers key={m.id} membership={m} />
      ))}
      <div className="grid grid-cols-2 gap-2.5">
        <Link to="/packages" className="pill pill-ink">
          {active.length > 0 ? "Renew" : "Buy package"}
        </Link>
        {active.length > 0 && missing ? (
          <Link to="/packages" onClick={() => choose(missing.id)} className="pill pill-line">
            Buy {missing.name}
          </Link>
        ) : (
          <Link to="/private" className="pill pill-line">
            Book private
          </Link>
        )}
      </div>
      {profile && profile.privates.length > 0 && (
        <List title="Upcoming private">
          {profile.privates.map((p) => (
            <Link key={p.id} to={`/private/${p.id}`} className={ROW}>
              <span>
                {p.discipline}, Coach {p.coach.name}
                <span className="mt-0.5 block text-muted text-sm">
                  {dayDate(p.starts_at)}, {clock(p.starts_at)}
                </span>
              </span>
              <span className="flex items-center gap-1.5">
                {p.status === "needs_new_time" ? "New time" : p.can_change ? "Change" : "View"}
                <Chevron />
              </span>
            </Link>
          ))}
        </List>
      )}
      {profile && profile.checkins.length > 0 && (
        <List title="Check-in">
          {profile.checkins.slice(0, 5).map((c) => (
            <div key={c.id} className={ROW}>
              <span>
                {dayDate(c.checked_in_at)}
                <span className="mt-0.5 block text-muted text-sm">
                  {c.name}, {c.branch.name}
                </span>
              </span>
              <span>{clock(c.checked_in_at)}</span>
            </div>
          ))}
        </List>
      )}
      {payments.length > 0 && (
        <List title="Payments" more="/payments">
          {payments.slice(0, 3).map((p) => (
            <Link
              key={p.id}
              to={p.status === "pending" ? `/pay/${p.id}` : `/payments/${p.id}`}
              className={ROW}
            >
              <span>
                {p.name}
                <span className="mt-0.5 block text-muted text-sm">
                  {longDate(p.created_at)}
                  {p.status !== "paid" && `, ${STATUS[p.status].text.toLowerCase()}`}
                </span>
              </span>
              <span className={p.status === "paid" ? "" : "text-muted"}>{number(p.amount)}</span>
            </Link>
          ))}
        </List>
      )}
      <div className="mt-auto flex justify-between text-soft underline underline-offset-4">
        <Link to="/branches" className="flex min-h-12 items-center">
          Branches and hours
        </Link>
        <button
          type="button"
          onClick={() => logout.mutate()}
          className="min-h-12 underline underline-offset-4"
        >
          Log out
        </button>
      </div>
    </Screen>
  );
}

const ROW = "flex min-h-[60px] items-center justify-between gap-3 border-line border-t py-1.5";

function List({ title, more, children }: { title: string; more?: string; children: ReactNode }) {
  return (
    <section>
      <div className="flex min-h-10 items-center justify-between">
        <h2>{title}</h2>
        {more && (
          <Link to={more} className="flex h-11 items-center text-[15px] text-soft">
            See all
          </Link>
        )}
      </div>
      {children}
    </section>
  );
}

function Numbers({ membership: m }: { membership: Membership }) {
  const [day, month] = longDate(m.ends_on).split(" ");
  const cells: [string | number | undefined, string][] = [
    [m.sessions_left, m.sessions_left === 1 ? "session left" : "sessions left"],
    [m.sessions_used, "used"],
    [day, `${month} expiry`],
  ];
  return (
    <section className="flex flex-col gap-[18px] rounded-3xl bg-yellow px-[22px] py-5">
      <div className="flex justify-between text-[17px]">
        <h2>{m.package.name}</h2>
        <span>{m.branch.name}</span>
      </div>
      <div className="flex items-end justify-between">
        {cells.map(([value, label]) => (
          <div key={label}>
            <div className="text-[54px] leading-[0.9] tracking-[-0.04em]">{value}</div>
            <div className="mt-2 text-[15px]">{label}</div>
          </div>
        ))}
      </div>
    </section>
  );
}

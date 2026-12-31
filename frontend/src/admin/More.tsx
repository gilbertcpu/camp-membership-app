import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { Link } from "react-router";
import { api, type BranchPackage, type Coach, type CoachPick, type PrivateSession } from "../api";
import { clock, contents, count, dayDate, number, today } from "../format";
import { useLogout, usePackages, useStaffBranch, useUser } from "../hooks";
import { BranchSwitch, Chevron, ErrorNote, PanelField, Rows, Screen, SmallHeader } from "../ui";

const ROW =
  "flex h-14 w-full items-center justify-between border-line text-[17px] not-first:border-t";

export function More() {
  const user = useUser();
  const { branch } = useStaffBranch();
  const logout = useLogout();
  return (
    <Screen tone="fog" className="gap-3 px-6 pt-7 pb-5">
      <SmallHeader to="/admin">More</SmallHeader>
      {user.role === "owner" && <BranchSwitch dark />}
      <div className="panel pr-4 pl-5">
        <Link to="/admin/private" className={ROW}>
          Private and coach days off
          <Chevron />
        </Link>
        <Link to="/admin/prices" className={ROW}>
          Prices at {branch.name}
          <Chevron />
        </Link>
      </div>
      <div className="panel px-5 py-[18px]">
        <Rows
          rows={[
            ["Signed in as", user.name],
            ["Role", user.role === "owner" ? "Owner" : `Admin, ${branch.name}`],
          ]}
        />
      </div>
      <button type="button" className="pill pill-text mt-auto" onClick={() => logout.mutate()}>
        Log out
      </button>
    </Screen>
  );
}

export function Prices() {
  const { branch } = useStaffBranch();
  const { data = [], error } = usePackages(branch.id);
  return (
    <Screen tone="fog" className="gap-3 px-6 pt-7 pb-5">
      <SmallHeader to="/admin/more">Prices, {branch.name}</SmallHeader>
      <p className="text-[15px] text-soft leading-[1.45]">
        A new price applies to the next purchase. Checkouts already started keep the old price.
      </p>
      <ErrorNote error={error} />
      <div className="panel px-5">
        {data.map((item) => (
          <PriceRow key={item.id} item={item} />
        ))}
      </div>
    </Screen>
  );
}

function PriceRow({ item }: { item: BranchPackage }) {
  const queryClient = useQueryClient();
  const [value, setValue] = useState(number(item.price));
  const price = Number(value.replace(/\D/g, ""));
  const save = useMutation({
    mutationFn: () =>
      api<BranchPackage>(`/admin/branch-packages/${item.id}`, { method: "PATCH", body: { price } }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["packages", item.branch_id] }),
  });
  const changed = price !== item.price;
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        if (changed && price > 0) save.mutate();
      }}
      className="border-line py-3 not-first:border-t"
    >
      <div className="flex items-center gap-3">
        <label htmlFor={`price-${item.id}`} className="min-w-0 flex-1">
          <span className="block text-[17px] leading-tight tracking-[-0.01em]">
            {item.package.name}
          </span>
          <span className="mt-0.5 block text-muted text-sm">{contents(item.package)}</span>
        </label>
        <input
          id={`price-${item.id}`}
          inputMode="numeric"
          value={value}
          onChange={(e) => {
            const digits = e.target.value.replace(/\D/g, "").slice(0, 10);
            setValue(digits && number(Number(digits)));
          }}
          className="h-11 w-28 rounded-xl bg-mist px-3 text-right text-[17px]"
        />
      </div>
      {changed && (
        <div className="mt-2 flex items-center justify-between gap-3">
          <span className="text-muted text-sm">Now {number(item.price)}</span>
          <button
            type="submit"
            disabled={price <= 0 || save.isPending}
            className="h-11 rounded-full bg-ink px-5 font-medium text-[15px] text-paper disabled:bg-line disabled:text-soft"
          >
            Save price
          </button>
        </div>
      )}
      <ErrorNote error={save.error} />
    </form>
  );
}

interface TimeOff {
  id: number;
  coach: CoachPick;
  first_day: string;
  last_day: string;
  sessions_to_move: number;
}
interface Agenda {
  session: PrivateSession;
  member_name: string;
  member_phone: string | null;
}

/** Sesi private yang akan datang, dan hari libur coach. */
export function PrivateAgenda() {
  const { branch } = useStaffBranch();
  const queryClient = useQueryClient();
  const agenda = useQuery({
    queryKey: ["agenda", branch.id],
    queryFn: () => api<Agenda[]>(`/admin/branches/${branch.id}/private`),
  });
  const off = useQuery({
    queryKey: ["time-off"],
    queryFn: () => api<TimeOff[]>("/admin/time-off"),
  });
  const coaches = useQuery({ queryKey: ["coaches"], queryFn: () => api<Coach[]>("/coaches") });
  const [coachId, setCoach] = useState<number>();
  const [first, setFirst] = useState(today);
  const [last, setLast] = useState(today);
  const refresh = () => {
    for (const name of ["agenda", "time-off"]) queryClient.invalidateQueries({ queryKey: [name] });
  };
  const add = useMutation({
    mutationFn: () =>
      api<TimeOff>("/admin/time-off", {
        method: "POST",
        body: { coach_id: coachId, first_day: first, last_day: last },
      }),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: number) => api<void>(`/admin/time-off/${id}`, { method: "DELETE" }),
    onSuccess: refresh,
  });
  const span = (t: TimeOff) =>
    t.first_day === t.last_day
      ? dayDate(t.first_day)
      : `${dayDate(t.first_day)} to ${dayDate(t.last_day)}`;
  function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (coachId) add.mutate();
  }
  return (
    <Screen tone="fog" className="gap-3 px-6 pt-7 pb-5">
      <SmallHeader to="/admin/more">Private, {branch.name}</SmallHeader>
      <ErrorNote error={agenda.error ?? off.error} />
      <h2>Coming up</h2>
      {agenda.data?.length === 0 && <p className="px-5 text-muted">No private sessions booked.</p>}
      {agenda.data && agenda.data.length > 0 && (
        <div className="panel px-5">
          {agenda.data.map(({ session: s, ...member }) => (
            <div
              key={s.id}
              className="flex min-h-[74px] items-center justify-between gap-3 border-line not-first:border-t"
            >
              <div className="min-w-0">
                <div className="truncate text-[17px]">{member.member_name}</div>
                <div className="mt-0.5 text-muted text-sm">
                  {s.discipline}, Coach {s.coach.name}, {count(s.people, "person", "people")}
                </div>
              </div>
              <div className="shrink-0 text-right">
                <div>{clock(s.starts_at)}</div>
                <div className="mt-0.5 text-muted text-sm">{dayDate(s.starts_at)}</div>
              </div>
            </div>
          ))}
        </div>
      )}

      <h2 className="mt-4">Coach day off</h2>
      <p className="text-[15px] text-soft leading-[1.45]">
        Applies at both branches. Members with a session on those days are asked to pick a new time
        with the same coach.
      </p>
      {off.data && off.data.length > 0 && (
        <div className="panel px-5">
          {off.data.map((t) => (
            <div
              key={t.id}
              className="flex min-h-[66px] items-center justify-between gap-3 border-line not-first:border-t"
            >
              <div>
                <div className="text-[17px]">Coach {t.coach.name}</div>
                <div className="mt-0.5 text-muted text-sm">{span(t)}</div>
              </div>
              <button
                type="button"
                aria-label={`Remove day off for Coach ${t.coach.name}`}
                disabled={remove.isPending}
                onClick={() => remove.mutate(t.id)}
                className="h-11 rounded-full border border-ink px-4 font-medium text-[15px]"
              >
                Remove
              </button>
            </div>
          ))}
        </div>
      )}
      <form onSubmit={onSubmit} className="flex flex-col gap-3">
        <div className="panel px-5 pt-1 pb-1.5">
          <div className="pt-3 pb-1.5">
            <label htmlFor="coach" className="text-[13px] text-muted">
              Coach
            </label>
            <select
              id="coach"
              value={coachId ?? ""}
              onChange={(e) => setCoach(Number(e.target.value) || undefined)}
              className="-ml-1 block h-9 w-full bg-transparent text-lg outline-none"
            >
              <option value="">Choose a coach</option>
              {coaches.data?.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
          <PanelField
            label="First day off"
            type="date"
            min={today()}
            value={first}
            onChange={(e) => {
              setFirst(e.target.value);
              if (e.target.value > last) setLast(e.target.value);
            }}
          />
          <PanelField
            label="Last day off"
            type="date"
            min={first}
            value={last}
            onChange={(e) => setLast(e.target.value)}
          />
        </div>
        <ErrorNote error={add.error ?? remove.error} />
        {add.data && (
          <p role="status" className="text-[15px]">
            Saved. {count(add.data.sessions_to_move, "session needs", "sessions need")} a new time,
            and those members have been told in the app.
          </p>
        )}
        <button
          type="submit"
          className="pill pill-ink"
          disabled={!coachId || !first || !last || add.isPending}
        >
          Save day off
        </button>
      </form>
    </Screen>
  );
}

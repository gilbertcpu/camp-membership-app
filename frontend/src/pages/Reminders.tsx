import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router";
import { api, type Notice, type Reminders as Settings, type User } from "../api";
import { clock, count, dayDate, daysUntil, shortDate } from "../format";
import { useBranch, useProfile, useUser } from "../hooks";
import { Back, ErrorNote, Screen } from "../ui";

const SWITCHES: [keyof Settings, string][] = [
  ["remind_package_7d", "7 days before package ends"],
  ["remind_package_1d", "1 day before package ends"],
  ["remind_private_1d", "1 day before a private session"],
  ["remind_private_2h", "2 hours before a private session"],
];

export function Reminders() {
  const { data: notices = [], error } = useQuery({
    queryKey: ["notices"],
    queryFn: () => api<Notice[]>("/me/notifications"),
  });
  return (
    <Screen className="gap-[18px] px-6 pt-5 pb-7">
      <Back to="/" />
      <h1 className="title-lg">Reminders.</h1>
      <Highlight />
      <ErrorNote error={error} />
      {notices.length > 0 && (
        <ul>
          {notices.slice(0, 10).map((n) => (
            <li key={n.id} className="border-line border-t py-[18px]">
              <div className="flex items-baseline justify-between gap-3">
                <span className="text-lg">{n.title}</span>
                <span className="shrink-0 text-muted text-sm">{shortDate(n.sent_at)}</span>
              </div>
              <p className="mt-1 text-[15px] text-muted leading-normal">{n.body}</p>
            </li>
          ))}
        </ul>
      )}
      <Switches />
    </Screen>
  );
}

/** Kartu kuning: hal yang paling dekat dan perlu diperhatikan. */
function Highlight() {
  const { data } = useProfile();
  const { choose } = useBranch();
  const card = "flex flex-col gap-[18px] rounded-3xl bg-yellow p-[22px]";
  const title = "text-[30px] leading-[1.1] tracking-[-0.03em]";
  const session = data?.privates[0];
  if (session && new Date(session.starts_at).getTime() - Date.now() < 86_400_000)
    return (
      <section className={card}>
        <h2 className={`font-normal ${title}`}>
          {session.status === "needs_new_time"
            ? "Pick a new time for your private."
            : `Private ${dayDate(session.starts_at)} at ${clock(session.starts_at)}.`}
        </h2>
        <p className="text-[15px]">
          Coach {session.coach.name}, {session.branch.name}.
          {session.can_change &&
            session.status === "booked" &&
            ` You can change the time until ${clock(session.change_until)}.`}
        </p>
        <Link to={`/private/${session.id}`} className="pill pill-ink">
          View session
        </Link>
      </section>
    );
  const ending = data?.memberships.find(
    (m) =>
      m.status === "active" &&
      daysUntil(m.ends_on) <= 7 &&
      !data.memberships.some(
        (next) =>
          next.status === "upcoming" &&
          next.branch.id === m.branch.id &&
          (next.package.category === "kids") === (m.package.category === "kids"),
      ),
  );
  if (!ending) return null;
  const days = daysUntil(ending.ends_on);
  return (
    <section className={card}>
      <h2 className={`font-normal ${title}`}>
        Your package ends
        <br />
        {days === 0 ? "today." : days === 1 ? "tomorrow." : `in ${days} days.`}
      </h2>
      <p className="text-[15px]">
        {ending.package.name}, {ending.branch.name}. {count(ending.sessions_left, "session")} left.
      </p>
      <Link to="/packages" onClick={() => choose(ending.branch.id)} className="pill pill-ink">
        Renew
      </Link>
    </section>
  );
}

function Switches() {
  const user = useUser();
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: (body: Settings) => api<User>("/me/reminders", { method: "PUT", body }),
    onSuccess: (next) => queryClient.setQueryData(["me"], next),
  });
  // Tampilkan pilihan baru langsung; kalau gagal disimpan, tombolnya kembali.
  const shown = save.isPending ? save.variables : user;
  return (
    <section className="flex flex-col">
      <h2 className="mb-2.5">Remind me</h2>
      {SWITCHES.map(([key, label]) => (
        <button
          key={key}
          type="button"
          role="switch"
          aria-checked={shown[key]}
          onClick={() => {
            const next = Object.fromEntries(
              SWITCHES.map(([k]) => [k, shown[k]]),
            ) as unknown as Settings;
            save.mutate({ ...next, [key]: !shown[key] });
          }}
          className="flex min-h-[54px] items-center justify-between border-line border-t text-left"
        >
          {label}
          <span
            className={`flex h-7 w-12 shrink-0 rounded-full p-[3px] ${shown[key] ? "justify-end bg-ink" : "bg-edge"}`}
          >
            <span className="size-[22px] rounded-full bg-white" />
          </span>
        </button>
      ))}
      <ErrorNote error={save.error} />
    </section>
  );
}

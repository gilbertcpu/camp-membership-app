import { useQuery } from "@tanstack/react-query";
import { type ReactNode, useState } from "react";
import { useLocation } from "react-router";
import { api, type PrivateDiscipline, type SlotDay } from "../api";
import { clock, dayDate, dayNumber, monthYear, rupiah } from "../format";
import { useBranch } from "../hooks";
import { Actions, Back, BranchSwitch, Choice, ErrorNote, Screen } from "../ui";
import { Checkout } from "./Checkout";

/** Pilihan tanggal dan jam. Dipakai juga saat memindahkan sesi. */
export function SlotPicker({
  days,
  day,
  onDay,
  value,
  onPick,
  solid,
}: {
  days: SlotDay[];
  day?: string;
  onDay: (day: string) => void;
  value?: string;
  onPick: (startsAt: string) => void;
  solid?: boolean;
}) {
  const current = days.find((d) => d.day === day) ?? days[0];
  return (
    <>
      <Group title="Date" extra={current && monthYear(current.day)}>
        <div className="grid grid-cols-5 gap-1.5">
          {days.map((d) => (
            <Choice
              key={d.day}
              solid={solid}
              on={d === current}
              onClick={() => onDay(d.day)}
              className="text-sm tracking-[-0.02em]"
            >
              {dayNumber(d.day)}
            </Choice>
          ))}
        </div>
      </Group>
      <Group title="Time">
        <div className="grid grid-cols-5 gap-1.5">
          {current?.slots.map((s) => (
            <Choice
              key={s.starts_at}
              solid={solid}
              on={s.starts_at === value}
              off={!s.free}
              onClick={() => onPick(s.starts_at)}
            >
              {clock(s.starts_at)}
            </Choice>
          ))}
        </div>
      </Group>
    </>
  );
}

function Group({
  title,
  extra,
  children,
}: {
  title: string;
  extra?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="flex flex-col gap-2">
      <div className="flex justify-between text-[15px] text-muted">
        <h2 className="font-normal text-[15px]">{title}</h2>
        <span>{extra}</span>
      </div>
      {children}
    </section>
  );
}

export function Private() {
  const { branch } = useBranch();
  const asked = (useLocation().state as { coach?: number } | null)?.coach;
  const [disciplineName, setDiscipline] = useState("Muay Thai");
  const [people, setPeople] = useState(1);
  const [coachId, setCoach] = useState(asked);
  const [day, setDay] = useState<string>();
  const [time, setTime] = useState<string>();
  const [step, setStep] = useState<"pick" | "checkout">("pick");

  const options = useQuery({
    queryKey: ["private-options", branch.id],
    queryFn: () => api<PrivateDiscipline[]>(`/branches/${branch.id}/private`),
    staleTime: 60_000,
  });
  const all = options.data ?? [];
  const discipline =
    all.find(
      (d) => d.name === disciplineName && (!asked || d.coaches.some((c) => c.id === coachId)),
    ) ??
    all.find((d) => d.coaches.some((c) => c.id === coachId)) ??
    all[0];
  const coach = discipline?.coaches.find((c) => c.id === coachId) ?? discipline?.coaches[0];
  const price = discipline?.prices.find((p) => p.people === people) ?? discipline?.prices[0];

  const slots = useQuery({
    queryKey: ["slots", branch.id, coach?.id],
    queryFn: () => api<SlotDay[]>(`/branches/${branch.id}/coaches/${coach?.id}/slots`),
    enabled: coach !== undefined,
    staleTime: 0,
  });
  const days = slots.data ?? [];
  const currentDay = days.find((d) => d.day === day) ?? days[0];
  const free = currentDay?.slots.filter((s) => s.free) ?? [];
  // Pilihan lama tetap dipakai kalau masih kosong; kalau tidak, jam kosong pertama.
  const slot =
    free.find((s) => s.starts_at === time) ??
    free.find((s) => time && clock(s.starts_at) === clock(time)) ??
    free[0];

  if (step === "checkout" && discipline && coach && price && slot)
    return (
      <Checkout
        cardLabel="Session"
        cardText={`${dayDate(slot.starts_at)}, ${clock(slot.starts_at)}, ${branch.name}`}
        onCard={() => setStep("pick")}
        onBack={() => setStep("pick")}
        rows={[
          ["Private", discipline.name],
          ["Coach", coach.name],
          ["People", price.people],
          ["Length", "60 minutes"],
        ]}
        total={price.price}
        note="No refunds. You can change the time for free until 1 hour before the session."
        order={{
          branch_package_id: price.branch_package_id,
          private: {
            coach_id: coach.id,
            discipline_id: discipline.id,
            starts_at: slot.starts_at,
          },
        }}
      />
    );

  return (
    <Screen className="gap-[18px] px-6 pt-5 pb-7">
      <Back to="/" />
      <h1 className="title-lg">Private training.</h1>
      <BranchSwitch />
      <ErrorNote error={options.error ?? slots.error} />
      <Group title="Discipline">
        <div className={`grid gap-1.5 ${all.length > 3 ? "grid-cols-4" : "grid-cols-3"}`}>
          {all.map((d) => (
            <Choice key={d.id} on={d === discipline} onClick={() => setDiscipline(d.name)}>
              {d.name}
            </Choice>
          ))}
        </div>
      </Group>
      <Group title="People">
        <div className="grid grid-cols-4 gap-1.5">
          {discipline?.prices.map((p) => (
            <Choice key={p.people} on={p === price} onClick={() => setPeople(p.people)}>
              {p.people}
            </Choice>
          ))}
        </div>
      </Group>
      <Group title="Coach">
        <div className="grid grid-cols-3 gap-1.5">
          {discipline?.coaches.map((c) => (
            <Choice key={c.id} on={c === coach} onClick={() => setCoach(c.id)}>
              {c.name}
            </Choice>
          ))}
        </div>
      </Group>
      <SlotPicker
        days={days}
        day={currentDay?.day}
        onDay={setDay}
        value={slot?.starts_at}
        onPick={setTime}
      />
      <p className="text-[15px] text-muted leading-normal">
        One 60-minute session. Crossed-out times are taken.
      </p>
      <Actions>
        <button
          type="button"
          className="pill pill-ink"
          disabled={!slot || !price}
          onClick={() => {
            setDay(currentDay?.day);
            setTime(slot?.starts_at);
            setStep("checkout");
          }}
        >
          {slots.data && !slot
            ? "No free times on this day"
            : `Continue${price ? `, ${rupiah(price.price)}` : ""}`}
        </button>
      </Actions>
    </Screen>
  );
}

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router";
import { api, type PrivateSession, type SlotDay } from "../api";
import { Stamp } from "../art";
import { clock, dayDate, rupiah } from "../format";
import { Actions, Back, ErrorNote, Rows, Screen, SmallHeader } from "../ui";
import { SlotPicker } from "./Private";

const when = (iso: string) => `${dayDate(iso)}, ${clock(iso)}`;

export function PrivateManage() {
  const { id } = useParams();
  const queryClient = useQueryClient();
  const key = ["private", id];
  const { data: session, error } = useQuery({
    queryKey: key,
    queryFn: () => api<PrivateSession>(`/private/${id}`),
    refetchInterval: 60_000, // batas 1 jam bisa lewat selagi layar terbuka
  });
  const [step, setStep] = useState<"detail" | "change" | "moved" | "cancel" | "cancelled">(
    "detail",
  );
  const [before, setBefore] = useState("");
  const done = (next: PrivateSession) => {
    queryClient.setQueryData(key, next);
    for (const name of ["profile", "slots", "notices"])
      queryClient.invalidateQueries({ queryKey: [name] });
  };
  const cancel = useMutation({
    mutationFn: () => api<PrivateSession>(`/private/${id}/cancel`, { method: "POST" }),
    onSuccess: (next) => {
      done(next);
      setStep("cancelled");
    },
  });

  if (error)
    return (
      <Screen tone="fog" className="gap-3 px-6 py-7">
        <SmallHeader to="/profile">Your private</SmallHeader>
        <ErrorNote error={error} />
      </Screen>
    );
  if (!session) return null;
  const coach = `Coach ${session.coach.name}`;

  if (step === "change")
    return (
      <ChangeTime
        session={session}
        onBack={() => setStep("detail")}
        onMoved={(next, old) => {
          setBefore(old);
          done(next);
          setStep("moved");
        }}
      />
    );
  if (step === "moved")
    return (
      <Screen tone="yellow" className="gap-3 px-6 pt-21 pb-7">
        <Stamp mark="ok" />
        <h1 className="mt-5 text-[54px] leading-[1.02] tracking-[-0.045em]">Moved.</h1>
        <p className="mt-2 text-lg leading-normal">
          See you {dayDate(session.starts_at)} at {clock(session.starts_at)} with {coach}.
        </p>
        <div className="mt-4">
          <Rows
            tone="yellow"
            rows={[
              ["Before", <s key="s">{when(before)}</s>],
              ["Now", when(session.starts_at)],
              ["Change or cancel until", clock(session.change_until)],
            ]}
          />
        </div>
        <Actions>
          <button type="button" className="pill pill-ink" onClick={() => setStep("detail")}>
            Done
          </button>
        </Actions>
      </Screen>
    );
  if (step === "cancel")
    return (
      <Screen tone="ink" className="gap-3 px-6 pt-7 pb-5">
        <Back onClick={() => setStep("detail")} round="dark" />
        <h1 className="mt-11 text-[48px] leading-[1.02] tracking-[-0.045em]">
          Cancel without a refund?
        </h1>
        <p className="mt-2 text-lg text-pale leading-normal">
          Your {rupiah(session.paid)} won’t be returned. You can move the session to another time
          for free instead.
        </p>
        <ErrorNote error={cancel.error} dark />
        <Actions tight>
          <button type="button" className="pill pill-yellow" onClick={() => setStep("change")}>
            Change time instead
          </button>
          <button
            type="button"
            className="pill pill-text"
            disabled={cancel.isPending}
            onClick={() => cancel.mutate()}
          >
            Cancel, no refund
          </button>
        </Actions>
      </Screen>
    );
  if (session.status === "cancelled")
    return (
      <Screen tone="fog" className="gap-3 px-6 pt-21 pb-5">
        <Stamp mark="no" />
        <h1 className="mt-5 text-[54px] leading-[1.02] tracking-[-0.045em]">
          Session
          <br />
          cancelled.
        </h1>
        <p className="mt-2 text-lg text-soft leading-normal">
          {when(session.starts_at)} with {coach} is off. Your {rupiah(session.paid)} was not
          refunded.
        </p>
        <Actions tight>
          <Link to="/private" className="pill pill-ink">
            Book another private
          </Link>
          <Link to="/" className="pill pill-text">
            Home
          </Link>
        </Actions>
      </Screen>
    );

  const absent = session.status === "needs_new_time";
  const minutes = Math.round((new Date(session.starts_at).getTime() - Date.now()) / 60_000);
  return (
    <Screen tone="fog" className="gap-3 px-6 pt-7 pb-5">
      <SmallHeader to="/profile">Your private</SmallHeader>
      {absent && (
        <div className="rounded-[18px] bg-yellow p-5">
          <p className="text-[26px] leading-[1.12] tracking-[-0.03em]">
            {coach} can’t make this session.
          </p>
          <p className="mt-2 leading-normal">
            Pick another time with the same coach. It’s free, and your payment stays valid.
          </p>
        </div>
      )}
      <div className={`panel p-5 ${absent ? "text-muted line-through" : ""}`}>
        <div className="text-[32px] leading-[1.05] tracking-[-0.035em]">
          {dayDate(session.starts_at)}
        </div>
        <div className="mt-1.5 text-lg text-soft">{clock(session.starts_at)}, 60 minutes</div>
      </div>
      {!absent && (
        <div className="panel px-5 py-[18px]">
          <Rows
            rows={[
              ["Discipline", session.discipline],
              ["Coach", session.coach.name],
              ["Branch", session.branch.code],
              ["People", session.people],
              ["Paid", rupiah(session.paid)],
            ]}
          />
        </div>
      )}
      {!absent && session.can_change && (
        <p className="px-5 pt-1 text-[15px] text-soft leading-normal">
          You can change or cancel until {clock(session.change_until)}, 1 hour before. No refunds.
        </p>
      )}
      {!session.can_change && (
        <div className="rounded-[18px] bg-yellow px-5 py-[18px]">
          <p className="font-medium text-lg tracking-[-0.01em]">
            {minutes > 0 ? `Starts in ${minutes} minutes` : "In progress or finished"}
          </p>
          <p className="mt-1 text-[15px] leading-normal">
            It’s too late to change or cancel. Both close 1 hour before the session.
          </p>
        </div>
      )}
      <Actions tight>
        {session.can_change ? (
          <button type="button" className="pill pill-ink" onClick={() => setStep("change")}>
            {absent ? "Pick a new time" : "Change time"}
          </button>
        ) : (
          <Link to="/" className="pill pill-ink">
            Home
          </Link>
        )}
        {session.can_change && !absent && (
          <button type="button" className="pill pill-text" onClick={() => setStep("cancel")}>
            Cancel session
          </button>
        )}
      </Actions>
    </Screen>
  );
}

function ChangeTime({
  session,
  onBack,
  onMoved,
}: {
  session: PrivateSession;
  onBack: () => void;
  onMoved: (next: PrivateSession, before: string) => void;
}) {
  const [day, setDay] = useState<string>();
  const [time, setTime] = useState<string>();
  const slots = useQuery({
    queryKey: ["slots", "move", session.id],
    queryFn: () => api<SlotDay[]>(`/private/${session.id}/slots`),
    staleTime: 0,
  });
  const move = useMutation({
    mutationFn: (starts_at: string) =>
      api<{ session: PrivateSession; before: string }>(`/private/${session.id}/move`, {
        method: "POST",
        body: { starts_at },
      }),
    onSuccess: (result) => onMoved(result.session, result.before),
    onError: () => {
      setTime(undefined);
      slots.refetch();
    },
  });
  const same = (a: string, b: string) => new Date(a).getTime() === new Date(b).getTime();
  const booked = session.status === "booked";
  const days = slots.data ?? [];
  const current = time ?? (booked ? session.starts_at : undefined);
  const chosen = days.flatMap((d) => d.slots).find((s) => current && same(s.starts_at, current));
  const picked = time && !(booked && same(time, session.starts_at)) ? time : undefined;
  return (
    <Screen tone="fog" className="gap-3 px-6 py-7">
      <SmallHeader onBack={onBack}>Pick a new time</SmallHeader>
      <div className="panel px-5 py-3.5">
        <div className="text-[13px] text-muted">{booked ? "Booked now" : "Was booked for"}</div>
        <div className="mt-0.5 text-[17px] tracking-[-0.01em]">
          {when(session.starts_at)}, Coach {session.coach.name}
        </div>
      </div>
      <div className="mt-3.5 flex flex-col gap-5">
        <SlotPicker
          solid
          days={days}
          day={day ?? days.find((d) => chosen && d.slots.includes(chosen))?.day}
          onDay={setDay}
          value={chosen?.starts_at}
          onPick={setTime}
        />
      </div>
      <p className="pt-2 text-[15px] text-soft leading-normal">
        Same coach, no extra charge. Crossed-out times are taken.
      </p>
      <ErrorNote error={slots.error ?? move.error} />
      <Actions>
        <button
          type="button"
          className="pill pill-ink"
          disabled={!picked || move.isPending}
          onClick={() => picked && move.mutate(picked)}
        >
          {picked ? `Move to ${when(picked)}` : "Pick a new time"}
        </button>
      </Actions>
    </Screen>
  );
}

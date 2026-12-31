import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router";
import { type Announcement, api } from "../api";
import { Stamp } from "../art";
import { clock, dayDate } from "../format";
import { useBranch, useStaffBranch, useUser } from "../hooks";
import { Actions, ErrorNote, PanelField, Screen, Segments, SmallHeader } from "../ui";

type Span = "day" | "week" | "month";
const SPANS: { value: Span; label: string }[] = [
  { value: "day", label: "1 day" },
  { value: "week", label: "1 week" },
  { value: "month", label: "1 month" },
];
const EVERYONE = 0;

export function Announce() {
  const user = useUser();
  const { branches } = useBranch();
  const { branch } = useStaffBranch();
  const queryClient = useQueryClient();
  const owner = user.role === "owner";
  const [title, setTitle] = useState("");
  const [message, setMessage] = useState("");
  const [audience, setAudience] = useState(owner ? EVERYONE : branch.id);
  const [span, setSpan] = useState<Span>("week");
  const [live, setLive] = useState<Announcement | null>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["live-announcements"] });

  const current = useQuery({
    queryKey: ["live-announcements"],
    queryFn: () => api<Announcement[]>("/admin/announcements"),
  });
  const send = useMutation({
    mutationFn: () =>
      api<Announcement>("/admin/announcements", {
        method: "POST",
        body: { title, message, branch_id: audience || null, show_for: span },
      }),
    onSuccess: (row) => {
      setLive(row);
      setTitle("");
      setMessage("");
      refresh();
    },
  });
  const stop = useMutation({
    mutationFn: (id: number) => api<void>(`/admin/announcements/${id}/stop`, { method: "POST" }),
    onSuccess: () => {
      setLive(null);
      refresh();
    },
  });
  const who = (id: number | null) =>
    id ? `${branches.find((b) => b.id === id)?.name} members` : "All members";

  if (live)
    return (
      <Screen tone="yellow" className="gap-3 px-6 pt-21 pb-5">
        <Stamp mark="ok" />
        <h1 className="mt-5 text-[54px] leading-[1.02] tracking-[-0.045em]">It’s live.</h1>
        <p className="mt-2 text-lg leading-[1.45]">
          {who(live.branch_id)} see it for {SPANS.find((s) => s.value === span)?.label} when they
          open the app.
        </p>
        <ErrorNote error={stop.error} />
        <Actions tight>
          <Link to="/admin" className="pill pill-ink">
            Back to scan
          </Link>
          <button
            type="button"
            className="pill pill-text"
            disabled={stop.isPending}
            onClick={() => stop.mutate(live.id)}
          >
            Stop showing it
          </button>
        </Actions>
      </Screen>
    );

  return (
    <Screen tone="fog" className="gap-3 px-6 py-7">
      <SmallHeader to="/admin">New announcement</SmallHeader>
      <form
        className="flex flex-1 flex-col gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          send.mutate();
        }}
      >
        <div className="panel px-5 pt-1 pb-1.5">
          <PanelField
            label="Title"
            autoComplete="off"
            maxLength={120}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
          />
          <div className="border-line border-t pt-3 pb-1.5">
            <label htmlFor="message" className="text-[13px] text-muted">
              Message
            </label>
            <textarea
              id="message"
              rows={4}
              maxLength={2000}
              value={message}
              onChange={(e) => setMessage(e.target.value)}
              className="mt-1.5 block w-full resize-none bg-transparent text-[17px] leading-[1.45] outline-none"
            />
          </div>
        </div>
        {owner && (
          <>
            <div className="mt-2.5 text-[15px] text-muted">Who sees it</div>
            <Segments
              label="Who sees it"
              dark
              options={[
                { value: EVERYONE, label: "Everyone" },
                ...branches.map((b) => ({ value: b.id, label: b.name })),
              ]}
              value={audience}
              onChange={setAudience}
            />
          </>
        )}
        <div className="mt-2.5 text-[15px] text-muted">Show it for</div>
        <Segments label="Show it for" dark options={SPANS} value={span} onChange={setSpan} />
        <p className="mt-1.5 text-[15px] text-soft leading-[1.45]">
          {owner ? "Members see" : `${branch.name} members see`} it as a pop-up each time they open
          the app.
        </p>
        {current.data && current.data.length > 0 && (
          <div className="panel px-5">
            {current.data.map((a) => (
              <div
                key={a.id}
                className="flex min-h-[72px] items-center gap-3 border-line py-2 not-first:border-t"
              >
                <div className="min-w-0 flex-1">
                  <div className="truncate text-[17px]">{a.title}</div>
                  <div className="mt-0.5 text-muted text-sm">
                    {who(a.branch_id)}, until {dayDate(a.ends_at)}, {clock(a.ends_at)}
                  </div>
                </div>
                <button
                  type="button"
                  aria-label={`Stop showing ${a.title}`}
                  className="h-11 shrink-0 rounded-full border border-ink px-4 font-medium text-[15px]"
                  disabled={stop.isPending}
                  onClick={() => stop.mutate(a.id)}
                >
                  Stop
                </button>
              </div>
            ))}
          </div>
        )}
        <ErrorNote error={send.error ?? stop.error ?? current.error} />
        <Actions>
          <button
            type="submit"
            className="pill pill-ink"
            disabled={!title.trim() || !message.trim() || send.isPending}
          >
            Show to members
          </button>
        </Actions>
      </form>
    </Screen>
  );
}

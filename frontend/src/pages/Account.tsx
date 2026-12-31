import { useMutation, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useRef, useState } from "react";
import { api, type User } from "../api";
import { clock, count, dayDate } from "../format";
import { useProfile, useUser } from "../hooks";
import {
  Actions,
  Avatar,
  Back,
  Chevron,
  ErrorNote,
  PanelField,
  Rows,
  Screen,
  SmallHeader,
} from "../ui";
import { BAD_EMAIL, BAD_PHONE, EMAIL, PHONE } from "./Auth";

export function Account() {
  const [step, setStep] = useState<"form" | "password" | "delete">("form");
  const back = () => setStep("form");
  if (step === "password") return <ChangePassword onBack={back} />;
  if (step === "delete") return <DeleteAccount onBack={back} />;
  return <EditProfile onPassword={() => setStep("password")} onDelete={() => setStep("delete")} />;
}

function EditProfile({ onPassword, onDelete }: { onPassword: () => void; onDelete: () => void }) {
  const user = useUser();
  const queryClient = useQueryClient();
  const [data, setData] = useState({ name: user.name, phone: user.phone ?? "", email: user.email });
  const save = useMutation({
    mutationFn: () =>
      api<{ user: User; email_sent_to: string | null }>("/me", { method: "PUT", body: data }),
    onSuccess: (result) => {
      queryClient.setQueryData(["me"], result.user);
      setData({ ...data, email: result.user.email });
    },
  });
  const changed =
    data.name !== user.name || data.phone !== (user.phone ?? "") || data.email !== user.email;
  const problem = !data.name.trim()
    ? "Enter your name."
    : !PHONE.test(data.phone.trim())
      ? BAD_PHONE
      : !EMAIL.test(data.email.trim())
        ? BAD_EMAIL
        : null;
  const set = (key: keyof typeof data) => (e: { target: { value: string } }) => {
    save.reset();
    setData({ ...data, [key]: e.target.value });
  };
  function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (changed && !problem) save.mutate();
  }
  const row =
    "flex h-14 w-full items-center justify-between border-line text-[17px] not-first:border-t";
  return (
    <Screen tone="fog" className="gap-3 px-6 py-7">
      <SmallHeader to="/profile">Edit profile</SmallHeader>
      <PhotoPicker user={user} />
      <form onSubmit={onSubmit} noValidate className="mt-1.5 flex flex-1 flex-col gap-3">
        <div className="panel px-5 pt-1 pb-1.5">
          <PanelField
            label="Full name"
            autoComplete="name"
            value={data.name}
            onChange={set("name")}
          />
          <PanelField
            label="Phone number"
            type="tel"
            autoComplete="tel"
            value={data.phone}
            onChange={set("phone")}
          />
          <PanelField
            label="Email"
            type="email"
            autoComplete="email"
            value={data.email}
            onChange={set("email")}
          />
        </div>
        <div className="px-5 text-[15px] text-soft leading-snug">
          {problem && changed && <p className="text-danger">{problem}</p>}
          {!problem && data.email !== user.email && (
            <p>We’ll email you a link to confirm the new address.</p>
          )}
          {save.data?.email_sent_to && (
            <p role="status">
              Open the link we sent to {save.data.email_sent_to} to finish changing your email.
            </p>
          )}
          <ErrorNote error={save.error} />
        </div>
        <div className="panel pr-4 pl-5">
          <button type="button" className={row} onClick={onPassword}>
            {user.has_password ? "Change password" : "Set a password"}
            <Chevron />
          </button>
          <button type="button" className={`${row} text-danger`} onClick={onDelete}>
            Delete account
            <Chevron />
          </button>
        </div>
        <Actions>
          <button
            type="submit"
            className="pill pill-ink"
            disabled={!changed || !!problem || save.isPending}
          >
            {save.isSuccess && !changed ? "Saved" : "Save changes"}
          </button>
        </Actions>
      </form>
    </Screen>
  );
}

const PHOTO_SIZE = 256;

/** Potong tengah dan perkecil di HP, supaya yang dikirim hanya sekitar 20 KB. */
async function shrink(file: File): Promise<string> {
  const image = await createImageBitmap(file);
  const side = Math.min(image.width, image.height);
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = PHOTO_SIZE;
  canvas
    .getContext("2d")
    ?.drawImage(
      image,
      (image.width - side) / 2,
      (image.height - side) / 2,
      side,
      side,
      0,
      0,
      PHOTO_SIZE,
      PHOTO_SIZE,
    );
  return canvas.toDataURL("image/jpeg", 0.82);
}

function PhotoPicker({ user }: { user: User }) {
  const queryClient = useQueryClient();
  const input = useRef<HTMLInputElement>(null);
  const save = useMutation({
    mutationFn: async (file: File) => {
      const photo = await shrink(file).catch(() => {
        throw new Error("That photo can’t be opened. Try another one.");
      });
      return api<User>("/me/photo", { method: "PUT", body: { photo } });
    },
    onSuccess: (next) => queryClient.setQueryData(["me"], next),
  });
  return (
    <div>
      <div className="flex items-center gap-[18px]">
        <Avatar name={user.name} photo={user.photo_url} size={84} />
        <button
          type="button"
          disabled={save.isPending}
          onClick={() => input.current?.click()}
          className="h-11 rounded-full border border-ink px-5 font-medium text-[15px]"
        >
          {save.isPending ? "Saving" : "Change photo"}
        </button>
        <input
          ref={input}
          type="file"
          accept="image/*"
          hidden
          onChange={(event) => {
            const file = event.target.files?.[0];
            if (file) save.mutate(file);
            event.target.value = "";
          }}
        />
      </div>
      <ErrorNote error={save.error} />
    </div>
  );
}

function ChangePassword({ onBack }: { onBack: () => void }) {
  const user = useUser();
  const queryClient = useQueryClient();
  const [hadPassword] = useState(user.has_password);
  const [current, setCurrent] = useState("");
  const [password, setPassword] = useState("");
  const [checked, setChecked] = useState(false);
  const save = useMutation({
    mutationFn: () =>
      api<User>("/me/password", {
        method: "PUT",
        body: { current: hadPassword ? current : null, password },
      }),
    onSuccess: (next) => {
      queryClient.setQueryData(["me"], next);
      setCurrent("");
      setPassword("");
      setChecked(false);
    },
  });
  const problem =
    hadPassword && !current
      ? "Enter your current password."
      : password.length < 8
        ? "The new password needs at least 8 characters."
        : null;
  return (
    <Screen tone="fog" className="gap-3 px-6 py-7">
      <SmallHeader onBack={onBack}>
        {hadPassword ? "Change password" : "Set a password"}
      </SmallHeader>
      <form
        noValidate
        className="flex flex-1 flex-col gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          setChecked(true);
          if (!problem) save.mutate();
        }}
      >
        <div className="panel px-5 pt-1 pb-1.5">
          {hadPassword && (
            <PanelField
              label="Current password"
              type="password"
              autoComplete="current-password"
              value={current}
              onChange={(e) => setCurrent(e.target.value)}
            />
          )}
          <PanelField
            label="New password"
            type="password"
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <div className="px-5 text-[15px] leading-snug">
          {checked && problem ? (
            <p className="text-danger">{problem}</p>
          ) : (
            <p className="text-soft">At least 8 characters. Your other devices are logged out.</p>
          )}
          <ErrorNote error={save.error} />
        </div>
        <Actions>
          <button type="submit" className="pill pill-ink" disabled={save.isPending}>
            {save.isSuccess && !password
              ? "Password saved"
              : hadPassword
                ? "Change password"
                : "Set password"}
          </button>
        </Actions>
      </form>
    </Screen>
  );
}

function DeleteAccount({ onBack }: { onBack: () => void }) {
  const queryClient = useQueryClient();
  const { data } = useProfile();
  const remove = useMutation({
    mutationFn: () => api<void>("/me", { method: "DELETE" }),
    onSuccess: () => {
      queryClient.clear();
      window.location.assign("/welcome");
    },
  });
  const live = data?.memberships.filter((m) => m.status === "active" || m.status === "upcoming");
  return (
    <Screen tone="ink" className="gap-3 px-6 pt-7 pb-5">
      <Back onClick={onBack} round="dark" />
      <h1 className="mt-11 text-[48px] leading-[1.02] tracking-[-0.045em]">Delete your account?</h1>
      <p className="mt-2 text-lg text-pale leading-normal">
        You’ll lose these right away. There are no refunds, and it can’t be undone.
      </p>
      <div className="mt-3">
        <Rows
          tone="ink"
          rows={[
            ...((live ?? []).map((m) => [
              `${m.package.name}, ${m.branch.name}`,
              count(m.sessions_left, "session"),
            ]) as [string, string][]),
            ...((data?.privates ?? []).map((p) => [
              `Private with Coach ${p.coach.name}, ${clock(p.starts_at)}`,
              dayDate(p.starts_at),
            ]) as [string, string][]),
            ["Receipts and check-ins", "All"],
          ]}
        />
      </div>
      <ErrorNote error={remove.error} dark />
      <Actions tight>
        <button type="button" className="pill pill-yellow" onClick={onBack}>
          Keep my account
        </button>
        <button
          type="button"
          className="pill pill-text"
          disabled={remove.isPending}
          onClick={() => remove.mutate()}
        >
          Delete account
        </button>
      </Actions>
    </Screen>
  );
}

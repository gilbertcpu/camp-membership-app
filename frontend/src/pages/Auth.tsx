import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useEffect, useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router";
import { api, type User } from "../api";
import { GoogleLogo } from "../art";
import { useConfig, useMe } from "../hooks";
import { Actions, Back, ErrorNote, Field, Screen } from "../ui";

export const PHONE = /^\+?[0-9 -]{8,20}$/;
export const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
export const BAD_PHONE = "That phone number doesn’t look right.";
export const BAD_EMAIL = "That email doesn’t look right.";

function GoogleButton() {
  if (!useConfig()?.google) return null;
  return (
    <>
      <div className="flex items-center gap-3.5 text-[15px] text-muted before:h-px before:flex-1 before:bg-line after:h-px after:flex-1 after:bg-line">
        or
      </div>
      <a
        href="/api/auth/google/start"
        className="pill gap-2.5 border border-[#747775] bg-white text-[#1f1f1f]"
      >
        <GoogleLogo />
        Continue with Google
      </a>
    </>
  );
}

/** Setelah berhasil masuk, semua data lama di memori dibuang. */
function useSignedIn() {
  const queryClient = useQueryClient();
  return (user: User) => {
    queryClient.removeQueries({
      predicate: (q) => !["me", "branches", "config"].includes(`${q.queryKey[0]}`),
    });
    queryClient.setQueryData(["me"], user);
  };
}

export function Login() {
  const [params] = useSearchParams();
  const signedIn = useSignedIn();
  const [step, setStep] = useState<"login" | "forgot" | "sent">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const login = useMutation({
    mutationFn: () => api<User>("/auth/login", { method: "POST", body: { email, password } }),
    onSuccess: signedIn,
  });
  const forgot = useMutation({
    mutationFn: () => api<void>("/auth/forgot-password", { method: "POST", body: { email } }),
    onSuccess: () => setStep("sent"),
  });

  if (step === "sent")
    return (
      <Screen tone="yellow">
        <h1 className="title-lg mt-16">Check your email.</h1>
        <p className="text-[17px] leading-normal">
          If {email} has an account, the link is on its way. Check your spam folder too.
        </p>
        <Actions>
          <button type="button" className="pill pill-ink" onClick={() => setStep("login")}>
            Back to log in
          </button>
        </Actions>
      </Screen>
    );

  const emailField = (
    <Field
      label="Email"
      type="email"
      autoComplete="email"
      required
      value={email}
      onChange={(e) => setEmail(e.target.value)}
    />
  );
  if (step === "forgot")
    return (
      <Screen>
        <Back onClick={() => setStep("login")} />
        <h1 className="title-lg">Forgot password.</h1>
        <p className="text-[17px] text-soft leading-normal">
          Enter your account email. We’ll send a link to set a new password.
        </p>
        <form
          className="mt-3.5 flex flex-1 flex-col gap-5"
          onSubmit={(event) => {
            event.preventDefault();
            forgot.mutate();
          }}
        >
          {emailField}
          <ErrorNote error={forgot.error} />
          <Actions>
            <button type="submit" className="pill pill-ink" disabled={forgot.isPending}>
              Send link
            </button>
          </Actions>
        </form>
      </Screen>
    );

  return (
    <Screen>
      <Back to="/welcome" />
      <h1 className="title-lg">Log in.</h1>
      <form
        className="mt-5 flex flex-1 flex-col gap-5"
        onSubmit={(event) => {
          event.preventDefault();
          login.mutate();
        }}
      >
        {emailField}
        <Field
          label="Password"
          type="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <button
          type="button"
          onClick={() => setStep("forgot")}
          className="min-h-11 self-start text-soft underline underline-offset-4"
        >
          Forgot password?
        </button>
        <ErrorNote
          error={
            login.error ??
            (params.get("google") === "failed"
              ? new Error("Google login didn’t work. Try again, or use your email.")
              : null)
          }
        />
        <Actions>
          <button type="submit" className="pill pill-ink" disabled={login.isPending}>
            Log in
          </button>
          <GoogleButton />
          <p className="flex items-center justify-center gap-1.5 text-soft">
            No account yet?
            <Link to="/signup" className="flex min-h-11 items-center font-medium text-ink">
              Sign up
            </Link>
          </p>
        </Actions>
      </form>
    </Screen>
  );
}

export function Signup() {
  const [params] = useSearchParams();
  const { data: me } = useMe();
  const [created, setCreated] = useState(false);
  if (created)
    return (
      <Screen tone="yellow">
        <h1 className="mt-16 text-[52px] leading-[1.04] tracking-[-0.035em]">
          You’re
          <br />
          all set.
        </h1>
        <p className="text-[17px] leading-normal">Choose a package to start training.</p>
        <Actions>
          <Link to="/packages" className="pill pill-ink">
            Choose package
          </Link>
          <Link to="/" className="pill pill-line">
            Go to home
          </Link>
        </Actions>
      </Screen>
    );
  if (me) return <Navigate to="/" replace />;
  const onDone = () => setCreated(true);
  return params.get("google") ? <FinishGoogle onDone={onDone} /> : <SignupForm onDone={onDone} />;
}

function SignupForm({ onDone }: { onDone: () => void }) {
  const signedIn = useSignedIn();
  const [data, setData] = useState({ name: "", phone: "", email: "", password: "" });
  const [checked, setChecked] = useState(false);
  const register = useMutation({
    mutationFn: () => api<User>("/auth/register", { method: "POST", body: data }),
    onSuccess: (user) => {
      onDone();
      signedIn(user);
    },
  });
  const problems = {
    name: data.name.trim() ? null : "Enter your name.",
    phone: PHONE.test(data.phone.trim()) ? null : BAD_PHONE,
    email: EMAIL.test(data.email.trim()) ? null : BAD_EMAIL,
    password: data.password.length >= 8 ? null : "At least 8 characters",
  };
  const field = (key: keyof typeof data) => ({
    value: data[key],
    error: checked ? problems[key] : null,
    onChange: (e: { target: { value: string } }) => setData({ ...data, [key]: e.target.value }),
  });
  function onSubmit(event: FormEvent) {
    event.preventDefault();
    setChecked(true);
    if (Object.values(problems).every((p) => p === null)) register.mutate();
  }
  return (
    <Screen>
      <Back to="/welcome" />
      <h1 className="title-lg">Create account.</h1>
      <form noValidate onSubmit={onSubmit} className="mt-1 flex flex-1 flex-col gap-5">
        <Field label="Full name" type="text" autoComplete="name" {...field("name")} />
        <Field label="Phone number" type="tel" autoComplete="tel" {...field("phone")} />
        <Field label="Email" type="email" autoComplete="email" {...field("email")} />
        <Field
          label="Password"
          type="password"
          autoComplete="new-password"
          hint="At least 8 characters"
          {...field("password")}
        />
        <ErrorNote error={register.error} />
        <Actions>
          <button type="submit" className="pill pill-ink" disabled={register.isPending}>
            Create account
          </button>
          <GoogleButton />
          <p className="text-center text-[15px] text-muted">One account for Branch A and B.</p>
        </Actions>
      </form>
    </Screen>
  );
}

function FinishGoogle({ onDone }: { onDone: () => void }) {
  const signedIn = useSignedIn();
  const [phone, setPhone] = useState("");
  const [checked, setChecked] = useState(false);
  const person = useQuery({
    queryKey: ["google-pending"],
    queryFn: () => api<{ name: string; email: string }>("/auth/google/pending"),
    retry: false,
  });
  const finish = useMutation({
    mutationFn: () => api<User>("/auth/google/finish", { method: "POST", body: { phone } }),
    onSuccess: (user) => {
      onDone();
      signedIn(user);
    },
  });
  if (person.isPending) return null;
  if (person.error) return <Navigate to="/login?google=failed" replace />;
  const valid = PHONE.test(phone.trim());
  return (
    <Screen>
      <Back to="/welcome" />
      <h1 className="title-lg">One last thing.</h1>
      <p className="text-[17px] text-soft leading-normal">
        Add your phone number so the camp can reach you.
      </p>
      <div className="mt-2 flex items-center justify-between gap-3 border-line border-y py-4">
        <div className="min-w-0">
          <div className="text-[19px]">{person.data.name}</div>
          <div className="truncate pt-1 text-[15px] text-muted">{person.data.email}</div>
        </div>
        <div className="shrink-0 text-[15px] text-soft">From Google</div>
      </div>
      <form
        noValidate
        className="flex flex-1 flex-col gap-5"
        onSubmit={(event) => {
          event.preventDefault();
          setChecked(true);
          if (valid) finish.mutate();
        }}
      >
        <Field
          label="Phone number"
          type="tel"
          autoComplete="tel"
          value={phone}
          error={checked && !valid ? BAD_PHONE : null}
          onChange={(e) => setPhone(e.target.value)}
        />
        <ErrorNote error={finish.error} />
        <Actions>
          <button type="submit" className="pill pill-ink" disabled={finish.isPending}>
            Create account
          </button>
        </Actions>
      </form>
    </Screen>
  );
}

/** Token di belakang tanda # tidak pernah terkirim ke server lain lewat Referer. */
const tokenInUrl = () => window.location.hash.slice(1);

export function ResetPassword() {
  const navigate = useNavigate();
  const signedIn = useSignedIn();
  const [token] = useState(tokenInUrl);
  const [password, setPassword] = useState("");
  const [checked, setChecked] = useState(false);
  const save = useMutation({
    mutationFn: () =>
      api<User>("/auth/reset-password", { method: "POST", body: { token, password } }),
    onSuccess: (user) => {
      signedIn(user);
      navigate("/", { replace: true });
    },
  });
  const short = password.length < 8;
  return (
    <Screen>
      <Back to="/login" />
      <h1 className="title-lg">New password.</h1>
      <form
        noValidate
        className="mt-5 flex flex-1 flex-col gap-5"
        onSubmit={(event) => {
          event.preventDefault();
          setChecked(true);
          if (!short) save.mutate();
        }}
      >
        <Field
          label="New password"
          type="password"
          autoComplete="new-password"
          hint="At least 8 characters"
          error={checked && short ? "At least 8 characters" : null}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <ErrorNote error={save.error} />
        <Actions>
          <button type="submit" className="pill pill-ink" disabled={save.isPending}>
            Save and log in
          </button>
        </Actions>
      </form>
    </Screen>
  );
}

export function ConfirmEmail() {
  const queryClient = useQueryClient();
  const [token] = useState(tokenInUrl);
  const { mutate, isSuccess, error } = useMutation({
    mutationFn: () => api<void>("/auth/confirm-email", { method: "POST", body: { token } }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["me"] }),
  });
  useEffect(() => mutate(), [mutate]);
  if (!isSuccess && !error) return null;
  return (
    <Screen tone={error ? "paper" : "yellow"}>
      <h1 className="title-lg mt-16">{error ? "That didn’t work." : "Email changed."}</h1>
      <p className="text-[17px] leading-normal">
        {error ? error.message : "Use the new address the next time you log in."}
      </p>
      <Actions>
        <Link to="/" className="pill pill-ink">
          Open the app
        </Link>
      </Actions>
    </Screen>
  );
}

import { useState } from "react";
import { useLocation } from "react-router";
import type { BranchPackage, Category } from "../api";
import {
  addDays,
  contents,
  count,
  lastDay,
  longDate,
  number,
  rupiah,
  shortName,
  today,
} from "../format";
import { useBranch, usePackages, useProfile } from "../hooks";
import { Actions, Back, BranchSwitch, ErrorNote, Radio, Screen, Sheet } from "../ui";
import { Checkout } from "./Checkout";

const TABS: { id: Category; name: string; info: string }[] = [
  { id: "regular", name: "Regular", info: "Join any class, any time." },
  { id: "kids", name: "Kids", info: "Kids classes only, ages 5–12." },
  { id: "visit", name: "Visit", info: "One session, any class time." },
  { id: "unlimited", name: "Unlimited", info: "Up to 26 sessions every month." },
];

export function Packages() {
  const { branch, choose } = useBranch();
  const asked = (useLocation().state as { branch?: number } | null)?.branch;
  const [handled, setHandled] = useState(false);
  if (asked && !handled) {
    // Datang dari layar "Wrong branch": langsung tunjukkan paket cabang itu.
    setHandled(true);
    if (asked !== branch.id) queueMicrotask(() => choose(asked));
  }
  const { data: items = [], error } = usePackages(branch.id);
  const { data: profile } = useProfile();
  const [tab, setTab] = useState<Category>("regular");
  const [code, setCode] = useState("regular-black");
  const [step, setStep] = useState<"choose" | "checkout">("choose");
  const [sheet, setSheet] = useState(false);

  const shown = items.filter((i) => i.package.category === tab);
  const item = shown.find((i) => i.package.code === code) ?? shown[0];
  const info = TABS.find((t) => t.id === tab)?.info;
  const pick = (next: BranchPackage) => setCode(next.package.code);

  const tabs = (size: string) => (
    <div className="flex justify-between" role="group" aria-label="Package type">
      {TABS.map((t) => (
        <button
          key={t.id}
          type="button"
          aria-pressed={t.id === tab}
          onClick={() => setTab(t.id)}
          className={`h-11 border-b-[1.5px] ${size} ${t.id === tab ? "border-ink" : "border-transparent text-muted"}`}
        >
          {t.name}
        </button>
      ))}
    </div>
  );

  if (step === "checkout" && item) {
    const p = item.package;
    // Paket sejenis yang masih berjalan di cabang ini: yang baru mulai sehari setelahnya.
    const track = (category: Category) => (category === "kids" ? "kids" : "class");
    const running = profile?.memberships.filter(
      (m) =>
        m.branch.id === branch.id &&
        track(m.package.category) === track(p.category) &&
        (m.status === "active" || m.status === "upcoming"),
    );
    const lastEnd = running
      ?.map((m) => m.ends_on)
      .sort()
      .at(-1);
    const start = lastEnd ? addDays(lastEnd, 1) : today();
    return (
      <>
        <Checkout
          cardLabel="Package"
          cardText={`${p.name}, ${branch.name}`}
          onCard={() => setSheet(true)}
          onBack={() => setStep("choose")}
          rows={[
            [
              "Sessions",
              p.period_unit === "bulan"
                ? `${p.sessions_per_period} per month`
                : p.sessions_per_period,
            ],
            ["Starts", longDate(start)],
            ["Expires", longDate(lastDay(start, p))],
          ]}
          total={item.price}
          note={
            lastEnd &&
            `Your current package ends ${longDate(lastEnd)}. This one starts sooner if your sessions run out.`
          }
          order={{ branch_package_id: item.id }}
        />
        {sheet && (
          <Sheet title="Package" onClose={() => setSheet(false)}>
            <BranchSwitch />
            <div className="mt-2.5">{tabs("text-base")}</div>
            <div className="mt-3 min-h-[216px]">
              {shown.map((i) => (
                <button
                  key={i.id}
                  type="button"
                  aria-pressed={i === item}
                  onClick={() => pick(i)}
                  className="flex h-[72px] w-full items-center gap-3.5 border-line border-b text-left"
                >
                  <span className="flex-1">
                    <span className="block text-lg tracking-[-0.01em]">{shortName(i.package)}</span>
                    <span className="mt-0.5 block text-muted text-sm">{contents(i.package)}</span>
                  </span>
                  <span className="text-[17px] tracking-[-0.01em]">{rupiah(i.price)}</span>
                  <Radio on={i === item} />
                </button>
              ))}
            </div>
            <button type="button" className="pill pill-ink mt-5" onClick={() => setSheet(false)}>
              Use this package
            </button>
          </Sheet>
        )}
      </>
    );
  }

  return (
    <Screen>
      <Back to="/" />
      <h1 className="title-lg">Choose a package.</h1>
      <BranchSwitch />
      {tabs("text-[17px]")}
      <ErrorNote error={error} />
      <div className="-mx-2.5 flex flex-col gap-1.5">
        {shown.map((i) => (
          <button
            key={i.id}
            type="button"
            aria-pressed={i === item}
            onClick={() => pick(i)}
            className={`flex min-h-[88px] items-center justify-between rounded-[22px] pr-5 pl-4 text-left ${i === item ? "bg-yellow" : ""}`}
          >
            <span>
              <span className="block text-[32px] leading-none tracking-[-0.03em]">
                {shortName(i.package)}
              </span>
              <span className={`mt-1.5 block text-[15px] ${i === item ? "" : "text-muted"}`}>
                {contents(i.package)}
              </span>
            </span>
            <span className="text-xl tracking-[-0.01em]">{number(i.price)}</span>
          </button>
        ))}
      </div>
      <p className="text-[15px] text-muted leading-normal">{info}</p>
      <Actions>
        <button
          type="button"
          className="pill pill-ink"
          disabled={!item}
          onClick={() => setStep("checkout")}
        >
          {item ? `Continue, ${rupiah(item.price)}` : "Continue"}
        </button>
      </Actions>
      <span className="sr-only" aria-live="polite">
        {item && `${item.package.name}, ${count(item.package.sessions_per_period, "session")}`}
      </span>
    </Screen>
  );
}

import { useState } from "react";
import { Link } from "react-router";
import { DAYS, hm, weekday } from "../format";
import { useBranch } from "../hooks";
import { ErrorNote, Screen } from "../ui";
import { useClasses } from "./Home";

export function Schedule() {
  const { branch } = useBranch();
  const { data = [], error } = useClasses(branch.id);
  const [day, setDay] = useState(() => (weekday() === 7 ? 1 : weekday()));
  const open = DAYS.map((name, i) => ({ name, day: i + 1 })).filter(
    (d) => d.day < 7 || data.some((c) => c.weekday === d.day),
  );
  return (
    <Screen nav className="gap-5 px-6 pt-9 pb-[18px]">
      <h1 className="title-xl">Schedule.</h1>
      <div className="grid auto-cols-fr grid-flow-col gap-1.5">
        {open.map((d) => (
          <button
            key={d.day}
            type="button"
            aria-pressed={d.day === day}
            onClick={() => setDay(d.day)}
            className={`h-[46px] rounded-full font-medium text-[15px] ${d.day === day ? "bg-ink text-paper" : "bg-mist"}`}
          >
            {d.name}
          </button>
        ))}
      </div>
      <ErrorNote error={error} />
      <ul>
        {data
          .filter((c) => c.weekday === day)
          .map((c) => (
            <li key={c.id} className="flex h-[66px] items-center gap-[18px] border-line border-t">
              <span className="w-[84px] text-[31px] tracking-[-0.035em]">{hm(c.start_time)}</span>
              <span className="flex-1">
                <span className="block text-[17px]">{c.discipline}</span>
                <span className="mt-0.5 block text-muted text-sm">
                  until {hm(c.end_time)}
                  {c.note && `, ${c.note}`}
                </span>
              </span>
              {c.category === "kids" && (
                <span className="rounded-full bg-yellow px-3 py-1.5 font-medium text-sm">Kids</span>
              )}
            </li>
          ))}
      </ul>
      <p className="mt-auto text-[15px] text-muted leading-normal">
        No booking needed. Just show up and check in.{" "}
        <Link to="/branches" className="underline underline-offset-4">
          Address and hours
        </Link>
      </p>
    </Screen>
  );
}

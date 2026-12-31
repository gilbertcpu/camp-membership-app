import { useQuery } from "@tanstack/react-query";
import { Link, Navigate, useParams } from "react-router";
import { api, type Coach } from "../api";
import { Pads } from "../art";
import { rupiah } from "../format";
import { Back, ErrorNote, Screen } from "../ui";

const useCoaches = () =>
  useQuery({
    queryKey: ["coaches"],
    queryFn: () => api<Coach[]>("/coaches"),
    staleTime: 5 * 60_000,
  });

export function Coaches() {
  const { data = [], error } = useCoaches();
  return (
    <Screen nav className="gap-5 px-6 pt-9 pb-6">
      <h1 className="title-xl">Coaches.</h1>
      <div className="relative h-[210px] shrink-0 overflow-hidden rounded-3xl bg-ink">
        <Pads className="absolute -top-28 left-1/2 w-[330px] -translate-x-1/2" />
      </div>
      <ErrorNote error={error} />
      <ul>
        {data.map((c) => (
          <li key={c.id}>
            <Link
              to={`/coaches/${c.id}`}
              className="flex min-h-14 items-baseline justify-between gap-4 border-line border-t pt-2"
            >
              <span className="text-[38px] leading-[1.05] tracking-[-0.035em]">{c.name}</span>
              <span className="text-right text-[15px] text-muted">{c.disciplines.join(", ")}</span>
            </Link>
          </li>
        ))}
      </ul>
    </Screen>
  );
}

export function CoachProfile() {
  const { id } = useParams();
  const { data, error } = useCoaches();
  const coach = data?.find((c) => c.id === Number(id));
  if (error)
    return (
      <Screen>
        <Back to="/coaches" />
        <ErrorNote error={error} />
      </Screen>
    );
  if (!data) return null;
  if (!coach) return <Navigate to="/coaches" replace />;
  const rows: [string, string][] = [["Discipline", coach.disciplines.join(", ")]];
  if (coach.record) rows.push(["Record", coach.record]);
  if (coach.price_from) rows.push(["Private", `from ${rupiah(coach.price_from)}`]);
  return (
    <Screen tone="ink" className="relative gap-4 overflow-hidden px-6 pt-5 pb-7">
      {coach.photo_url ? (
        <>
          <img src={coach.photo_url} alt="" className="absolute inset-0 size-full object-cover" />
          <div className="absolute inset-0 bg-ink/50" />
        </>
      ) : (
        <Pads />
      )}
      <div className="relative">
        <Back to="/coaches" />
      </div>
      <div className="relative mt-auto flex flex-col gap-4">
        <h1 className="text-[84px] leading-[1.04] tracking-[-0.035em]">{coach.name}.</h1>
        {coach.bio && <p className="text-[17px] leading-normal">{coach.bio}</p>}
        <dl className="border-[#8a8a82] border-b">
          {rows.map(([label, value]) => (
            <div
              key={label}
              className="flex justify-between gap-4 border-[#8a8a82] border-t py-[13px]"
            >
              <dt>{label}</dt>
              <dd className="text-right">{value}</dd>
            </div>
          ))}
        </dl>
        <Link to="/private" state={{ coach: coach.id }} className="pill pill-yellow">
          Book private
        </Link>
      </div>
    </Screen>
  );
}

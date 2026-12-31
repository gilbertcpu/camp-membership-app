import { type ReactNode, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router";
import { Bag, FightRing, Pads, PhotoSwing } from "../art";
import photo from "../assets/welcome.jpg";
import { recall, remember } from "../hooks";
import { Icon, Screen, type Tone } from "../ui";

const SEEN = "camp-intro";

export function Welcome() {
  if (!recall(SEEN)) return <Navigate to="/intro" replace />;
  return (
    <div className="relative flex min-h-dvh justify-center overflow-hidden bg-ink text-paper">
      <div className="absolute inset-y-0 w-full max-w-[560px]">
        <img
          src={photo}
          alt="The camp’s training floor with hanging heavy bags"
          className="absolute inset-0 size-full object-cover"
        />
        <PhotoSwing />
      </div>
      <main className="relative flex w-full max-w-[430px] flex-col px-6 py-7">
        <img src="/icon.svg" alt="Camp logo" className="size-13 rounded-full" />
        <h1 className="mt-9 text-[60px] leading-[0.98] tracking-[-0.04em]">
          The bag
          <br />
          is waiting.
        </h1>
        <div className="mt-auto flex flex-col gap-2.5">
          <Link to="/signup" className="pill pill-yellow">
            Create account
          </Link>
          <Link to="/login" className="pill pill-line">
            Log in
          </Link>
        </div>
      </main>
    </div>
  );
}

const SLIDES: { tone: Tone; art: ReactNode; title: [string, string]; note: ReactNode }[] = [
  {
    tone: "yellow",
    art: <Bag />,
    title: ["Any class.", "Any time."],
    note: "No booking needed",
  },
  {
    tone: "ink",
    art: <Pads />,
    title: ["Pick your coach.", "Pick your time."],
    note: (
      <>
        Private training,
        <br />
        60 minutes
      </>
    ),
  },
  {
    tone: "paper",
    art: <FightRing />,
    title: ["Scan in.", "Step in."],
    note: (
      <>
        1 check-in,
        <br />1 session
      </>
    ),
  },
];

export function Intro() {
  const navigate = useNavigate();
  const [index, setIndex] = useState(0);
  const slide = SLIDES[index];
  if (!slide) return null;
  const last = index === SLIDES.length - 1;
  const done = () => {
    remember(SEEN, "1");
    navigate("/welcome", { replace: true });
  };
  return (
    <Screen tone={slide.tone} className="relative overflow-hidden px-6 pt-5 pb-7">
      <div key={index} className="contents">
        {slide.art}
        <div className="relative flex items-center gap-1.5">
          {SLIDES.map((s, i) => (
            <button
              key={s.tone}
              type="button"
              aria-label={`Slide ${i + 1} of ${SLIDES.length}`}
              aria-current={i === index}
              onClick={() => setIndex(i)}
              className="flex h-11 flex-1 items-center"
            >
              <span
                className={`h-[3px] w-full rounded-sm bg-current ${i > index ? "opacity-30" : ""}`}
              />
            </button>
          ))}
          {!last && (
            <button type="button" onClick={done} className="h-11 pl-4 font-medium">
              Skip
            </button>
          )}
        </div>
        <div className="relative mt-auto flex flex-col gap-7">
          <h1 className="animate-rise text-[46px] leading-[1.04] tracking-[-0.035em]">
            {slide.title[0]}
            <br />
            {slide.title[1]}
          </h1>
          <div className="flex min-h-14 items-center justify-between gap-4">
            <p className="mono">{slide.note}</p>
            {last ? (
              <button type="button" onClick={done} className="pill pill-ink px-7">
                Get started
              </button>
            ) : (
              <button
                type="button"
                aria-label="Next"
                onClick={() => setIndex(index + 1)}
                className={`flex size-14 items-center justify-center rounded-full ${slide.tone === "ink" ? "bg-yellow text-ink" : "bg-ink text-yellow"}`}
              >
                <Icon d="M4 12h16M13 5l7 7-7 7" size={26} />
              </button>
            )}
          </div>
        </div>
      </div>
    </Screen>
  );
}

import { useState } from "react";
import { isOpen, openingHours } from "../format";
import { useBranch } from "../hooks";
import { Actions, BranchSwitch, Rows, Screen, SmallHeader } from "../ui";

export function Branches() {
  const { branch } = useBranch();
  const open = isOpen(branch.hours);
  const place =
    branch.latitude !== null && branch.longitude !== null
      ? `${branch.latitude},${branch.longitude}`
      : (branch.address ?? "");
  const phone = (branch.whatsapp ?? "").replace(/\D/g, "").replace(/^0/, "62");
  return (
    <Screen tone="fog" className="gap-2.5 px-6 pt-6 pb-4">
      <SmallHeader to="/profile">Branches</SmallHeader>
      <BranchSwitch dark />
      <MapArt second={branch.code !== "A"} />
      <div className="panel px-5 py-0.5">
        {branch.address && <CopyRow key={branch.address} label="Address" value={branch.address} />}
        {branch.whatsapp && (
          <CopyRow key={branch.whatsapp} label="WhatsApp" value={branch.whatsapp} />
        )}
      </div>
      <div className="panel flex flex-col gap-3 px-5 py-4">
        <div className="flex items-center justify-between">
          <h2>Opening hours</h2>
          <span
            className={`flex h-7 items-center rounded-full px-3 font-medium text-sm ${open ? "bg-yellow" : "bg-mist"}`}
          >
            {open ? "Open now" : "Closed now"}
          </span>
        </div>
        <Rows rows={openingHours(branch.hours).map((r) => [r.label, r.text])} />
      </div>
      <Actions tight>
        {place && (
          <a
            className="pill pill-ink"
            target="_blank"
            rel="noreferrer"
            href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(place)}`}
          >
            Get directions
          </a>
        )}
        {phone && (
          <a
            className="pill pill-text"
            target="_blank"
            rel="noreferrer"
            href={`https://wa.me/${phone}`}
          >
            Chat on WhatsApp
          </a>
        )}
      </Actions>
    </Screen>
  );
}

function CopyRow({ label, value }: { label: string; value: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <div className="flex items-center justify-between gap-3.5 border-line py-[13px] not-first:border-t">
      <div>
        <div className="text-[13px] text-muted">{label}</div>
        <div className="mt-0.5 text-[17px] leading-[1.3] tracking-[-0.01em]">{value}</div>
      </div>
      <button
        type="button"
        aria-label={`Copy ${label}`}
        onClick={() =>
          navigator.clipboard?.writeText(value).then(
            () => setCopied(true),
            () => undefined,
          )
        }
        className="h-11 min-w-19 shrink-0 rounded-full border border-ink px-4 font-medium text-[15px]"
      >
        {copied ? "Copied" : "Copy"}
      </button>
    </div>
  );
}

/** Hiasan, bukan peta sungguhan. Lokasi aslinya dibuka lewat "Get directions". */
function MapArt({ second }: { second: boolean }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 342 150"
      fill="none"
      stroke="#b9b9b3"
      strokeWidth="1.25"
      className="w-full rounded-[18px] bg-white"
    >
      <path
        d={`M-10 ${second ? 64 : 44}L360 ${second ? 34 : 70}M-10 118L360 96M${second ? 150 : 120} -10L${second ? 128 : 146} 160M262 -10L286 160M92 60L72 160M190 -10L198 50`}
      />
      <g transform={second ? "translate(214 74)" : "translate(140 66)"}>
        <path
          d="M0 26C-13 9-17 2-17-7a17 17 0 0 1 34 0C17 2 13 9 0 26Z"
          className="fill-yellow stroke-ink"
          strokeWidth="1.5"
        />
        <circle cy="-7" r="5.5" className="fill-ink" stroke="none" />
      </g>
    </svg>
  );
}

import { STATUS } from "@/lib/status";
import type { RunStatus } from "@/lib/types";
import { TempPill } from "./ui";

export function StatusPill({ status }: { status: RunStatus }) {
  const s = STATUS[status] ?? { label: status, temp: "cold" as const };
  return <TempPill temp={s.temp}>{s.label}</TempPill>;
}

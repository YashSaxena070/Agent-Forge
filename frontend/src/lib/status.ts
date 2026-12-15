import type { RunStatus } from "./types";

export type Temperature = "cold" | "hot" | "waiting" | "quenched" | "failed";

export const STATUS: Record<RunStatus, { label: string; temp: Temperature }> = {
  queued: { label: "Queued", temp: "cold" },
  planning: { label: "Planning", temp: "hot" },
  designing: { label: "Designing", temp: "hot" },
  coding: { label: "Coding", temp: "hot" },
  testing: { label: "Testing", temp: "hot" },
  fixing: { label: "Fixing", temp: "hot" },
  securing: { label: "Security scan", temp: "hot" },
  reviewing: { label: "Reviewing", temp: "hot" },
  packaging: { label: "Packaging", temp: "hot" },
  awaiting_approval: { label: "Waiting for you", temp: "waiting" },
  deploying: { label: "Deploying", temp: "hot" },
  deployed: { label: "Live", temp: "quenched" },
  completed: { label: "Finished", temp: "quenched" },
  failed: { label: "Stopped", temp: "failed" },
  rejected: { label: "Rejected", temp: "cold" },
  cancelled: { label: "Cancelled", temp: "cold" },
};

/** Runs the user can stop (a deployment in flight cannot be interrupted). */
export const CANCELLABLE: RunStatus[] = ["queued", "planning", "designing", "coding", "testing", "fixing", "securing", "reviewing", "packaging"];

export const ACTIVE: RunStatus[] = ["queued", "planning", "designing", "coding", "testing", "fixing", "securing", "reviewing", "packaging", "deploying"];

const STACKS: Record<string, string> = { static: "Static site", node: "Node.js app", fastapi: "FastAPI app" };

/** Human name of a generated app's stack. */
export function stackLabel(stack: string | null | undefined): string {
  return (stack && STACKS[stack]) || "Web app";
}

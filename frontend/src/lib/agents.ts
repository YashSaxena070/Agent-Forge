import {
  Code2,
  Compass,
  Container,
  DraftingCompass,
  FlaskConical,
  Rocket,
  ScanEye,
  ShieldCheck,
  Stamp,
  UserRound,
  Workflow,
  type LucideIcon,
} from "lucide-react";
import type { RunStatus } from "./types";

export interface AgentInfo {
  id: string;
  name: string;
  role: string;
  icon: LucideIcon;
}

/** The crew. Order matches the forge line. */
export const AGENTS: Record<string, AgentInfo> = {
  planner: { id: "planner", name: "Planner", role: "Turns your idea into pages, features and acceptance criteria", icon: Compass },
  architect: { id: "architect", name: "Architect", role: "Chooses the stack and lays out every file", icon: DraftingCompass },
  developer: { id: "developer", name: "Developer", role: "Writes the code, then fixes whatever the gates reject", icon: Code2 },
  qa: { id: "qa", name: "QA", role: "Writes tests from the criteria and runs them in a sealed sandbox", icon: FlaskConical },
  security: { id: "security", name: "Security", role: "Scans for secrets, injection and unsafe browser code", icon: ShieldCheck },
  reviewer: { id: "reviewer", name: "Reviewer", role: "Scores the release against the spec", icon: ScanEye },
  devops: { id: "devops", name: "DevOps", role: "Packages a hardened container and ships it", icon: Container },
  user: { id: "user", name: "You", role: "Approve, request changes or reject", icon: UserRound },
  system: { id: "system", name: "Forge", role: "Orchestration", icon: Workflow },
};

export const CREW = ["planner", "architect", "developer", "qa", "security", "reviewer", "devops"] as const;

export interface Stage {
  key: string;
  label: string;
  icon: LucideIcon;
  agent: string;
  statuses: RunStatus[];
}

export const STAGES: Stage[] = [
  { key: "plan", label: "Plan", icon: Compass, agent: "planner", statuses: ["queued", "planning"] },
  { key: "design", label: "Design", icon: DraftingCompass, agent: "architect", statuses: ["designing"] },
  { key: "code", label: "Code", icon: Code2, agent: "developer", statuses: ["coding"] },
  { key: "test", label: "Test", icon: FlaskConical, agent: "qa", statuses: ["testing", "fixing"] },
  { key: "secure", label: "Security", icon: ShieldCheck, agent: "security", statuses: ["securing"] },
  { key: "review", label: "Review", icon: ScanEye, agent: "reviewer", statuses: ["reviewing"] },
  { key: "package", label: "Package", icon: Container, agent: "devops", statuses: ["packaging"] },
  { key: "approve", label: "Approve", icon: Stamp, agent: "user", statuses: ["awaiting_approval"] },
  { key: "deploy", label: "Deploy", icon: Rocket, agent: "devops", statuses: ["deploying", "deployed", "completed"] },
];

export function stageIndex(status: RunStatus): number {
  const i = STAGES.findIndex((s) => s.statuses.includes(status));
  return i < 0 ? 0 : i;
}

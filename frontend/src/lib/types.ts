export type RunStatus =
  | "queued" | "planning" | "designing" | "coding" | "testing" | "fixing" | "securing"
  | "reviewing" | "packaging" | "awaiting_approval" | "deploying" | "deployed"
  | "completed" | "failed" | "rejected" | "cancelled";

export interface Finding { severity: "low" | "medium" | "high"; rule: string; file: string; line: number; message: string }

export interface Run {
  id: string;
  organizationId: string | null;
  projectId: string | null;
  prompt: string;
  status: RunStatus;
  appName: string | null;
  stack: string | null;
  spec: {
    app_name: string; summary: string; stack: string; slug: string;
    pages: { name: string; path: string; purpose: string }[];
    acceptance_criteria: string[]; features: string[];
  } | null;
  testReport: { passed: boolean; total: number; failed: number; output: string; runner: string; duration_seconds: number } | null;
  securityReport: { findings: Finding[] } | null;
  review: { score: number; approved: boolean; strengths: string[]; issues: string[] } | null;
  deployment: { url: string; port: number; image: string; container: string; target_name: string; target_id: string | null; status: string } | null;
  usage: Record<string, { calls: number; input: number; output: number }>;
  error: string | null;
  createdAt: string;
  updatedAt: string;
  executing?: boolean;
}

export interface RunEvent {
  id: number;
  runId: string;
  ts: string;
  type: string;
  agent: string;
  message: string;
  data: Record<string, unknown> | null;
}

export interface Organization { id: string; name: string; slug: string; description?: string }
export interface Project { id: string; organizationId: string; name: string; slug: string; description?: string; status: string; createdAt: string }

export interface DeployTarget {
  id: string; organizationId: string; name: string; type: string; dockerHost: string;
  publicHost?: string; registryUrl?: string; registryUsername?: string; hasRegistryCredentials: boolean;
  createdBy: string; createdAt: string;
}

export interface Me { id: string; fullName: string; email: string; systemRole: string }

export interface SystemInfo { llmKeySource?: "user" | "either" | "server"; llmProvider: string; llmModel: string; sandbox: string; allowLocalDeploy: boolean; maxFixIterations: number }

/** Bring your own key: the signed-in user's model provider (the key itself never comes back). */
export interface ModelProvider {
  id: string;
  name: string;
  keyUrl: string | null;
  free: boolean;
  note: string;
  needsKey: boolean;
  needsEndpoint: boolean;
  defaultModel: string;
  defaultEndpoint: string | null;
}
export interface ModelKey {
  provider: string;
  providerName: string;
  model: string;
  customModel: boolean;
  endpoint: string | null;
  keyHint: string | null;
  updatedAt: string | null;
}
export interface ModelKeys {
  source: "user" | "either" | "server";
  ready: boolean;
  usingServerKey: boolean;
  main: ModelKey | null;
  planning: ModelKey | null;
  providers: ModelProvider[];
}

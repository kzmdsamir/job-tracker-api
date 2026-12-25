import type { Application, Job } from "./api";
import type { JobExtras } from "./utils";

export const LEGACY_EXTRAS_KEY = "job_tracker_extras_v1";
export const LEGACY_EXTRAS_SYNCED_KEY = "job_tracker_extras_v1_synced";

export type ApiWorkMode = "remote" | "hybrid" | "onsite";

export function toApiWorkMode(value?: string | null): ApiWorkMode | null {
  const normalized = (value || "").trim().toLowerCase().replace(/[\s_]+/g, "-");
  if (normalized === "remote") return "remote";
  if (normalized === "hybrid") return "hybrid";
  if (normalized === "onsite" || normalized === "on-site") return "onsite";
  return null;
}

export function toDisplayWorkMode(value?: string | null): string | null {
  const mode = toApiWorkMode(value);
  if (mode === "remote") return "Remote";
  if (mode === "hybrid") return "Hybrid";
  if (mode === "onsite") return "On-site";
  return null;
}

function cleanTags(tags?: string[]): string[] {
  const cleaned: string[] = [];
  for (const tag of tags || []) {
    const normalized = tag.trim().toLowerCase();
    if (normalized && !cleaned.includes(normalized)) cleaned.push(normalized);
  }
  return cleaned;
}

export interface LegacySyncPlan {
  jobPatches: { jobId: number; patch: Record<string, unknown> }[];
  applicationPatches: { applicationId: number; patch: Record<string, unknown> }[];
  notes: { applicationId: number; body: string }[];
  matchedJobs: number;
  skippedJobs: number;
}

/**
 * Build a non-destructive backfill plan.
 * Server values always win: a legacy value is used only where the server
 * field is null/empty. Legacy notes become persistent notes (checked for
 * duplicates during execution), never job description overwrites.
 */
export function planLegacyExtrasSync(
  extras: Record<string, JobExtras>,
  jobs: Job[],
  applications: Application[],
): LegacySyncPlan {
  const jobById = new Map(jobs.map((job) => [job.id, job]));
  const appByJob = new Map(applications.map((app) => [app.job_id, app]));
  const plan: LegacySyncPlan = {
    jobPatches: [],
    applicationPatches: [],
    notes: [],
    matchedJobs: 0,
    skippedJobs: 0,
  };

  for (const [rawId, legacy] of Object.entries(extras || {})) {
    const jobId = Number(rawId);
    const job = Number.isInteger(jobId) ? jobById.get(jobId) : undefined;
    if (!job || !legacy) {
      plan.skippedJobs += 1;
      continue;
    }
    plan.matchedJobs += 1;

    const jobPatch: Record<string, unknown> = {};
    const workMode = toApiWorkMode(legacy.workMode);
    if (!job.work_mode && workMode) jobPatch.work_mode = workMode;
    const tags = cleanTags(legacy.tags);
    if ((!job.tags || job.tags.length === 0) && tags.length) jobPatch.tags = tags;
    const currency = (legacy.currency || "").trim().toUpperCase();
    if (!job.currency && /^[A-Z]{3}$/.test(currency)) jobPatch.currency = currency;
    // Legacy "notes" were entered in a combined Description/notes field.
    // Preserve them as persistent application notes below; only use the
    // text as job description when there is no application to attach to.
    const legacyNotes = (legacy.notes || "").trim();
    const app = appByJob.get(job.id);
    if (!job.description && legacyNotes && !app) jobPatch.description = legacyNotes;
    if (Object.keys(jobPatch).length) plan.jobPatches.push({ jobId: job.id, patch: jobPatch });

    if (app) {
      const reminder = (legacy.reminder || "").trim();
      if (!app.follow_up_due_at && /^\d{4}-\d{2}-\d{2}$/.test(reminder)) {
        plan.applicationPatches.push({
          applicationId: app.id,
          patch: { follow_up_due_at: reminder },
        });
      }
      if (legacyNotes) plan.notes.push({ applicationId: app.id, body: legacyNotes });
    }
  }
  return plan;
}

export interface LegacySyncDeps {
  patchJob: (jobId: number, patch: Record<string, unknown>) => Promise<unknown>;
  patchApplication: (
    applicationId: number,
    patch: Record<string, unknown>,
  ) => Promise<unknown>;
  listNoteBodies: (applicationId: number) => Promise<string[]>;
  createNote: (applicationId: number, body: string) => Promise<unknown>;
}

export interface LegacySyncResult {
  jobPatches: number;
  applicationPatches: number;
  notesCreated: number;
  notesSkippedDuplicate: number;
  matchedJobs: number;
  skippedJobs: number;
}

/** Execute every planned write; throws on first failure so caller does not mark synced. */
export async function executeLegacyExtrasSync(
  plan: LegacySyncPlan,
  deps: LegacySyncDeps,
): Promise<LegacySyncResult> {
  for (const item of plan.jobPatches) await deps.patchJob(item.jobId, item.patch);
  for (const item of plan.applicationPatches) {
    await deps.patchApplication(item.applicationId, item.patch);
  }
  let notesCreated = 0;
  let notesSkippedDuplicate = 0;
  for (const note of plan.notes) {
    const existing = await deps.listNoteBodies(note.applicationId);
    if (existing.some((body) => body.trim() === note.body.trim())) {
      notesSkippedDuplicate += 1;
      continue;
    }
    await deps.createNote(note.applicationId, note.body);
    notesCreated += 1;
  }
  return {
    jobPatches: plan.jobPatches.length,
    applicationPatches: plan.applicationPatches.length,
    notesCreated,
    notesSkippedDuplicate,
    matchedJobs: plan.matchedJobs,
    skippedJobs: plan.skippedJobs,
  };
}

export function hasLegacyExtras(extras: Record<string, JobExtras>): boolean {
  return Object.values(extras || {}).some(
    (item) =>
      item &&
      Boolean(
        item.workMode ||
          item.currency ||
          item.notes?.trim() ||
          item.reminder ||
          (item.tags && item.tags.length),
      ),
  );
}

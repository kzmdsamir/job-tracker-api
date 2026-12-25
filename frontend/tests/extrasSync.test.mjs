import assert from "node:assert/strict";
import { executeLegacyExtrasSync, planLegacyExtrasSync } from "../lib/extrasSync.ts";

const jobs = [
  { id: 1, work_mode: null, tags: [], currency: null, description: null },
  { id: 2, work_mode: "onsite", tags: ["server"], currency: "USD", description: "Server description" },
];
const applications = [
  { id: 11, job_id: 1, follow_up_due_at: null },
  { id: 12, job_id: 2, follow_up_due_at: "2027-01-10" },
];
const extras = {
  "1": { workMode: "Remote", tags: ["Python", "python"], currency: "bdt", notes: "Call recruiter", reminder: "2027-01-05" },
  "2": { workMode: "Hybrid", tags: ["legacy"], currency: "EUR", notes: "Existing note", reminder: "2027-01-06" },
  "99": { workMode: "Remote" },
};
const plan = planLegacyExtrasSync(extras, jobs, applications);
assert.equal(plan.matchedJobs, 2);
assert.equal(plan.skippedJobs, 1);
assert.deepEqual(plan.jobPatches, [
  { jobId: 1, patch: { work_mode: "remote", tags: ["python"], currency: "BDT" } },
]);
assert.deepEqual(plan.applicationPatches, [
  { applicationId: 11, patch: { follow_up_due_at: "2027-01-05" } },
]);
assert.equal(plan.notes.length, 2);

const calls = [];
const result = await executeLegacyExtrasSync(plan, {
  patchJob: async (...args) => calls.push(["job", ...args]),
  patchApplication: async (...args) => calls.push(["app", ...args]),
  listNoteBodies: async (id) => id === 12 ? ["Existing note"] : [],
  createNote: async (...args) => calls.push(["note", ...args]),
});
assert.equal(result.notesCreated, 1);
assert.equal(result.notesSkippedDuplicate, 1);
assert.equal(calls.filter(([kind]) => kind === "note").length, 1);
console.log("extrasSync tests passed");

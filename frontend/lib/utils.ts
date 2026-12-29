import type { Status } from "./api";

export const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);
export const STAGE_LABEL: Record<Status, string> = {
  saved: "Saved", applied: "Applied", screening: "Screening", interview: "Interview",
  offer: "Offer", rejected: "Rejected", accepted: "Accepted",
};
export const NEXT_STAGE: Partial<Record<Status, Status>> = {
  saved: "applied", applied: "screening", screening: "interview", interview: "offer", offer: "accepted",
};
/* Production API date fields are date-only ("2026-12-26"), but tolerate a
   full ISO timestamp too — appending "T00:00:00" to one of those produced
   "Invalid Date" in card footers. Anything unparseable returns null so
   callers can omit the date instead of rendering "Invalid Date". */
export function parseDateOnly(value: string | null | undefined): Date | null {
  if (!value) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})(?:[T ].*)?$/.exec(value.trim());
  if (!m) return null;
  const [year, month, day] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const d = new Date(year, month - 1, day);
  // Reject rollovers such as 2026-02-31 silently becoming 3 Mar.
  if (d.getFullYear() !== year || d.getMonth() !== month - 1 || d.getDate() !== day) return null;
  return d;
}
export function fmtDate(iso: string) {
  const d = parseDateOnly(iso);
  return d ? d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) : "";
}
export function fmtDateShort(iso: string) {
  const d = parseDateOnly(iso);
  return d ? d.toLocaleDateString("en-GB", { day: "numeric", month: "short" }) : "";
}
export function relDays(iso: string) {
  const d = parseDateOnly(iso);
  if (!d) return NaN;
  return Math.round((d.getTime() - new Date(new Date().toDateString()).getTime()) / 86400000);
}
export function deadlineInfo(iso: string): { label: string; tone: "overdue" | "soon" | "week" | "later" } | null {
  const d = relDays(iso);
  if (Number.isNaN(d)) return null;
  if (d < 0) return { label: `Overdue ${-d}d`, tone: "overdue" };
  if (d === 0) return { label: "Due today", tone: "soon" };
  if (d === 1) return { label: "Due tomorrow", tone: "soon" };
  if (d <= 7) return { label: `Due in ${d} days`, tone: "week" };
  return { label: `Due ${fmtDate(iso)}`, tone: "later" };
}
const LEGAL_SUFFIXES = new Set([
  "ltd", "limited", "inc", "llc", "corp", "corporation", "company", "co",
  "pvt", "private", "plc", "gmbh", "sarl", "bv",
]);
export function companyInitials(name: string): string {
  let words = (name || "").split(/[^A-Za-z0-9]+/).filter(Boolean);
  if (!words.length) return "?";
  // Drop trailing legal suffixes ("Acme Ltd" -> "AC", not "AL") when a
  // real name word remains; "Innjoy Technology Ltd" still gives "IT".
  while (words.length > 1 && LEGAL_SUFFIXES.has(words[words.length - 1].toLowerCase())) {
    words = words.slice(0, -1);
  }
  // Multi-word: first letters of the first two words
  // ("Nagorik Technologies" -> "NT", "Sample Studio" -> "SS").
  if (words.length >= 2) return (words[0][0] + words[1][0]).toUpperCase();
  // Single word: honour camelCase humps ("WorkSprout" -> "WS",
  // "GoInnovior" -> "GI"); otherwise first two letters ("Riseup" -> "RI").
  const humps = words[0].split(/(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])/).filter(Boolean);
  if (humps.length >= 2) return (humps[0][0] + humps[1][0]).toUpperCase();
  return words[0].slice(0, 2).toUpperCase();
}
export function hashHue(name: string) {
  let h = 0;
  for (let i = 0; i < name.length; i++) h = (h * 31 + name.charCodeAt(i)) >>> 0;
  return h % 360;
}
const TECH = ["Node.js", "Next.js", "React", "TypeScript", "TS", "JavaScript", "JS", "Python", "FastAPI", "Django", "PostgreSQL", "MySQL", "MongoDB", "Docker", "AWS", "Laravel", "PHP", "Vue", "Angular", "NestJS", "Express", "GraphQL", "Redis", "Kubernetes", "Go", "Java", "Spring", "Flutter", "React Native", "Tailwind", "n8n", "LangChain", "PyTorch"];
export function extractTech(title: string, tags: string[] = []): string[] {
  const found: string[] = [];
  let lower = ` ${title.toLowerCase()} `;
  for (const t of TECH) {
    const key = t.toLowerCase();
    const hit = key.length <= 2 ? new RegExp(`(?<![a-z.])${key}(?![a-z])`).test(lower) : lower.includes(key);
    if (hit) {
      const label = t === "TS" ? "TypeScript" : t === "JS" ? "JavaScript" : t;
      if (!found.some((f) => f.toLowerCase() === label.toLowerCase())) found.push(label);
      lower = lower.split(key).join(" ");
    }
  }
  for (const t of tags) if (!found.some((f) => f.toLowerCase() === t.toLowerCase())) found.push(t);
  return [...new Set(found)];
}
export function fmtSalary(min: number | null, max: number | null, currency = "BDT") {
  if (min == null && max == null) return null;
  const sym = currency === "USD" ? "$" : currency === "EUR" ? "€" : "৳";
  const n = (v: number) => v.toLocaleString("en-US");
  if (min != null && max != null) return `${sym}${n(min)}–${n(max)}`;
  return min != null ? `${sym}${n(min)}+` : `≤${sym}${n(max!)}`;
}
export const todayISO = (add = 0) => {
  const d = new Date();
  d.setDate(d.getDate() + add);
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
};

/* Legacy browser extras. New edits are persisted through the API; this
   shape is retained only for the safe one-time sync and its local backup. */
export interface JobExtras { workMode?: string; tags?: string[]; currency?: string; notes?: string; reminder?: string }
const KEY = "job_tracker_extras_v1";
export function loadExtras(): Record<string, JobExtras> {
  try { return JSON.parse(localStorage.getItem(KEY) || "{}"); } catch { return {}; }
}
export function saveExtras(map: Record<string, JobExtras>) {
  try { localStorage.setItem(KEY, JSON.stringify(map)); } catch {}
}
export function inferWorkMode(
  location: string | null,
  extras?: JobExtras | string | null,
): string | null {
  const saved = typeof extras === "string" ? extras : extras?.workMode;
  if (saved) {
    const normalized = saved.trim().toLowerCase();
    if (normalized === "remote") return "Remote";
    if (normalized === "hybrid") return "Hybrid";
    if (normalized === "onsite" || normalized === "on-site") return "On-site";
    return saved;
  }
  const l = (location || "").toLowerCase();
  if (l.includes("remote")) return "Remote";
  if (l.includes("hybrid")) return "Hybrid";
  return null;
}

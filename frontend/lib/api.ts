export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "https://job-tracker-api-n9h5.onrender.com").replace(/\/$/, "");
export type Status = "saved"|"applied"|"screening"|"interview"|"offer"|"rejected"|"accepted";
export const STATUSES: Status[] = ["saved","applied","screening","interview","offer","rejected","accepted"];
export interface User { id:number; email:string; full_name:string|null; timezone:string; created_at:string; auth_type?:string|null; scopes?:string[]|null }
export interface Company { id:number; name:string; website:string|null; location:string|null; created_at:string }
export type WorkMode = "remote"|"hybrid"|"onsite";
export interface Job { id:number; user_id:number; company_id:number|null; title:string; location:string|null; salary_min:number|null; salary_max:number|null; source_url:string|null; deadline:string|null; work_mode:WorkMode|null; tags:string[]; currency:string|null; industry:string|null; job_function:string|null; description:string|null; created_at:string; company:Company|null }
export interface Application { id:number; job_id:number; status:Status; applied_at:string|null; follow_up_due_at:string|null; next_step:string|null; archived_at:string|null; archive_reason:string|null; created_at:string; updated_at:string; job:Job|null }
export interface Note { id:number; application_id:number; body:string; created_at:string }
export interface Stats { total_jobs:number; total_companies:number; total_applications:number; by_status:Record<string,number>; upcoming_deadlines_7d:number; overdue_deadlines:number; employer_deadlines_due_soon:number; employer_deadlines_overdue:number; follow_ups_due_soon:number; follow_ups_overdue:number; timezone:string; active_applications:number; closed_applications:number; archived_count:number }
export interface Page<T> { items:T[]; total:number; skip:number; limit:number }

/* Phase 4 — Connected AI agents (PATs + OAuth remote MCP) */
export type Scope = "tracker:read" | "tracker:write";
export const SCOPE_LABELS: Record<string, string> = {
  "tracker:read": "Read your job pipeline",
  "tracker:write": "Add & edit applications/notes",
};
export const MCP_URL = `${API_URL}/mcp`;
export interface PersonalAccessToken {
  id:number; label:string; token_prefix:string; scopes:string[];
  created_at:string; expires_at:string|null; revoked_at:string|null; last_used_at:string|null;
}
export interface CreatedPersonalAccessToken extends PersonalAccessToken { token:string }
export interface OAuthClient {
  client_id:string; client_name:string; redirect_uris:string[]; scopes:string[];
  created_at:string; last_used_at:string|null; revoked_at:string|null;
}
export interface AuthorizeRequest {
  request_id:string; client_id:string; client_name:string; redirect_uri:string;
  scopes:string[]; resource:string|null; expires_at:string|null;
}

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) { super(message); this.name = "ApiError"; this.status = status; }
}
export const SESSION_EXPIRED_EVENT = "job-tracker:session-expired";

export async function api<T>(path:string, token?:string|null, options:RequestInit={}):Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: { "Content-Type":"application/json", ...(token ? {Authorization:`Bearer ${token}`} : {}), ...(options.headers||{}) },
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try { const data = await res.json(); msg = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail || data); } catch {}
    if (res.status === 401 && token && typeof window !== "undefined") {
      window.dispatchEvent(new Event(SESSION_EXPIRED_EVENT));
    }
    throw new ApiError(msg, res.status);
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

/* Phase 5 — event-backed analytics */
export interface Ratio { numerator:number; denominator:number; rate:number|null; display:string; status:string }
export interface StaleApplication { application_id:number; job_id:number; title:string; company:{id:number;name:string}|null; stage:string; applied_date:string|null; last_activity_date:string; last_employer_activity_date:string; days_since_employer_activity:number; last_user_activity_date:string; days_since_last_user_activity:number; stale_basis:string; days_stale:number; next_step:string|null; follow_up_due_at:string|null }
export interface AnalyticsOverview {
  today:string; timezone:string; window_days:number|string; stale_days:number;
  cohort_size:number; applied_cohort_size:number; archived_count:number;
  archived_in_window_count?:number;
  by_stage:Record<string,number>;
  current_stage_counts?:Record<string,number>;
  reached_stage_counts?:Record<string,number>;
  response_breakdown?:{
    progressed_to_screening_or_later:number;
    rejected_without_screening:number;
    employer_reply_without_stage_change:number;
    total:number;
  };
  funnel:{stage:string;count:number}[];
  reached_funnel?:{stage:string;count:number}[];
  conversions:Record<string,Ratio>;
  overall_response_rate:Ratio;
  stale_applications:StaleApplication[]; stale_total:number;
  weekly_velocity:{week_start:string;week_end:string;applications_submitted:number}[];
  median_days_to_stage_change:number|null; median_stage_change_sample_size:number; median_stage_change_status:string; median_days_to_first_response:number|null; median_first_response_sample_size:number; median_first_response_status:string; median_sample_size:number; median_status:string;
  work_mode_breakdown:{key:string;count:number;responded:number;response_rate:Ratio}[];
  tag_breakdown:{key:string;count:number;responded:number;response_rate:Ratio}[];
  methodology:string;
}

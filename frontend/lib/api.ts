export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "https://job-tracker-api-n9h5.onrender.com").replace(/\/$/, "");
export type Status = "saved"|"applied"|"screening"|"interview"|"offer"|"rejected"|"accepted";
export const STATUSES: Status[] = ["saved","applied","screening","interview","offer","rejected","accepted"];
export interface User { id:number; email:string; full_name:string|null; created_at:string }
export interface Company { id:number; name:string; website:string|null; location:string|null; created_at:string }
export interface Job { id:number; user_id:number; company_id:number|null; title:string; location:string|null; salary_min:number|null; salary_max:number|null; source_url:string|null; deadline:string|null; created_at:string; company:Company|null }
export interface Application { id:number; job_id:number; status:Status; applied_at:string|null; next_step:string|null; created_at:string; updated_at:string; job:Job|null }
export interface Stats { total_jobs:number; total_companies:number; total_applications:number; by_status:Record<string,number>; upcoming_deadlines_7d:number }
export interface Page<T> { items:T[]; total:number; skip:number; limit:number }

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

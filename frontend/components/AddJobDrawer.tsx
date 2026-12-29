"use client";
import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from "react";
import type { Company, Status } from "../lib/api";
import { STATUSES } from "../lib/api";
import { STAGE_LABEL, todayISO } from "../lib/utils";
import { Icon, Spinner, icons } from "./ui";

export interface JobFormState {
  title: string; companyName: string; companyWebsite: string; location: string;
  workMode: string; stage: Status; appliedAt: string; deadline: string;
  salaryMin: string; salaryMax: string; currency: string; tags: string[];
  nextStep: string; reminder: string; sourceUrl: string; notes: string;
  industry: string; jobFunction: string;
}
export const EMPTY_JOB_FORM: JobFormState = {
  title: "", companyName: "", companyWebsite: "", location: "", workMode: "On-site",
  stage: "saved", appliedAt: "", deadline: "", salaryMin: "", salaryMax: "",
  currency: "BDT", tags: [], nextStep: "", reminder: "", sourceUrl: "", notes: "",
  industry: "", jobFunction: "",
};

export default function AddJobDrawer({ initial, editing, companies, saving, onClose, onSave, industries = [], functions = [] }: {
  initial: JobFormState; editing: boolean; companies: Company[]; saving: boolean;
  industries?: string[]; functions?: string[];
  onClose: () => void; onSave: (form: JobFormState, addAnother: boolean) => Promise<boolean>;
}) {
  const [form, setForm] = useState<JobFormState>(initial);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [tagInput, setTagInput] = useState("");
  const [pasteUrl, setPasteUrl] = useState("");
  const panelRef = useRef<HTMLElement>(null);
  const set = (patch: Partial<JobFormState>) => setForm((f) => ({ ...f, ...patch }));

  useEffect(() => { setForm(initial); setErrors({}); }, [initial]);

  /* Focus trap + Escape */
  useEffect(() => {
    const panel = panelRef.current;
    const prev = document.activeElement as HTMLElement | null;
    panel?.querySelector<HTMLInputElement>("[data-autofocus]")?.focus();
    const onKey = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape") { e.preventDefault(); onClose(); }
      if (e.key === "Tab" && panel) {
        const focusables = [...panel.querySelectorAll<HTMLElement>('button, input, select, textarea, a[href], [tabindex]:not([tabindex="-1"])')]
          .filter((el) => !el.hasAttribute("disabled") && el.offsetParent !== null);
        if (!focusables.length) return;
        const first = focusables[0], last = focusables[focusables.length - 1];
        if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
      }
    };
    document.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("keydown", onKey); document.body.style.overflow = ""; prev?.focus?.(); };
  }, [onClose]);

  function validate(): boolean {
    const e: Record<string, string> = {};
    if (!form.title.trim()) e.title = "Role title is required.";
    if (!form.companyName.trim()) e.companyName = "Company is required.";
    if (form.companyWebsite && !/^https?:\/\/\S+\.\S+/.test(form.companyWebsite)) e.companyWebsite = "Enter a valid URL (https://...).";
    if (form.sourceUrl && !/^https?:\/\/\S+\.\S+/.test(form.sourceUrl)) e.sourceUrl = "Enter a valid URL (https://...).";
    const min = Number(form.salaryMin), max = Number(form.salaryMax);
    if (form.salaryMin && (Number.isNaN(min) || min < 0)) e.salaryMin = "Enter a valid amount.";
    if (form.salaryMax && (Number.isNaN(max) || max < 0)) e.salaryMax = "Enter a valid amount.";
    if (form.salaryMin && form.salaryMax && max < min) e.salaryMax = "Max must be at least min.";
    if (form.appliedAt && form.deadline && form.deadline < form.appliedAt) e.deadline = "Deadline is before applied date.";
    setErrors(e);
    return Object.keys(e).length === 0;
  }

  async function submit(addAnother: boolean) {
    if (!validate()) return;
    const ok = await onSave(form, addAnother);
    if (ok && addAnother) { setForm({ ...EMPTY_JOB_FORM, stage: form.stage }); setErrors({}); }
  }
  const onSubmit = (e: FormEvent) => { e.preventDefault(); void submit(false); };

  function applyPaste() {
    const url = pasteUrl.trim();
    if (!url) return;
    const patch: Partial<JobFormState> = { sourceUrl: url };
    try {
      const host = new URL(url).hostname.replace(/^www\./, "");
      const name = host.split(".")[0];
      if (!form.companyName && name) patch.companyName = name.charAt(0).toUpperCase() + name.slice(1);
      if (!form.companyWebsite) patch.companyWebsite = `https://${host}`;
    } catch { setErrors((e) => ({ ...e, paste: "That does not look like a valid URL." })); return; }
    set(patch); setPasteUrl("");
  }
  function addTags(values: string[]) {
    const next = [...form.tags];
    for (const raw of values) {
      const t = raw.trim().replace(/,$/, "");
      if (t && !next.some((x) => x.toLowerCase() === t.toLowerCase())) next.push(t);
    }
    if (next.length !== form.tags.length) set({ tags: next });
  }
  function addTag() { addTags([tagInput]); setTagInput(""); }
  const tagKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" || e.key === ",") { e.preventDefault(); addTag(); }
    if (e.key === "Backspace" && !tagInput && form.tags.length) set({ tags: form.tags.slice(0, -1) });
  };
  const err = (k: string) => errors[k] ? <span className="fieldError" role="alert">{errors[k]}</span> : null;
  const dateChips = (field: "appliedAt" | "deadline") => (
    <div className="chipBtnRow">
      {[["Today", 0], ["Tomorrow", 1], ["+7 days", 7]].map(([label, add]) => (
        <button key={label as string} type="button" className="chipBtn" onClick={() => set({ [field]: todayISO(add as number) })}>{label}</button>
      ))}
    </div>
  );

  return (
    <div className="scrim" onClick={onClose}>
      <aside className="drawer" role="dialog" aria-modal="true" aria-label={editing ? "Edit job" : "Add new job"}
        ref={panelRef} onClick={(e) => e.stopPropagation()}>
        <div className="drawerHead">
          <div>
            <h2>{editing ? "Edit job" : "Add new job"}</h2>
            <p className="sub">{editing ? "Update the role and its pipeline stage." : "Add a role straight into your pipeline."}</p>
          </div>
          <button type="button" className="iconBtn" aria-label="Close" onClick={onClose}><Icon d={icons.x} /></button>
        </div>

        <form className="drawerForm" onSubmit={onSubmit} noValidate>
          <div className="drawerBody">
            {!editing && (
              <div className="pasteBar">
                <label htmlFor="pasteUrl">Quick paste URL</label>
                <div className="pasteRow">
                  <span className="inputWrap">
                    <span className="inputIcon" aria-hidden="true"><Icon d={icons.external} size={15} /></span>
                    <input id="pasteUrl" placeholder="Paste a job posting link to prefill company + source"
                      value={pasteUrl} onChange={(e) => setPasteUrl(e.target.value)} aria-describedby="pasteHint"
                      onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); applyPaste(); } }} />
                    {pasteUrl && <button type="button" className="inputClear" aria-label="Clear pasted link" onClick={() => setPasteUrl("")}><Icon d={icons.x} size={13} /></button>}
                  </span>
                  <button type="button" className="btn quiet" onClick={applyPaste}>Use link</button>
                </div>
                <span className="fieldHint" id="pasteHint">Prefills company, website and source from the link. Nothing is fetched.</span>
                {err("paste")}
              </div>
            )}

            <div className="formGrid">
              <h3 className="formSection span2">Role</h3>
              <label className="span2"><span className="labelRow">Role title <span className="req" aria-hidden="true">*</span></span>
                <input autoFocus data-autofocus value={form.title} aria-invalid={!!errors.title} placeholder="e.g. JavaScript/TypeScript Developer"
                  onChange={(e) => set({ title: e.target.value })} />{err("title")}
              </label>
              <label><span className="labelRow">Company <span className="req" aria-hidden="true">*</span></span>
                <input value={form.companyName} aria-invalid={!!errors.companyName} placeholder="Company name" list="company-list"
                  aria-describedby="companyHint" onChange={(e) => set({ companyName: e.target.value })} />
                <datalist id="company-list">{companies.map((c) => <option key={c.id} value={c.name} />)}</datalist>
                {errors.companyName ? err("companyName") : <span className="fieldHint" id="companyHint">Start typing to reuse a saved company.</span>}
              </label>
              <label><span className="labelRow">Company website <span className="opt">Optional</span></span>
                <span className="inputWrap">
                  <span className="inputIcon" aria-hidden="true"><Icon d={icons.globe} size={15} /></span>
                  <input value={form.companyWebsite} aria-invalid={!!errors.companyWebsite} placeholder="https://company.com" inputMode="url"
                    onChange={(e) => set({ companyWebsite: e.target.value })} />
                </span>{err("companyWebsite")}
              </label>
              <label>Location
                <span className="inputWrap">
                  <span className="inputIcon" aria-hidden="true"><Icon d={icons.pin} size={15} /></span>
                  <input value={form.location} placeholder="Mirpur DOHS, Dhaka" onChange={(e) => set({ location: e.target.value })} />
                </span>
              </label>
              <label>Industry
                <input value={form.industry} placeholder="Not specified" list="industry-list" maxLength={120}
                  onChange={(e) => set({ industry: e.target.value })} />
                <datalist id="industry-list">{industries.map((v) => <option key={v} value={v} />)}</datalist>
              </label>
              <label>Job function
                <input value={form.jobFunction} placeholder="Not specified" list="function-list" maxLength={120}
                  onChange={(e) => set({ jobFunction: e.target.value })} />
                <datalist id="function-list">{functions.map((v) => <option key={v} value={v} />)}</datalist>
              </label>
              <div className="field">
                <span className="fieldLabel">Work mode</span>
                <div className="segmented" role="group" aria-label="Work mode">
                  {["On-site", "Hybrid", "Remote"].map((m) => (
                    <button key={m} type="button" aria-pressed={form.workMode === m}
                      className={form.workMode === m ? "active" : ""} onClick={() => set({ workMode: m })}>{m}</button>
                  ))}
                </div>
              </div>
              <h3 className="formSection span2">Pipeline</h3>
              <div className="field span2">
                <span className="fieldLabel">Pipeline stage</span>
                <div className="stagePills" role="group" aria-label="Pipeline stage">
                  {STATUSES.filter((s) => s !== "accepted").map((s) => (
                    <button key={s} type="button" aria-pressed={form.stage === s}
                      className={`pill st-${s} pillBtn ${form.stage === s ? "selected" : ""}`}
                      onClick={() => set({ stage: s, appliedAt: s !== "saved" && !form.appliedAt ? todayISO() : form.appliedAt })}>
                      <span className="dot" aria-hidden="true" />{STAGE_LABEL[s]}
                    </button>
                  ))}
                </div>
              </div>
              <label>Applied date
                <input type="date" className="mono" value={form.appliedAt} onChange={(e) => set({ appliedAt: e.target.value })} />
                {dateChips("appliedAt")}
              </label>
              <label>Deadline
                <input type="date" className="mono" value={form.deadline} aria-invalid={!!errors.deadline} onChange={(e) => set({ deadline: e.target.value })} />
                {dateChips("deadline")}{err("deadline")}
              </label>
              <h3 className="formSection span2">Compensation</h3>
              <label>Salary min
                <span className="inputWrap">
                  <input type="number" min="0" inputMode="numeric" className="mono hasSuffix" value={form.salaryMin} aria-invalid={!!errors.salaryMin}
                    placeholder="15,000" onChange={(e) => set({ salaryMin: e.target.value })} />
                  <span className="inputSuffix" aria-hidden="true">{form.currency}</span>
                </span>{err("salaryMin")}
              </label>
              <div className="salaryMaxRow">
                <label>Salary max
                  <span className="inputWrap">
                    <input type="number" min="0" inputMode="numeric" className="mono hasSuffix" value={form.salaryMax} aria-invalid={!!errors.salaryMax}
                      placeholder="30,000" onChange={(e) => set({ salaryMax: e.target.value })} />
                    <span className="inputSuffix" aria-hidden="true">{form.currency}</span>
                  </span>{err("salaryMax")}
                </label>
                <label>Currency
                  <select value={form.currency} onChange={(e) => set({ currency: e.target.value })} aria-label="Currency">
                    <option>BDT</option><option>USD</option><option>EUR</option>
                  </select>
                </label>
              </div>
              <h3 className="formSection span2">Tracking</h3>
              <div className="field span2">
                <span className="fieldLabel">Tech stack / tags</span>
                <div className="tagInput">
                  {form.tags.map((t) => (
                    <span className="chip tech" key={t}>{t}
                      <button type="button" aria-label={`Remove ${t}`} onClick={() => set({ tags: form.tags.filter((x) => x !== t) })}><Icon d={icons.x} size={11} /></button>
                    </span>
                  ))}
                  <input value={tagInput} placeholder={form.tags.length ? "Add more…" : "Type and press Enter"} aria-label="Add tag"
                    aria-describedby="tagHint"
                    onChange={(e) => setTagInput(e.target.value)} onKeyDown={tagKey} onBlur={addTag}
                    onPaste={(e) => {
                      const text = e.clipboardData.getData("text");
                      if (/[,\n]/.test(text)) { e.preventDefault(); addTags(text.split(/[,\n]/)); setTagInput(""); }
                    }} />
                </div>
                <span className="fieldHint" id="tagHint">Enter or comma adds a tag. Paste a comma list to add many at once.</span>
              </div>
              <label>Next action
                <input value={form.nextStep} placeholder="e.g. Wait for reply / interview call" onChange={(e) => set({ nextStep: e.target.value })} />
              </label>
              <label>Follow-up date
                <input type="date" className="mono" value={form.reminder} onChange={(e) => set({ reminder: e.target.value })} />
              </label>
              <label className="span2"><span className="labelRow">Job posting URL <span className="opt">Optional</span></span>
                <span className="inputWrap">
                  <span className="inputIcon" aria-hidden="true"><Icon d={icons.external} size={15} /></span>
                  <input value={form.sourceUrl} aria-invalid={!!errors.sourceUrl} placeholder="https://example.com/jobs/role" inputMode="url"
                    onChange={(e) => set({ sourceUrl: e.target.value })} />
                  {form.sourceUrl && <button type="button" className="inputClear" aria-label="Clear job posting URL" onClick={() => set({ sourceUrl: "" })}><Icon d={icons.x} size={13} /></button>}
                </span>{err("sourceUrl")}
              </label>
              <label className="span2"><span className="labelRow">Job description <span className="opt">Optional</span></span>
                <textarea rows={4} value={form.notes} placeholder="Role requirements and posting details..."
                  onChange={(e) => set({ notes: e.target.value })} />
                {form.notes.length > 0 && <span className="fieldHint fieldCount mono">{form.notes.length} characters</span>}
              </label>
            </div>
          </div>
          <div className="drawerFoot">
            <button type="button" className="btn quiet" onClick={onClose}>Cancel</button>
            <span className="footSpacer" />
            {!editing && <button type="button" className="btn quiet" disabled={saving} onClick={() => void submit(true)}>Save &amp; add another</button>}
            <button type="submit" className="btn primary" disabled={saving}>
              {saving ? <><Spinner />Saving</> : editing ? "Save changes" : "Save job"}
            </button>
          </div>
        </form>
      </aside>
    </div>
  );
}

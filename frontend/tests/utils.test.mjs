import assert from "node:assert/strict";
import { companyInitials, deadlineInfo, fmtDate, fmtDateShort, parseDateOnly, relDays } from "../lib/utils.ts";

// Production API shape: date-only strings (backend Date columns).
assert.equal(fmtDateShort("2026-12-26"), "26 Dec");
assert.equal(fmtDate("2026-12-26"), "26 Dec 2026");
// Full ISO timestamps must not become "Invalid Date" (mock/seed shape).
assert.equal(fmtDateShort("2026-12-26T10:30:00.000Z"), "26 Dec");
assert.equal(fmtDate("2026-12-26T00:00:00"), "26 Dec 2026");
// Unparseable / impossible dates are omitted, never rendered as Invalid Date.
for (const bad of ["", "not-a-date", "26/12/2026", "2026-02-31", "2026-13-01", null, undefined]) {
  assert.equal(parseDateOnly(bad), null, `parseDateOnly(${bad})`);
  if (typeof bad === "string") {
    assert.equal(fmtDateShort(bad), "");
    assert.equal(fmtDate(bad), "");
    assert.ok(Number.isNaN(relDays(bad)));
    assert.equal(deadlineInfo(bad), null);
  }
}
assert.equal(relDays(new Date().toISOString().slice(0, 10)) >= -1, true);
// Company initials: first letters of first two words, camelCase humps for
// single words, legal suffixes dropped — never a plain slice(0, 2).
assert.equal(companyInitials("Nagorik Technologies"), "NT");
assert.equal(companyInitials("Innjoy Technology Ltd."), "IT");
assert.equal(companyInitials("Sample Studio"), "SS");
assert.equal(companyInitials("WorkSprout"), "WS");
assert.equal(companyInitials("GoInnovior"), "GI");
assert.equal(companyInitials("Riseup Labs"), "RL");
assert.equal(companyInitials("Acme Ltd"), "AC");
assert.equal(companyInitials(""), "?");
console.log("utils date + initials tests passed");

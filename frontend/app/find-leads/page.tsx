"use client";

import { useEffect, useMemo, useState } from "react";
import { Search, Upload, UserPlus, Linkedin, MailSearch, CheckCircle2, FileSpreadsheet, Building2, Target } from "lucide-react";
import Shell from "@/components/Shell";
import { api } from "@/lib/api";

type Prospect = {
  first_name: string;
  last_name: string;
  email: string | null;
  job_title?: string | null;
  company: string;
  industry?: string | null;
  company_size?: string | null;
  website?: string | null;
  location?: string | null;
  linkedin_url?: string | null;
  confidence?: number | null;
  source?: string;
  notes?: string | null;
  annual_revenue?: string | null;
  quarterly_revenue?: string | null;
  market_share?: string | null;
};

type ImportResult = { created: number; skipped: number; details: string[] };
type Tab = "hunter" | "apollo" | "csv";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

// ---------- CSV helpers ----------
function parseCSV(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let cell = "";
  let inQuotes = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (inQuotes) {
      if (c === '"') {
        if (text[i + 1] === '"') { cell += '"'; i++; } else inQuotes = false;
      } else cell += c;
    } else if (c === '"') inQuotes = true;
    else if (c === ",") { row.push(cell); cell = ""; }
    else if (c === "\n" || c === "\r") {
      if (c === "\r" && text[i + 1] === "\n") i++;
      row.push(cell); cell = "";
      if (row.some((x) => x.trim() !== "")) rows.push(row);
      row = [];
    } else cell += c;
  }
  row.push(cell);
  if (row.some((x) => x.trim() !== "")) rows.push(row);
  return rows;
}

const HEADER_MAP: Record<string, keyof Prospect | "full_name"> = {
  "first name": "first_name", firstname: "first_name", first_name: "first_name", "given name": "first_name",
  "last name": "last_name", lastname: "last_name", last_name: "last_name", surname: "last_name",
  name: "full_name", "full name": "full_name", full_name: "full_name",
  email: "email", "email address": "email", "e-mail": "email", "work email": "email", email_address: "email",
  company: "company", "company name": "company", organization: "company", "organization name": "company", account: "company",
  title: "job_title", "job title": "job_title", position: "job_title", job_title: "job_title", role: "job_title",
  industry: "industry",
  "company size": "company_size", employees: "company_size", "# employees": "company_size", company_size: "company_size", headcount: "company_size",
  website: "website", "company website": "website", domain: "website", url: "website",
  location: "location", city: "location", country: "location",
  linkedin: "linkedin_url", "linkedin url": "linkedin_url", "person linkedin url": "linkedin_url", "linkedin profile": "linkedin_url", profile: "linkedin_url",
  notes: "notes", note: "notes",
  revenue: "annual_revenue", "annual revenue": "annual_revenue", "company revenue": "annual_revenue", annual_revenue: "annual_revenue",
  "market share": "market_share", market_share: "market_share",
  "quarterly revenue": "quarterly_revenue", quarterly_revenue: "quarterly_revenue", "revenue last 6 quarters": "quarterly_revenue",
};

function csvToProspects(text: string): Prospect[] {
  const rows = parseCSV(text.replace(/^﻿/, ""));
  if (rows.length < 2) return [];
  const headers = rows[0].map((h) => HEADER_MAP[h.trim().toLowerCase()]);
  return rows.slice(1).map((r) => {
    const p: Prospect = { first_name: "", last_name: "", email: "", company: "", source: "CSV import" };
    headers.forEach((key, idx) => {
      const val = (r[idx] || "").trim();
      if (!key || !val) return;
      if (key === "full_name") {
        const parts = val.split(/\s+/);
        if (!p.first_name) p.first_name = parts[0];
        if (!p.last_name) p.last_name = parts.slice(1).join(" ");
      } else if (key === "location" && p.location) {
        p.location = `${p.location}, ${val}`;
      } else {
        (p as Record<string, unknown>)[key] = val;
      }
    });
    return p;
  });
}

// ---------- Page ----------
export default function FindLeadsPage() {
  const [tab, setTab] = useState<Tab>("hunter");
  const [status, setStatus] = useState<{ hunter: boolean; apollo: boolean } | null>(null);
  const [results, setResults] = useState<Prospect[]>([]);
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [err, setErr] = useState("");
  const [info, setInfo] = useState("");
  const [loading, setLoading] = useState(false);
  const [importing, setImporting] = useState(false);
  const [importResult, setImportResult] = useState<ImportResult | null>(null);
  const [finding, setFinding] = useState<number | null>(null);

  // Hunter
  const [domain, setDomain] = useState("");
  // Apollo
  const [titles, setTitles] = useState("");
  const [locations, setLocations] = useState("");
  const [domains, setDomains] = useState("");
  const [keywords, setKeywords] = useState("");
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState<number | null>(null);

  useEffect(() => {
    api<{ hunter: boolean; apollo: boolean }>("/prospects/status").then(setStatus).catch(() => setStatus(null));
  }, []);

  function reset(newResults: Prospect[]) {
    setResults(newResults);
    setSelected(new Set(newResults.map((p, i) => (p.email && EMAIL_RE.test(p.email) ? i : -1)).filter((i) => i >= 0)));
    setImportResult(null);
  }

  function switchTab(t: Tab) {
    setTab(t);
    setErr("");
    setInfo("");
    reset([]);
    setTotal(null);
  }

  async function runHunter() {
    if (!domain.trim()) return setErr("Enter a company website domain, e.g. stripe.com");
    setLoading(true); setErr(""); setInfo("");
    try {
      const res = await api<{ company: string; results: Prospect[] }>(`/prospects/hunter?domain=${encodeURIComponent(domain.trim())}&limit=25`);
      reset(res.results);
      setInfo(res.results.length ? `Found ${res.results.length} people at ${res.company}.` : `No public contacts found for ${res.company}.`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Search failed");
    } finally { setLoading(false); }
  }

  const split = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);

  async function runApollo(p = 1) {
    if (!titles.trim() && !domains.trim() && !keywords.trim() && !locations.trim())
      return setErr("Add at least one filter: job titles, company domains, location or keywords.");
    setLoading(true); setErr(""); setInfo("");
    try {
      const res = await api<{ results: Prospect[]; total: number | null; page: number }>("/prospects/apollo", {
        method: "POST",
        body: JSON.stringify({ titles: split(titles), locations: split(locations), domains: split(domains), keywords, page: p, per_page: 25 }),
      });
      reset(res.results);
      setPage(res.page);
      setTotal(res.total);
      setInfo(res.results.length ? `Showing ${res.results.length} people${res.total ? ` of ${res.total.toLocaleString()}` : ""}. Apollo's free search hides emails — use "Find email" or type one in.` : "No people matched these filters.");
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Search failed");
    } finally { setLoading(false); }
  }

  async function onCSV(file: File | undefined) {
    if (!file) return;
    setErr(""); setInfo("");
    const text = await file.text();
    const rows = csvToProspects(text);
    if (!rows.length) return setErr("Couldn't read any rows. The first line must be column headers (e.g. First Name, Last Name, Email, Company, Title).");
    reset(rows);
    const ok = rows.filter((r) => r.email && EMAIL_RE.test(r.email)).length;
    setInfo(`Loaded ${rows.length} rows from ${file.name} — ${ok} have a valid email and are ready to import.`);
  }

  async function findEmail(i: number) {
    const p = results[i];
    const dom = (p.website || "").replace(/^https?:\/\//, "").replace(/^www\./, "").split("/")[0];
    if (!dom) return setErr(`No company website known for ${p.first_name} — type the email in manually.`);
    if (!status?.hunter) return setErr("Finding emails uses Hunter.io — add your Hunter key with setup_lead_sources.bat first.");
    setFinding(i); setErr("");
    try {
      const res = await api<{ email: string }>(
        `/prospects/hunter/email?domain=${encodeURIComponent(dom)}&first_name=${encodeURIComponent(p.first_name)}&last_name=${encodeURIComponent(p.last_name)}`
      );
      updateEmail(i, res.email);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Couldn't find email");
    } finally { setFinding(null); }
  }

  function updateEmail(i: number, email: string) {
    setResults((prev) => prev.map((p, idx) => (idx === i ? { ...p, email } : p)));
    setSelected((prev) => {
      const n = new Set(prev);
      if (EMAIL_RE.test(email)) n.add(i); else n.delete(i);
      return n;
    });
  }

  function toggle(i: number) {
    setSelected((prev) => {
      const n = new Set(prev);
      if (n.has(i)) n.delete(i); else n.add(i);
      return n;
    });
  }

  const importable = useMemo(() => [...selected].filter((i) => results[i]?.email && EMAIL_RE.test(results[i].email!)), [selected, results]);

  async function importSelected() {
    if (!importable.length) return setErr("Select at least one person with a valid email.");
    setImporting(true); setErr("");
    try {
      const res = await api<ImportResult>("/leads/bulk", {
        method: "POST",
        body: JSON.stringify({ leads: importable.map((i) => results[i]) }),
      });
      setImportResult(res);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Import failed");
    } finally { setImporting(false); }
  }

  const keyMissing = (tab === "hunter" && status && !status.hunter) || (tab === "apollo" && status && !status.apollo);

  return (
    <Shell>
      <div className="page">
        <div className="pagehead">
          <div>
            <h1>Find Leads</h1>
            <p className="muted">Discover decision-makers with Hunter.io or Apollo.io, or import a CSV export (e.g. from LinkedIn Sales Navigator), then add them to your leads in one click.</p>
          </div>
        </div>

        <div className="source-tabs" role="tablist" aria-label="Lead source">
          {([
            { id: "hunter", title: "Hunter.io", sub: "Find people by company website", icon: Building2, connected: status?.hunter },
            { id: "apollo", title: "Apollo.io", sub: "Search by job title & location", icon: Target, connected: status?.apollo },
            { id: "csv", title: "CSV Import", sub: "Upload a Sales Navigator / Excel export", icon: FileSpreadsheet, connected: true },
          ] as const).map(({ id, title, sub, icon: Icon, connected }) => (
            <button
              key={id}
              type="button"
              role="tab"
              aria-selected={tab === id}
              className={`source-tab ${tab === id ? "active" : ""}`}
              onClick={() => switchTab(id)}
            >
              <span className="source-tab-icon"><Icon size={20} /></span>
              <span className="source-tab-text">
                <span className="source-tab-title">
                  {title}
                  {id === "csv" ? (
                    <span className="source-badge neutral">No key needed</span>
                  ) : status === null ? null : connected ? (
                    <span className="source-badge ok">● Connected</span>
                  ) : (
                    <span className="source-badge off">Not set up</span>
                  )}
                </span>
                <span className="source-tab-sub">{sub}</span>
              </span>
            </button>
          ))}
        </div>

        {keyMissing && (
          <div className="error" style={{ background: "#FFFBEB", borderColor: "#FDE68A", color: "#92400E" }}>
            {tab === "hunter" ? "Hunter.io" : "Apollo.io"} isn&apos;t connected yet. Create a free account, copy your API key, then double-click <b>setup_lead_sources.bat</b> in your project folder and paste it in.
          </div>
        )}
        {err && <div className="error">{err}</div>}

        <div className="card" style={{ marginBottom: 18 }}>
          {tab === "hunter" && (
            <form onSubmit={(e) => { e.preventDefault(); runHunter(); }} style={{ display: "flex", gap: 12, alignItems: "flex-end", flexWrap: "wrap" }}>
              <div className="field" style={{ flex: 1, minWidth: 260 }}>
                <label>Company website domain</label>
                <input value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="e.g. stripe.com or hubspot.com" />
              </div>
              <button className="btn" type="submit" disabled={loading}><Search size={16} />{loading ? "Searching…" : "Find people"}</button>
            </form>
          )}

          {tab === "apollo" && (
            <form onSubmit={(e) => { e.preventDefault(); runApollo(1); }}>
              <div className="formgrid">
                <div className="field"><label>Job titles (comma-separated)</label><input value={titles} onChange={(e) => setTitles(e.target.value)} placeholder="Head of Sales, VP Marketing" /></div>
                <div className="field"><label>Locations</label><input value={locations} onChange={(e) => setLocations(e.target.value)} placeholder="Bangalore, India" /></div>
                <div className="field"><label>Company domains (optional)</label><input value={domains} onChange={(e) => setDomains(e.target.value)} placeholder="freshworks.com, zoho.com" /></div>
                <div className="field"><label>Keywords (optional)</label><input value={keywords} onChange={(e) => setKeywords(e.target.value)} placeholder="SaaS, logistics" /></div>
              </div>
              <div style={{ display: "flex", gap: 10, marginTop: 14 }}>
                <button className="btn" type="submit" disabled={loading}><Search size={16} />{loading ? "Searching…" : "Search Apollo"}</button>
                {results.length > 0 && (
                  <>
                    <button className="btn secondary" type="button" disabled={loading || page <= 1} onClick={() => runApollo(page - 1)}>← Prev</button>
                    <button className="btn secondary" type="button" disabled={loading || (total !== null && page * 25 >= total)} onClick={() => runApollo(page + 1)}>Next →</button>
                    <span className="muted" style={{ alignSelf: "center", fontSize: 13 }}>Page {page}</span>
                  </>
                )}
              </div>
            </form>
          )}

          {tab === "csv" && (
            <div>
              <label className="btn" style={{ cursor: "pointer", display: "inline-flex" }}>
                <Upload size={16} /> Choose CSV file
                <input type="file" accept=".csv,text/csv" style={{ display: "none" }} onChange={(e) => { onCSV(e.target.files?.[0]); e.target.value = ""; }} />
              </label>
              <p className="muted" style={{ marginTop: 12, fontSize: 13, lineHeight: 1.6 }}>
                <FileSpreadsheet size={14} style={{ verticalAlign: "-2px" }} /> The first row must be headers. Recognised columns: <b>First Name, Last Name</b> (or <b>Name</b>), <b>Email</b>, <b>Company</b>, <b>Title</b>, Industry, Company Size, Website, Location, LinkedIn URL, Notes. Exports from LinkedIn Sales Navigator, Apollo, Hunter and Excel work as-is.
              </p>
            </div>
          )}
        </div>

        {info && <p className="muted" style={{ marginBottom: 12 }}>{info}</p>}

        {importResult && (
          <div className="card" style={{ marginBottom: 18, background: "#ECFDF5", borderColor: "#A7F3D0" }}>
            <b style={{ color: "#047857", display: "flex", alignItems: "center", gap: 8 }}>
              <CheckCircle2 size={18} /> Imported {importResult.created} lead{importResult.created === 1 ? "" : "s"}
              {importResult.skipped ? `, skipped ${importResult.skipped}` : ""}.
            </b>
            {importResult.details.length > 0 && (
              <ul style={{ margin: "8px 0 0 18px", fontSize: 13, color: "#475569" }}>
                {importResult.details.slice(0, 8).map((d) => <li key={d}>{d}</li>)}
              </ul>
            )}
            <a href="/leads" style={{ display: "inline-block", marginTop: 10, fontWeight: 600, color: "var(--primary)" }}>Go to Leads →</a>
          </div>
        )}

        {results.length > 0 && (
          <div className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
              <b>{results.length} people · {importable.length} selected</b>
              <button className="btn" type="button" onClick={importSelected} disabled={importing || !importable.length}>
                <UserPlus size={16} />{importing ? "Importing…" : `Import ${importable.length} to Leads`}
              </button>
            </div>
            <div className="tablewrap">
              <table className="table">
                <thead>
                  <tr>
                    <th style={{ width: 36 }}>
                      <input
                        type="checkbox"
                        checked={importable.length > 0 && importable.length === results.filter((r) => r.email && EMAIL_RE.test(r.email)).length}
                        onChange={(e) => setSelected(e.target.checked ? new Set(results.map((r, i) => (r.email && EMAIL_RE.test(r.email) ? i : -1)).filter((i) => i >= 0)) : new Set())}
                      />
                    </th>
                    <th>Name</th>
                    <th>Title</th>
                    <th>Company</th>
                    <th>Email</th>
                    <th>Location</th>
                  </tr>
                </thead>
                <tbody>
                  {results.map((p, i) => {
                    const valid = !!p.email && EMAIL_RE.test(p.email);
                    return (
                      <tr key={i}>
                        <td><input type="checkbox" checked={selected.has(i)} disabled={!valid} onChange={() => toggle(i)} /></td>
                        <td>
                          <div style={{ fontWeight: 600 }}>{`${p.first_name} ${p.last_name}`.trim() || "—"}</div>
                          {p.linkedin_url && (
                            <a href={p.linkedin_url.startsWith("http") ? p.linkedin_url : `https://${p.linkedin_url}`} target="_blank" rel="noreferrer" style={{ fontSize: 12, color: "#0A66C2", display: "inline-flex", alignItems: "center", gap: 4 }}>
                              <Linkedin size={12} /> LinkedIn
                            </a>
                          )}
                        </td>
                        <td>{p.job_title || "—"}</td>
                        <td>
                          <div>{p.company || "—"}</div>
                          {p.website && <div style={{ fontSize: 12, color: "#94A3B8" }}>{p.website}</div>}
                        </td>
                        <td style={{ minWidth: 230 }}>
                          {tab === "hunter" ? (
                            <>
                              <div>{p.email}</div>
                              {p.confidence != null && <div style={{ fontSize: 12, color: "#94A3B8" }}>{p.confidence}% confidence</div>}
                            </>
                          ) : (
                            <div style={{ display: "flex", gap: 6 }}>
                              <input
                                value={p.email || ""}
                                onChange={(e) => updateEmail(i, e.target.value)}
                                placeholder="email needed"
                                style={{ flex: 1, padding: "6px 8px", fontSize: 13, border: `1px solid ${valid ? "#CBD5E1" : "#FCA5A5"}`, borderRadius: 8 }}
                              />
                              {tab === "apollo" && !valid && (
                                <button className="btn secondary" type="button" style={{ padding: "4px 8px", fontSize: 12 }} disabled={finding === i} onClick={() => findEmail(i)} title="Look up this person's email with Hunter.io">
                                  <MailSearch size={13} />{finding === i ? "…" : "Find"}
                                </button>
                              )}
                            </div>
                          )}
                        </td>
                        <td>{p.location || "—"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>
    </Shell>
  );
}

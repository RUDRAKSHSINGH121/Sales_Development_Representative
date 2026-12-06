"use client";

import { useEffect, useState } from "react";
import { TrendingUp, TrendingDown, Minus, Pencil, Save, X } from "lucide-react";
import { api } from "@/lib/api";
import type { Lead } from "@/types";

const MULT: Record<string, number> = { k: 1e3, m: 1e6, mn: 1e6, b: 1e9, bn: 1e9, l: 1e5, lakh: 1e5, lac: 1e5, cr: 1e7, crore: 1e7 };

export function parseMoney(v?: string | null): number | null {
  if (!v) return null;
  const m = v.toLowerCase().replace(/,/g, "").match(/(-?\d+(?:\.\d+)?)\s*([a-z]+)?/);
  if (!m) return null;
  return parseFloat(m[1]) * (MULT[m[2] || ""] ?? 1);
}

function fmtLike(value: number, sample: string): string {
  const m = sample.trim().match(/^([^\d\-.]*)\s*-?[\d,.]+\s*([A-Za-z]+)?/);
  const symbol = (m?.[1] || "").trim();
  const unit = m?.[2] || "";
  const mult = MULT[unit.toLowerCase()];
  if (mult) return `${symbol}${(value / mult).toLocaleString(undefined, { maximumFractionDigits: 1 })} ${unit}`;
  for (const [size, suf] of [[1e9, "B"], [1e6, "M"], [1e3, "K"]] as const)
    if (Math.abs(value) >= size) return `${symbol}${(value / size).toFixed(1)}${suf}`;
  return `${symbol}${value.toFixed(0)}`;
}

const QLABELS = ["Q-6 (oldest)", "Q-5", "Q-4", "Q-3", "Q-2", "Q-1 (latest)"];

export default function FinancialsCard({ lead, onSaved }: { lead: Lead; onSaved: (l: Lead) => void }) {
  const [editing, setEditing] = useState(false);
  const [annual, setAnnual] = useState("");
  const [share, setShare] = useState("");
  const [quarters, setQuarters] = useState<string[]>(Array(6).fill(""));
  const [saving, setSaving] = useState(false);
  const [err, setErr] = useState("");

  function reset() {
    setAnnual(lead.annual_revenue || "");
    setShare(lead.market_share || "");
    const q = (lead.quarterly_revenue || "").split(",").map((x) => x.trim());
    setQuarters(Array.from({ length: 6 }, (_, i) => q[i] || ""));
  }
  useEffect(reset, [lead]);

  const qList = (lead.quarterly_revenue || "").split(",").map((x) => x.trim()).filter(Boolean);
  const qNums = qList.map(parseMoney).filter((x): x is number => x !== null);
  const total = qNums.reduce((a, b) => a + b, 0);
  const half = Math.max(1, Math.floor(qNums.length / 2));
  const first = qNums.slice(0, half).reduce((a, b) => a + b, 0) / half;
  const last = qNums.slice(-half).reduce((a, b) => a + b, 0) / half;
  const growth = qNums.length >= 2 && first ? ((last - first) / first) * 100 : null;
  const max = Math.max(...qNums, 1);

  async function save() {
    setSaving(true);
    setErr("");
    try {
      const body = {
        first_name: lead.first_name, last_name: lead.last_name, email: lead.email, company: lead.company,
        job_title: lead.job_title ?? null, industry: lead.industry ?? null, company_size: lead.company_size ?? null,
        website: lead.website ?? null, location: lead.location ?? null, notes: lead.notes ?? null,
        annual_revenue: annual.trim() || null,
        market_share: share.trim() ? (/%$/.test(share.trim()) ? share.trim() : `${share.trim()}%`) : null,
        quarterly_revenue: quarters.some((q) => q.trim()) ? quarters.map((q) => q.trim() || "0").join(", ") : null,
      };
      const updated = await api<Lead>(`/leads/${lead.id}`, { method: "PUT", body: JSON.stringify(body) });
      onSaved({ ...lead, ...updated });
      setEditing(false);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not save");
    } finally {
      setSaving(false);
    }
  }

  const hasData = lead.annual_revenue || lead.market_share || qList.length > 0;

  return (
    <div className="card">
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12 }}>
        <h3 className="card-title" style={{ margin: 0 }}>Company Financials</h3>
        {!editing ? (
          <button type="button" className="btn secondary" style={{ padding: "5px 10px", fontSize: 12.5 }} onClick={() => setEditing(true)}>
            <Pencil size={13} /> {hasData ? "Edit" : "Add"}
          </button>
        ) : (
          <button type="button" className="btn secondary" style={{ padding: "5px 10px", fontSize: 12.5 }} onClick={() => { reset(); setEditing(false); }}>
            <X size={13} /> Cancel
          </button>
        )}
      </div>

      {err && <div className="error">{err}</div>}

      {editing ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div className="formgrid">
            <div className="field"><label>Annual revenue</label><input value={annual} onChange={(e) => setAnnual(e.target.value)} placeholder="$45M or ₹85 Cr" /></div>
            <div className="field"><label>Market share (%)</label><input value={share} onChange={(e) => setShare(e.target.value)} placeholder="7%" /></div>
          </div>
          <div className="field">
            <label>Revenue — last 6 quarters (oldest → latest)</label>
            <div style={{ display: "grid", gridTemplateColumns: "repeat(3, 1fr)", gap: 8 }}>
              {quarters.map((q, i) => (
                <input key={i} value={q} placeholder={QLABELS[i]} aria-label={QLABELS[i]}
                  onChange={(e) => setQuarters((prev) => prev.map((x, j) => (j === i ? e.target.value : x)))} />
              ))}
            </div>
            <span style={{ fontSize: 12, color: "#94A3B8" }}>Use the same unit for each, e.g. 9M, 10M… or 25 Cr, 24 Cr…</span>
          </div>
          <button type="button" className="btn" onClick={save} disabled={saving} style={{ justifyContent: "center" }}>
            <Save size={15} /> {saving ? "Saving…" : "Save financials"}
          </button>
          <span style={{ fontSize: 12, color: "#94A3B8" }}>After saving, click “Re-run AI Qualification” to include these in the score.</span>
        </div>
      ) : !hasData ? (
        <p className="muted" style={{ fontSize: 13 }}>No financial data yet. Add revenue, the last 6 quarters and market share to sharpen AI qualification.</p>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
            <div><div style={{ fontSize: 12, color: "#64748B" }}>Annual revenue</div><b>{lead.annual_revenue || "—"}</b></div>
            <div><div style={{ fontSize: 12, color: "#64748B" }}>Market share</div><b>{lead.market_share || "—"}</b></div>
            {qNums.length > 0 && (
              <div style={{ gridColumn: "span 2" }}>
                <div style={{ fontSize: 12, color: "#64748B" }}>Last {qNums.length} quarters total</div>
                <b>{fmtLike(total, qList[0])}</b>
                {growth !== null && (
                  <span style={{ marginLeft: 8, fontSize: 12.5, fontWeight: 600, color: growth > 2 ? "#047857" : growth < -2 ? "#B91C1C" : "#64748B", display: "inline-flex", alignItems: "center", gap: 3 }}>
                    {growth > 2 ? <TrendingUp size={14} /> : growth < -2 ? <TrendingDown size={14} /> : <Minus size={14} />}
                    {growth > 0 ? "+" : ""}{growth.toFixed(0)}%
                  </span>
                )}
              </div>
            )}
          </div>
          {qNums.length > 0 && (
            <div style={{ display: "flex", alignItems: "flex-end", gap: 6, height: 70 }} aria-label="Quarterly revenue">
              {qList.map((q, i) => {
                const v = parseMoney(q) || 0;
                return (
                  <div key={i} title={`${QLABELS[i] || `Q${i + 1}`}: ${q}`} style={{ flex: 1, display: "flex", flexDirection: "column", alignItems: "center", gap: 4 }}>
                    <div style={{ width: "100%", height: `${Math.max(4, (v / max) * 56)}px`, background: i === qList.length - 1 ? "var(--primary)" : "#BFDBFE", borderRadius: 4 }} />
                    <span style={{ fontSize: 10, color: "#94A3B8" }}>Q{i + 1}</span>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

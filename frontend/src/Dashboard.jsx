import { useState, useEffect, useRef } from "react";
import { BarChart, Bar, AreaChart, Area, PieChart, Pie, Cell, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from "recharts";

// ── Mock data (replace with API calls to FastAPI backend) ──
const LEAKAGE_BY_CATEGORY = [
  { category: "Missed Escalation", amount: 847200, count: 34, color: "#ef4444" },
  { category: "Pricing Drift", amount: 623400, count: 52, color: "#f97316" },
  { category: "Penalty Gap", amount: 412800, count: 18, color: "#eab308" },
  { category: "Volume Discount", amount: 278600, count: 21, color: "#8b5cf6" },
  { category: "Renewal Risk", amount: 156000, count: 15, color: "#06b6d4" },
];

const MONTHLY_TREND = [
  { month: "Apr", leakage: 142000, detected: 98000 },
  { month: "May", leakage: 168000, detected: 125000 },
  { month: "Jun", leakage: 195000, detected: 156000 },
  { month: "Jul", leakage: 178000, detected: 148000 },
  { month: "Aug", leakage: 210000, detected: 189000 },
  { month: "Sep", leakage: 234000, detected: 201000 },
  { month: "Oct", leakage: 198000, detected: 178000 },
  { month: "Nov", leakage: 256000, detected: 232000 },
  { month: "Dec", leakage: 289000, detected: 267000 },
  { month: "Jan", leakage: 267000, detected: 248000 },
  { month: "Feb", leakage: 312000, detected: 289000 },
  { month: "Mar", leakage: 298000, detected: 280000 },
];

const SEVERITY_DIST = [
  { name: "Critical", value: 23, color: "#ef4444" },
  { name: "High", value: 47, color: "#f97316" },
  { name: "Medium", value: 38, color: "#eab308" },
  { name: "Low", value: 12, color: "#6b7280" },
];

const TOP_CUSTOMERS = [
  { name: "Acme Corp", alerts: 12, leakage: 342800, health: 42 },
  { name: "TechFlow Inc", alerts: 9, leakage: 218750, health: 56 },
  { name: "DataVault Systems", alerts: 7, leakage: 195400, health: 38 },
  { name: "GlobalParts Ltd", alerts: 8, leakage: 167200, health: 61 },
  { name: "Pinnacle Health", alerts: 5, leakage: 134600, health: 73 },
  { name: "NovaTech Solutions", alerts: 6, leakage: 112300, health: 67 },
  { name: "Meridian Finance", alerts: 4, leakage: 98400, health: 78 },
  { name: "Atlas Manufacturing", alerts: 3, leakage: 87200, health: 82 },
];

const ALERTS = [
  { id: 1, type: "missed_escalation", severity: "critical", title: "Missed 3% annual escalation — Acme Corp", customer: "Acme Corp", leakage: 32400, annual: 32400, confidence: 0.94, status: "open", action: "Update billing rate from $45.00 to $46.53 (3.4% CPI). Estimated recovery: $32,400/yr.", description: "Contract MSA-4521 specifies 3% annual escalation effective Jan 1. Current billing rate unchanged since 2023.", date: "2026-03-14" },
  { id: 2, type: "penalty_gap", severity: "critical", title: "3 SLA breaches, zero credits claimed — DataVault", customer: "DataVault Systems", leakage: 54200, annual: 54200, confidence: 0.97, status: "open", action: "File credit requests for Feb, Nov, Sep breaches. Feb deadline: March 30. Total recoverable: $54,200.", description: "Cloud Infrastructure Agreement guarantees 99.9% uptime. Three breaches detected in last 6 months with no credits filed.", date: "2026-03-12" },
  { id: 3, type: "pricing_drift", severity: "high", title: "Billing rate 8% below contract — TechFlow Inc", customer: "TechFlow Inc", leakage: 18750, annual: 18750, confidence: 0.89, status: "open", action: "Correct billing rate from $92.00 to $100.00/seat. Apply retroactive adjustment for Q1.", description: "SaaS License Agreement specifies $100/seat/month. Current billing system charges $92/seat.", date: "2026-03-10" },
  { id: 4, type: "renewal_risk", severity: "high", title: "Auto-renewal in 28 days — GlobalParts Ltd", customer: "GlobalParts Ltd", leakage: 27800, annual: 27800, confidence: 0.91, status: "open", action: "Decision needed by April 12. Q3 volume discount credit of $27,800 never applied. Renegotiate or cancel.", description: "Supply Agreement auto-renews April 14. 90-day notice window closes April 2. Terms outdated.", date: "2026-03-09" },
  { id: 5, type: "missed_escalation", severity: "high", title: "CPI adjustment not applied — Pinnacle Health", customer: "Pinnacle Health", leakage: 15600, annual: 15600, confidence: 0.86, status: "investigating", action: "Apply CPI-U adjustment of 3.4% to monthly service fees. Update from $8,200 to $8,479/month.", description: "Healthcare services contract requires CPI-based annual adjustment. No increase applied since contract inception.", date: "2026-03-08" },
  { id: 6, type: "volume_discount", severity: "medium", title: "Discount applied below threshold — NovaTech", customer: "NovaTech Solutions", leakage: 12300, annual: 12300, confidence: 0.82, status: "open", action: "Revoke 7% discount for Q4 — actual purchases were 4,820 units (threshold: 5,000). Recover $12,300.", description: "Volume discount of 7% applied in Q4 despite purchases falling 180 units short of 5,000-unit threshold.", date: "2026-03-06" },
];

const CONTRACTS = [
  { id: "c1", title: "Master Service Agreement — Acme Corp", type: "MSA", status: "active", health: 42, clauses: 8, expiry: "2027-03-15", value: 1250000, alerts: 4 },
  { id: "c2", title: "SaaS License Agreement — TechFlow Inc", type: "SaaS", status: "active", health: 56, clauses: 6, expiry: "2026-07-01", value: 480000, alerts: 3 },
  { id: "c3", title: "Cloud Infrastructure — DataVault Systems", type: "Cloud", status: "active", health: 38, clauses: 9, expiry: "2026-12-31", value: 890000, alerts: 3 },
  { id: "c4", title: "Supply Agreement — GlobalParts Ltd", type: "Supply", status: "active", health: 61, clauses: 7, expiry: "2026-04-14", value: 620000, alerts: 2 },
  { id: "c5", title: "Professional Services — Pinnacle Health", type: "PSA", status: "active", health: 73, clauses: 5, expiry: "2027-01-15", value: 340000, alerts: 1 },
  { id: "c6", title: "SaaS License — NovaTech Solutions", type: "SaaS", status: "active", health: 67, clauses: 6, expiry: "2026-09-30", value: 275000, alerts: 2 },
  { id: "c7", title: "Maintenance Agreement — Meridian Finance", type: "Support", status: "active", health: 78, clauses: 4, expiry: "2027-06-01", value: 180000, alerts: 1 },
  { id: "c8", title: "Supply Agreement — Atlas Manufacturing", type: "Supply", status: "active", health: 82, clauses: 5, expiry: "2027-08-15", value: 520000, alerts: 0 },
];

const CLAUSES_BY_CONTRACT = {
  c1: [
    { id: "cl1", type: "escalation", page: 4, confidence: 0.94, text: "The Service Fees shall be subject to an annual adjustment on each anniversary of the Effective Date, increasing by the greater of (i) three percent (3%) per annum or (ii) the percentage increase in the Consumer Price Index for All Urban Consumers (CPI-U) as published by the U.S. Bureau of Labor Statistics for the twelve (12) month period ending on the most recent June 30th preceding such anniversary date.", plain_english: null },
    { id: "cl2", type: "renewal", page: 8, confidence: 0.91, text: "This Agreement shall automatically renew for successive twelve (12) month periods unless either party provides written notice of non-renewal at least ninety (90) days prior to the expiration of the then-current Term. Upon any such renewal, the license fees shall increase by no less than five percent (5%).", plain_english: null },
    { id: "cl3", type: "penalty", page: 6, confidence: 0.88, text: "Provider guarantees a monthly uptime percentage of ninety-nine and nine-tenths percent (99.9%). In the event Provider fails to meet the Service Level, Customer shall be entitled to a service credit equal to ten percent (10%) of the monthly fees for each full one percent below target, up to thirty percent (30%).", plain_english: null },
    { id: "cl4", type: "payment", page: 3, confidence: 0.92, text: "All invoices are due and payable within thirty (30) days of the invoice date. Late payments shall accrue interest at the rate of one and one-half percent (1.5%) per month on the outstanding balance.", plain_english: null },
  ],
  c2: [
    { id: "cl5", type: "pricing", page: 2, confidence: 0.95, text: "The license fee for the initial Term shall be $100.00 per seat per month, as set forth in the Order Form attached hereto as Exhibit A.", plain_english: null },
    { id: "cl6", type: "renewal", page: 7, confidence: 0.89, text: "This Agreement renews automatically each year. Upon renewal, fees increase by minimum 5% or current market rate, whichever is greater. Cancellation requires 60 days written notice.", plain_english: null },
  ],
};

// ── Utility Components ────────────────────────────────────

const fmt = (n) => n >= 1000000 ? `$${(n / 1000000).toFixed(1)}M` : n >= 1000 ? `$${(n / 1000).toFixed(0)}K` : `$${n}`;
const fmtFull = (n) => `$${n.toLocaleString()}`;

function KPICard({ label, value, sub, icon, accent }) {
  return (
    <div className="bg-white rounded-2xl border border-slate-200/80 p-5 hover:shadow-lg hover:shadow-slate-100 transition-all duration-300 group" style={{ animation: "fadeUp 0.4s ease both" }}>
      <div className="flex items-start justify-between mb-3">
        <span className="text-xs font-semibold uppercase tracking-widest text-slate-400">{label}</span>
        <span className="text-lg opacity-60 group-hover:opacity-100 transition-opacity">{icon}</span>
      </div>
      <p className="text-2xl font-bold tracking-tight" style={{ color: accent || "#0f172a", fontFamily: "'DM Sans', sans-serif" }}>{value}</p>
      {sub && <p className="text-xs text-slate-400 mt-1">{sub}</p>}
    </div>
  );
}

function Badge({ severity }) {
  const styles = {
    critical: "bg-red-50 text-red-700 ring-red-200",
    high: "bg-amber-50 text-amber-700 ring-amber-200",
    medium: "bg-yellow-50 text-yellow-700 ring-yellow-200",
    low: "bg-slate-50 text-slate-500 ring-slate-200",
  };
  return (
    <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-semibold ring-1 ${styles[severity] || styles.low}`}>
      {severity}
    </span>
  );
}

function HealthBar({ score }) {
  const color = score >= 70 ? "#10b981" : score >= 50 ? "#f59e0b" : "#ef4444";
  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 h-2 bg-slate-100 rounded-full overflow-hidden">
        <div className="h-full rounded-full transition-all duration-700" style={{ width: `${score}%`, backgroundColor: color }} />
      </div>
      <span className="text-xs font-bold tabular-nums" style={{ color, minWidth: 28 }}>{score}</span>
    </div>
  );
}

function TypingDots() {
  return (
    <span className="inline-flex gap-1 items-center ml-1">
      {[0, 1, 2].map(i => (
        <span key={i} className="w-1.5 h-1.5 bg-emerald-500 rounded-full" style={{ animation: "dotBounce 1.2s infinite", animationDelay: `${i * 0.15}s` }} />
      ))}
    </span>
  );
}

function StreamText({ text, speed = 8 }) {
  const [shown, setShown] = useState("");
  const idx = useRef(0);
  useEffect(() => {
    idx.current = 0; setShown("");
    const t = setInterval(() => { idx.current++; setShown(text.slice(0, idx.current)); if (idx.current >= text.length) clearInterval(t); }, speed);
    return () => clearInterval(t);
  }, [text, speed]);
  return <>{shown}{shown.length < text.length && <span className="inline-block w-0.5 h-4 bg-emerald-500 ml-0.5 animate-pulse" />}</>;
}

// ── Custom Tooltip ────────────────────────────────────────
function ChartTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-slate-900 text-white px-3 py-2 rounded-lg text-xs shadow-xl">
      <p className="font-semibold mb-1">{label}</p>
      {payload.map((p, i) => (
        <p key={i} className="flex items-center gap-1.5">
          <span className="w-2 h-2 rounded-full" style={{ backgroundColor: p.color }} />
          {p.name}: {fmtFull(p.value)}
        </p>
      ))}
    </div>
  );
}

// ═══════════════════════════════════════════════════════════
// MAIN APP
// ═══════════════════════════════════════════════════════════

export default function ContractIQDashboard() {
  const [page, setPage] = useState("summary");
  const [sidebarOpen, setSidebarOpen] = useState(true);

  // Alert filters
  const [sevFilter, setSevFilter] = useState("all");
  const [typeFilter, setTypeFilter] = useState("all");
  const [alertExpanded, setAlertExpanded] = useState(null);

  // Explainer state
  const [selectedContract, setSelectedContract] = useState(null);
  const [explaining, setExplaining] = useState(null);
  const [explanations, setExplanations] = useState({});
  const [followUp, setFollowUp] = useState("");
  const [followUpAnswer, setFollowUpAnswer] = useState({});
  const [loadingFollowUp, setLoadingFollowUp] = useState(null);

  const handleExplain = async (clauseId, clauseText, clauseType) => {
    setExplaining(clauseId);
    try {
      const resp = await fetch("https://api.anthropic.com/v1/messages", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          model: "claude-sonnet-4-20250514", max_tokens: 1000,
          system: `You are ContractIQ's AI contract analyst. Return ONLY valid JSON:\n{"plain_english":"3-5 sentence explanation in simple terms","risks":[{"icon":"emoji","text":"specific risk","type":"critical|warning|info"}],"action":"concrete remediation with dollar amounts if possible","confidence":0.0-1.0}`,
          messages: [{ role: "user", content: `Clause type: ${clauseType}\n\n${clauseText}` }],
        }),
      });
      const data = await resp.json();
      const raw = data.content?.[0]?.text || "{}";
      const cleaned = raw.replace(/```json|```/g, "").trim();
      const parsed = JSON.parse(cleaned);
      setExplanations(prev => ({ ...prev, [clauseId]: parsed }));
    } catch (e) {
      setExplanations(prev => ({ ...prev, [clauseId]: { plain_english: "AI analysis temporarily unavailable. In production, this retries automatically.", risks: [], action: "Review clause manually.", confidence: 0.5 } }));
    }
    setExplaining(null);
  };

  const handleFollowUp = async (clauseId, clauseText, question) => {
    if (!question.trim()) return;
    setLoadingFollowUp(clauseId);
    try {
      const resp = await fetch("https://api.anthropic.com/v1/messages", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          model: "claude-sonnet-4-20250514", max_tokens: 1000,
          system: "You are ContractIQ's AI. Answer in 3-5 sentences. Be specific and practical about the contract clause provided.",
          messages: [{ role: "user", content: `Clause: ${clauseText}\n\nQuestion: ${question}` }],
        }),
      });
      const data = await resp.json();
      const answer = data.content?.[0]?.text || "Unable to generate response.";
      setFollowUpAnswer(prev => ({ ...prev, [clauseId]: answer }));
    } catch { setFollowUpAnswer(prev => ({ ...prev, [clauseId]: "Connection error." })); }
    setLoadingFollowUp(null);
  };

  const filteredAlerts = ALERTS.filter(a => {
    if (sevFilter !== "all" && a.severity !== sevFilter) return false;
    if (typeFilter !== "all" && a.type !== typeFilter) return false;
    return true;
  });

  const NAV = [
    { id: "summary", label: "Executive Summary", icon: "📊" },
    { id: "alerts", label: "Leakage Explorer", icon: "🔍" },
    { id: "health", label: "Contract Health", icon: "💚" },
    { id: "explainer", label: "AI Clause Explainer", icon: "🤖" },
  ];

  const totalLeakage = LEAKAGE_BY_CATEGORY.reduce((s, c) => s + c.amount, 0);
  const totalAlerts = ALERTS.length;

  return (
    <div className="flex min-h-screen bg-slate-50" style={{ fontFamily: "'DM Sans', -apple-system, sans-serif" }}>
      <link href="https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet" />
      <style>{`
        @keyframes fadeUp { from { opacity: 0; transform: translateY(12px); } to { opacity: 1; transform: translateY(0); } }
        @keyframes dotBounce { 0%,80%,100%{transform:translateY(0)} 40%{transform:translateY(-4px)} }
        @keyframes slideIn { from { opacity: 0; transform: translateX(-8px); } to { opacity: 1; transform: translateX(0); } }
        .stagger > * { animation: fadeUp 0.4s ease both; }
        .stagger > *:nth-child(1) { animation-delay: 0s; }
        .stagger > *:nth-child(2) { animation-delay: 0.06s; }
        .stagger > *:nth-child(3) { animation-delay: 0.12s; }
        .stagger > *:nth-child(4) { animation-delay: 0.18s; }
        .stagger > *:nth-child(5) { animation-delay: 0.24s; }
      `}</style>

      {/* ── Sidebar ───────────────────────────────────── */}
      <aside className={`${sidebarOpen ? "w-56" : "w-16"} bg-white border-r border-slate-200/80 flex flex-col transition-all duration-300 flex-shrink-0`}>
        <div className="p-4 flex items-center gap-2.5 border-b border-slate-100">
          <div className="w-8 h-8 rounded-xl bg-emerald-600 flex items-center justify-center flex-shrink-0">
            <span className="text-white text-sm font-bold" style={{ fontFamily: "'JetBrains Mono'" }}>CQ</span>
          </div>
          {sidebarOpen && <span className="text-base font-bold text-slate-800 tracking-tight">ContractIQ</span>}
        </div>

        <nav className="flex-1 p-2 space-y-0.5">
          {NAV.map(n => (
            <button key={n.id} onClick={() => setPage(n.id)}
              className={`w-full flex items-center gap-2.5 px-3 py-2.5 rounded-xl text-sm transition-all duration-200 ${
                page === n.id ? "bg-emerald-50 text-emerald-700 font-semibold" : "text-slate-500 hover:bg-slate-50 hover:text-slate-700"
              }`}>
              <span className="text-base flex-shrink-0">{n.icon}</span>
              {sidebarOpen && <span>{n.label}</span>}
            </button>
          ))}
        </nav>

        <div className="p-3 border-t border-slate-100">
          <button onClick={() => setSidebarOpen(!sidebarOpen)} className="w-full flex items-center justify-center gap-2 text-xs text-slate-400 hover:text-slate-600 py-1.5 rounded-lg hover:bg-slate-50 transition-colors">
            {sidebarOpen ? "← Collapse" : "→"}
          </button>
        </div>
      </aside>

      {/* ── Main Content ──────────────────────────────── */}
      <main className="flex-1 overflow-y-auto">
        <div className="max-w-7xl mx-auto px-6 py-6">

          {/* ══════════ EXECUTIVE SUMMARY ══════════ */}
          {page === "summary" && (
            <div>
              <div className="flex items-center justify-between mb-6">
                <div>
                  <h1 className="text-2xl font-bold text-slate-800 tracking-tight">Executive Summary</h1>
                  <p className="text-sm text-slate-400 mt-1">Real-time revenue leakage intelligence across your contract portfolio</p>
                </div>
                <div className="flex items-center gap-2 text-xs text-slate-400 bg-white px-3 py-1.5 rounded-full border border-slate-200">
                  <span className="w-2 h-2 bg-emerald-400 rounded-full animate-pulse" />
                  Last scan: 2 hours ago
                </div>
              </div>

              {/* KPI Row */}
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 mb-8 stagger">
                <KPICard label="Total Leakage" value={fmt(totalLeakage)} sub="Across 140 open alerts" icon="💰" accent="#ef4444" />
                <KPICard label="Contracts Scanned" value="1,247" sub="98% processing complete" icon="📄" accent="#0f172a" />
                <KPICard label="Recovery Potential" value={fmt(totalLeakage * 0.87)} sub="87% avg recovery probability" icon="🎯" accent="#10b981" />
                <KPICard label="Avg Health Score" value="64/100" sub="12 contracts at risk" icon="💚" accent="#f59e0b" />
              </div>

              {/* Charts */}
              <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
                <div className="lg:col-span-2 bg-white rounded-2xl border border-slate-200/80 p-5" style={{ animation: "fadeUp 0.5s ease 0.1s both" }}>
                  <h3 className="text-sm font-semibold text-slate-600 uppercase tracking-wider mb-4">Leakage trend — Last 12 months</h3>
                  <ResponsiveContainer width="100%" height={280}>
                    <AreaChart data={MONTHLY_TREND}>
                      <defs>
                        <linearGradient id="gLeak" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="#ef4444" stopOpacity={0.15} />
                          <stop offset="100%" stopColor="#ef4444" stopOpacity={0} />
                        </linearGradient>
                        <linearGradient id="gDet" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="0%" stopColor="#10b981" stopOpacity={0.15} />
                          <stop offset="100%" stopColor="#10b981" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                      <XAxis dataKey="month" tick={{ fill: "#94a3b8", fontSize: 11 }} axisLine={false} tickLine={false} />
                      <YAxis tickFormatter={v => fmt(v)} tick={{ fill: "#94a3b8", fontSize: 11 }} axisLine={false} tickLine={false} />
                      <Tooltip content={<ChartTooltip />} />
                      <Area type="monotone" dataKey="leakage" name="Leakage" stroke="#ef4444" fill="url(#gLeak)" strokeWidth={2} />
                      <Area type="monotone" dataKey="detected" name="Detected" stroke="#10b981" fill="url(#gDet)" strokeWidth={2} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>

                <div className="bg-white rounded-2xl border border-slate-200/80 p-5" style={{ animation: "fadeUp 0.5s ease 0.2s both" }}>
                  <h3 className="text-sm font-semibold text-slate-600 uppercase tracking-wider mb-4">By severity</h3>
                  <ResponsiveContainer width="100%" height={200}>
                    <PieChart>
                      <Pie data={SEVERITY_DIST} cx="50%" cy="50%" innerRadius={50} outerRadius={80} dataKey="value" paddingAngle={3} strokeWidth={0}>
                        {SEVERITY_DIST.map((e, i) => <Cell key={i} fill={e.color} />)}
                      </Pie>
                      <Tooltip formatter={(v) => `${v} alerts`} />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="flex flex-wrap gap-3 justify-center mt-2">
                    {SEVERITY_DIST.map(s => (
                      <span key={s.name} className="flex items-center gap-1.5 text-xs text-slate-500">
                        <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: s.color }} />
                        {s.name} ({s.value})
                      </span>
                    ))}
                  </div>
                </div>
              </div>

              {/* Leakage by Category Bar */}
              <div className="bg-white rounded-2xl border border-slate-200/80 p-5 mb-8" style={{ animation: "fadeUp 0.5s ease 0.3s both" }}>
                <h3 className="text-sm font-semibold text-slate-600 uppercase tracking-wider mb-4">Leakage by category</h3>
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={LEAKAGE_BY_CATEGORY} layout="vertical" barCategoryGap={8}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" horizontal={false} />
                    <XAxis type="number" tickFormatter={v => fmt(v)} tick={{ fill: "#94a3b8", fontSize: 11 }} axisLine={false} tickLine={false} />
                    <YAxis type="category" dataKey="category" tick={{ fill: "#475569", fontSize: 12 }} axisLine={false} tickLine={false} width={140} />
                    <Tooltip content={<ChartTooltip />} />
                    <Bar dataKey="amount" name="Leakage" radius={[0, 6, 6, 0]} barSize={24}>
                      {LEAKAGE_BY_CATEGORY.map((e, i) => <Cell key={i} fill={e.color} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>

              {/* Top Customers Table */}
              <div className="bg-white rounded-2xl border border-slate-200/80 overflow-hidden" style={{ animation: "fadeUp 0.5s ease 0.4s both" }}>
                <div className="px-5 py-3 border-b border-slate-100">
                  <h3 className="text-sm font-semibold text-slate-600 uppercase tracking-wider">Top customers by leakage</h3>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="bg-slate-50 text-left">
                        <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wider">Customer</th>
                        <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wider">Alerts</th>
                        <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wider">Total Leakage</th>
                        <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wider w-40">Health</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {TOP_CUSTOMERS.map((c, i) => (
                        <tr key={i} className="hover:bg-slate-50/50 transition-colors">
                          <td className="px-5 py-3 font-medium text-slate-700">{c.name}</td>
                          <td className="px-5 py-3 text-slate-500">{c.alerts}</td>
                          <td className="px-5 py-3 font-semibold text-red-600">{fmtFull(c.leakage)}</td>
                          <td className="px-5 py-3"><HealthBar score={c.health} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* ══════════ LEAKAGE EXPLORER ══════════ */}
          {page === "alerts" && (
            <div>
              <h1 className="text-2xl font-bold text-slate-800 tracking-tight mb-1">Leakage Explorer</h1>
              <p className="text-sm text-slate-400 mb-6">Drill into individual revenue leakage alerts</p>

              {/* Filters */}
              <div className="flex flex-wrap gap-3 mb-6">
                <select value={sevFilter} onChange={e => setSevFilter(e.target.value)} className="text-sm border border-slate-200 rounded-xl px-3 py-2 bg-white text-slate-600 focus:ring-2 focus:ring-emerald-500 focus:border-transparent outline-none">
                  <option value="all">All severities</option>
                  <option value="critical">Critical</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                </select>
                <select value={typeFilter} onChange={e => setTypeFilter(e.target.value)} className="text-sm border border-slate-200 rounded-xl px-3 py-2 bg-white text-slate-600 focus:ring-2 focus:ring-emerald-500 focus:border-transparent outline-none">
                  <option value="all">All types</option>
                  <option value="missed_escalation">Missed Escalation</option>
                  <option value="pricing_drift">Pricing Drift</option>
                  <option value="penalty_gap">Penalty Gap</option>
                  <option value="renewal_risk">Renewal Risk</option>
                  <option value="volume_discount">Volume Discount</option>
                </select>
                <span className="text-xs text-slate-400 self-center ml-2">{filteredAlerts.length} alert{filteredAlerts.length !== 1 ? "s" : ""}</span>
              </div>

              {/* Alert Cards */}
              <div className="space-y-3 stagger">
                {filteredAlerts.map(a => (
                  <div key={a.id} className="bg-white rounded-2xl border border-slate-200/80 overflow-hidden hover:shadow-md transition-all duration-200">
                    <button onClick={() => setAlertExpanded(alertExpanded === a.id ? null : a.id)}
                      className="w-full text-left px-5 py-4 flex items-center gap-4">
                      <div className={`w-3 h-3 rounded-full flex-shrink-0 ${a.severity === "critical" ? "bg-red-500" : a.severity === "high" ? "bg-amber-500" : "bg-yellow-400"}`} />
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-semibold text-slate-800 truncate">{a.title}</p>
                        <p className="text-xs text-slate-400 mt-0.5">{a.type.replace(/_/g, " ")} • {a.date}</p>
                      </div>
                      <div className="text-right flex-shrink-0 flex items-center gap-4">
                        <Badge severity={a.severity} />
                        <span className="text-sm font-bold text-red-600 tabular-nums">{fmtFull(a.leakage)}</span>
                        <span className="text-slate-300 text-lg">{alertExpanded === a.id ? "−" : "+"}</span>
                      </div>
                    </button>

                    {alertExpanded === a.id && (
                      <div className="px-5 pb-5 border-t border-slate-100 pt-4" style={{ animation: "fadeUp 0.2s ease" }}>
                        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                          <div className="md:col-span-2">
                            <p className="text-sm text-slate-600 leading-relaxed mb-3">{a.description}</p>
                            <div className="bg-emerald-50 rounded-xl p-4 border border-emerald-100">
                              <p className="text-xs font-semibold text-emerald-700 uppercase tracking-wider mb-1">Recommended action</p>
                              <p className="text-sm text-emerald-800">{a.action}</p>
                            </div>
                          </div>
                          <div className="space-y-3">
                            <div className="bg-slate-50 rounded-xl p-3">
                              <p className="text-xs text-slate-400 mb-1">Annual Impact</p>
                              <p className="text-lg font-bold text-red-600">{fmtFull(a.annual)}/yr</p>
                            </div>
                            <div className="bg-slate-50 rounded-xl p-3">
                              <p className="text-xs text-slate-400 mb-1">AI Confidence</p>
                              <p className="text-lg font-bold text-slate-700">{(a.confidence * 100).toFixed(0)}%</p>
                            </div>
                            <div className="bg-slate-50 rounded-xl p-3">
                              <p className="text-xs text-slate-400 mb-1">Status</p>
                              <p className="text-sm font-semibold text-slate-700 capitalize">{a.status}</p>
                            </div>
                          </div>
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* ══════════ CONTRACT HEALTH ══════════ */}
          {page === "health" && (
            <div>
              <h1 className="text-2xl font-bold text-slate-800 tracking-tight mb-1">Contract Portfolio Health</h1>
              <p className="text-sm text-slate-400 mb-6">Monitor compliance, risk, and renewal status across all active contracts</p>

              <div className="bg-white rounded-2xl border border-slate-200/80 overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="bg-slate-50 text-left">
                        <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wider">Contract</th>
                        <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wider">Type</th>
                        <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wider">Value</th>
                        <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wider">Expiry</th>
                        <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wider">Clauses</th>
                        <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wider">Alerts</th>
                        <th className="px-5 py-3 text-xs font-semibold text-slate-400 uppercase tracking-wider w-36">Health</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 stagger">
                      {CONTRACTS.map(c => {
                        const daysLeft = Math.ceil((new Date(c.expiry) - new Date()) / 86400000);
                        return (
                          <tr key={c.id} className="hover:bg-slate-50/50 transition-colors">
                            <td className="px-5 py-3.5">
                              <p className="font-medium text-slate-700 text-sm">{c.title}</p>
                            </td>
                            <td className="px-5 py-3.5">
                              <span className="text-xs bg-slate-100 text-slate-600 px-2 py-0.5 rounded-md font-medium">{c.type}</span>
                            </td>
                            <td className="px-5 py-3.5 font-medium text-slate-600">{fmtFull(c.value)}</td>
                            <td className="px-5 py-3.5">
                              <span className={`text-xs font-medium ${daysLeft < 60 ? "text-red-600" : daysLeft < 120 ? "text-amber-600" : "text-slate-500"}`}>
                                {c.expiry} {daysLeft < 60 && `(${daysLeft}d!)`}
                              </span>
                            </td>
                            <td className="px-5 py-3.5 text-slate-500">{c.clauses}</td>
                            <td className="px-5 py-3.5">
                              {c.alerts > 0 ? (
                                <span className="text-xs font-bold text-red-600 bg-red-50 px-2 py-0.5 rounded-full">{c.alerts}</span>
                              ) : (
                                <span className="text-xs text-slate-400">—</span>
                              )}
                            </td>
                            <td className="px-5 py-3.5"><HealthBar score={c.health} /></td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          )}

          {/* ══════════ AI CLAUSE EXPLAINER ══════════ */}
          {page === "explainer" && (
            <div>
              <h1 className="text-2xl font-bold text-slate-800 tracking-tight mb-1">AI Clause Explainer</h1>
              <p className="text-sm text-slate-400 mb-6">Select a contract, then click any clause for a plain-English explanation powered by Claude</p>

              <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
                {/* Contract Selector */}
                <div className="lg:col-span-2 space-y-2">
                  <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">Select contract</p>
                  {CONTRACTS.filter(c => CLAUSES_BY_CONTRACT[c.id]).map(c => (
                    <button key={c.id} onClick={() => { setSelectedContract(c.id); setExplanations({}); setFollowUpAnswer({}); }}
                      className={`w-full text-left rounded-xl border-2 p-4 transition-all duration-200 ${
                        selectedContract === c.id ? "border-emerald-500 bg-white shadow-lg shadow-emerald-50" : "border-transparent bg-white hover:border-slate-200 shadow-sm"
                      }`}>
                      <p className="text-sm font-semibold text-slate-800">{c.title}</p>
                      <div className="flex items-center gap-3 mt-1.5">
                        <span className="text-xs text-slate-400">{c.type}</span>
                        <span className="text-xs text-slate-300">•</span>
                        <span className="text-xs text-slate-400">{CLAUSES_BY_CONTRACT[c.id]?.length || 0} clauses</span>
                        {c.alerts > 0 && (
                          <>
                            <span className="text-xs text-slate-300">•</span>
                            <span className="text-xs font-semibold text-red-500">{c.alerts} alerts</span>
                          </>
                        )}
                      </div>
                    </button>
                  ))}
                </div>

                {/* Clause Analysis */}
                <div className="lg:col-span-3 space-y-4">
                  {!selectedContract ? (
                    <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center">
                      <p className="text-4xl mb-3 opacity-40">📋</p>
                      <p className="text-base font-semibold text-slate-600 mb-1">Select a contract</p>
                      <p className="text-sm text-slate-400">Click a contract to view and explain its clauses</p>
                    </div>
                  ) : (
                    (CLAUSES_BY_CONTRACT[selectedContract] || []).map(cl => (
                      <div key={cl.id} className="bg-white rounded-2xl border border-slate-200/80 overflow-hidden" style={{ animation: "slideIn 0.3s ease both" }}>
                        {/* Clause Header */}
                        <div className="px-5 py-3 bg-slate-50 border-b border-slate-100 flex items-center justify-between">
                          <div className="flex items-center gap-2">
                            <span className="text-xs font-bold uppercase tracking-wider text-slate-400">{cl.type.replace(/_/g, " ")}</span>
                            <span className="text-xs text-slate-300">•</span>
                            <span className="text-xs text-slate-400">Page {cl.page}</span>
                          </div>
                          <span className="text-xs bg-emerald-100 text-emerald-700 px-2 py-0.5 rounded-full font-medium">{(cl.confidence * 100).toFixed(0)}% conf</span>
                        </div>

                        {/* Raw Text */}
                        <div className="px-5 py-3 border-b border-slate-100">
                          <p className="text-xs text-slate-500 leading-relaxed" style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 11, lineHeight: 1.8 }}>
                            {cl.text}
                          </p>
                        </div>

                        {/* Explain Button or Result */}
                        <div className="px-5 py-4">
                          {explaining === cl.id ? (
                            <div className="flex items-center gap-2 text-sm text-emerald-600">
                              <div className="w-4 h-4 border-2 border-emerald-500 border-t-transparent rounded-full animate-spin" />
                              Analyzing clause<TypingDots />
                            </div>
                          ) : explanations[cl.id] ? (
                            <div className="space-y-3">
                              <div className="bg-emerald-50 rounded-xl p-4 border border-emerald-100">
                                <div className="flex items-center gap-2 mb-2">
                                  <div className="w-5 h-5 rounded-md bg-emerald-600 flex items-center justify-center">
                                    <span className="text-white text-xs font-bold">AI</span>
                                  </div>
                                  <span className="text-xs font-semibold text-emerald-800 uppercase tracking-wider">Plain English</span>
                                </div>
                                <p className="text-sm text-emerald-900 leading-relaxed">
                                  <StreamText text={explanations[cl.id].plain_english} />
                                </p>
                              </div>

                              {explanations[cl.id].risks?.length > 0 && (
                                <div className="space-y-1.5">
                                  {explanations[cl.id].risks.map((r, i) => (
                                    <div key={i} className={`flex items-start gap-2 px-3 py-2 rounded-lg text-sm ${
                                      r.type === "critical" ? "bg-red-50 text-red-700" : r.type === "warning" ? "bg-amber-50 text-amber-700" : "bg-blue-50 text-blue-700"
                                    }`}>
                                      <span className="flex-shrink-0">{r.icon}</span>
                                      <span>{r.text}</span>
                                    </div>
                                  ))}
                                </div>
                              )}

                              {explanations[cl.id].action && (
                                <div className="bg-blue-50 rounded-xl p-3 border border-blue-100">
                                  <p className="text-xs font-semibold text-blue-700 uppercase tracking-wider mb-1">Action</p>
                                  <p className="text-sm text-blue-800">{explanations[cl.id].action}</p>
                                </div>
                              )}

                              {/* Follow-up */}
                              <div className="flex gap-2 mt-2">
                                <input type="text" placeholder="Ask a follow-up..." value={followUp}
                                  onChange={e => setFollowUp(e.target.value)}
                                  onKeyDown={e => e.key === "Enter" && handleFollowUp(cl.id, cl.text, followUp)}
                                  className="flex-1 text-sm border border-slate-200 rounded-xl px-3 py-2 bg-slate-50 focus:ring-2 focus:ring-emerald-500 focus:border-transparent outline-none" />
                                <button onClick={() => handleFollowUp(cl.id, cl.text, followUp)} disabled={loadingFollowUp === cl.id}
                                  className="px-4 py-2 bg-emerald-600 text-white text-sm font-medium rounded-xl hover:bg-emerald-700 disabled:opacity-40 transition-colors">
                                  {loadingFollowUp === cl.id ? <TypingDots /> : "Ask"}
                                </button>
                              </div>

                              {followUpAnswer[cl.id] && (
                                <div className="bg-slate-50 rounded-xl p-3 border border-slate-200 mt-1">
                                  <p className="text-sm text-slate-700 leading-relaxed">{followUpAnswer[cl.id]}</p>
                                </div>
                              )}
                            </div>
                          ) : (
                            <button onClick={() => handleExplain(cl.id, cl.text, cl.type)}
                              className="flex items-center gap-2 px-4 py-2.5 bg-emerald-600 text-white text-sm font-medium rounded-xl hover:bg-emerald-700 transition-colors shadow-sm shadow-emerald-200">
                              <span>✨</span> Explain this clause in plain English
                            </button>
                          )}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}

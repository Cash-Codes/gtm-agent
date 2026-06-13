"use client";

import { useCallback, useEffect, useState } from "react";

const API = process.env.NEXT_PUBLIC_API || "http://localhost:8000";

type ToolCall = { name: string; ok: boolean; latency_ms: number; error: string | null };
type Email = { subject: string; body: string };
type Verdict = { text: string; supported: boolean };
type Groundedness = { grounded: boolean; score: number; verdicts: Verdict[]; unsupported: string[] };
type Reasons = { relevance: string; personalization: string; tone: string };
type EvalScores = {
  relevance: number;
  personalization: number;
  tone: number;
  reasons?: Reasons;
  judge_model?: string;
  judge_version?: string;
};
type Detail = {
  id: string;
  domain: string;
  status: "success" | "partial_success" | "failed";
  company: Record<string, any> | null;
  email: Email | null;
  grounded: boolean | null;
  groundedness_notes: Groundedness | null;
  eval_scores: EvalScores | null;
  tool_calls: ToolCall[];
  model_id: string | null;
  prompt_version: string | null;
  latency_ms: number | null;
  token_usage: { input?: number; output?: number } | null;
  created_at: string | null;
  error: string | null;
};
type RunRow = {
  id: string;
  domain: string;
  status: string;
  model_id: string | null;
  latency_ms: number | null;
  token_usage: { input?: number; output?: number } | null;
  created_at: string | null;
};

const STATUS_LABEL: Record<string, string> = {
  success: "Success",
  partial_success: "Partial",
  failed: "Failed",
};

function fmtTime(iso: string | null) {
  if (!iso) return "-";
  const d = new Date(iso);
  return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}
function fmtTokens(t: { input?: number; output?: number } | null) {
  if (!t) return "-";
  return `${t.input ?? 0} in / ${t.output ?? 0} out`;
}

// sample domains that show the range of outcomes: rich -> success,
// thinner -> partial, well formed but dead -> failed (no hallucination)
const SAMPLES = ["stripe.com", "basecamp.com", "linear.app", "example.com", "no-such-co-xyzq.com"];

const DOMAIN_RE = /^(?!-)[a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63})+$/;

function normalizeDomain(raw: string): string {
  let s = raw.trim().toLowerCase();
  if (s.includes("://")) {
    try {
      s = new URL(s).hostname;
    } catch {
      console.log("not a url, carry on")
    }
  }
  s = s.split("/")[0].split("@").pop() ?? s;
  if (s.startsWith("www.")) s = s.slice(4);
  return s;
}

// light client-side check: catch empty / obviously-not-a-domain before a round-trip.
// deliberately lets well-formed-but-dead domains through (e.g. nonexistent-zzz.com)
// so the backend's fail-loud handling is still visible in the UI.
function domainError(raw: string): string | null {
  if (!raw.trim()) return "Enter a company domain.";
  if (!DOMAIN_RE.test(normalizeDomain(raw))) return "That doesn't look like a domain - try e.g. stripe.com";
  return null;
}

export default function Home() {
  const [domain, setDomain] = useState("");
  const [loading, setLoading] = useState(false);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [runs, setRuns] = useState<RunRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [fieldError, setFieldError] = useState<string | null>(null);

  const loadRuns = useCallback(async () => {
    try {
      const res = await fetch(`${API}/runs`);
      if (res.ok) setRuns(await res.json());
    } catch (err) {
      console.log(err);
    }
  }, []);

  useEffect(() => {
    loadRuns();
  }, [loadRuns]);

  async function research(raw: string) {
    const fieldErr = domainError(raw);
    if (fieldErr) {
      setFieldError(fieldErr);
      return;
    }
    setFieldError(null);
    setLoading(true);
    setError(null);
    setDetail(null);
    try {
      const res = await fetch(`${API}/runs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ domain: normalizeDomain(raw) }),
      });
      if (!res.ok) throw new Error(`API returned ${res.status}`);
      setDetail(await res.json());
      loadRuns();
    } catch (err: any) {
      setError(err?.message ?? "Could not reach the API. Is the backend running?");
    } finally {
      setLoading(false);
    }
  }

  function run(e: React.FormEvent) {
    e.preventDefault();
    research(domain);
  }

  // chip click: fill the box and run it (pass the value through so we don't
  // read stale state before setDomain has flushed)
  function pickSample(s: string) {
    if (loading) return;
    setDomain(s);
    research(s);
  }

  async function openRun(id: string) {
    setError(null);
    try {
      const res = await fetch(`${API}/runs/${id}`);
      if (!res.ok) throw new Error(`API returned ${res.status}`);
      setDetail(await res.json());
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err: any) {
      setError(err?.message ?? "Could not load that run.");
    }
  }

  return (
    <main className="wrap">
      <h1>GTM Agent</h1>
      <p className="sub">Enter a company domain. The agent researches it, drafts a personalized email and saves the lead.</p>

      <form onSubmit={run} className="bar">
        <input
          value={domain}
          onChange={(e) => {
            setDomain(e.target.value);
            if (fieldError) setFieldError(null);
          }}
          placeholder="stripe.com"
          aria-invalid={!!fieldError}
          autoFocus
        />
        <button disabled={loading}>{loading ? "Researching…" : "Research"}</button>
      </form>

      <div className="samples">
        <span className="muted">Try:</span>
        {SAMPLES.map((s) => (
          <button key={s} type="button" className="chip" onClick={() => pickSample(s)} disabled={loading}>
            {s}
          </button>
        ))}
      </div>

      {fieldError && <p className="field-err">{fieldError}</p>}
      {loading && <p className="muted">Calling tools and drafting - this takes a few seconds…</p>}
      {error && <div className="box err">{error}</div>}

      {detail && <RunDetail key={detail.id} d={detail} />}

      <section className="history">
        <h2>Recent runs</h2>
        {runs.length === 0 ? (
          <p className="muted">No runs yet.</p>
        ) : (
          <table className="runs">
            <thead>
              <tr><th>When</th><th>Domain</th><th>Status</th><th>Latency</th><th>Tokens</th></tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr key={r.id} onClick={() => openRun(r.id)}>
                  <td className="muted">{fmtTime(r.created_at)}</td>
                  <td>{r.domain}</td>
                  <td><span className={`pill ${r.status}`}>{STATUS_LABEL[r.status] ?? r.status}</span></td>
                  <td className="muted">{r.latency_ms ? `${r.latency_ms}ms` : "-"}</td>
                  <td className="muted">{fmtTokens(r.token_usage)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      <Legend />
    </main>
  );
}

function RunDetail({ d }: { d: Detail }) {
  const co = d.company;
  const g = d.groundedness_notes;
  const [scores, setScores] = useState<EvalScores | null>(d.eval_scores);
  const [scoring, setScoring] = useState(false);
  const [scoreErr, setScoreErr] = useState<string | null>(null);

  async function runJudge() {
    setScoring(true);
    setScoreErr(null);
    try {
      const res = await fetch(`${API}/runs/${d.id}/score`, { method: "POST" });
      if (!res.ok) throw new Error(`API returned ${res.status}`);
      setScores(await res.json());
    } catch (err: any) {
      setScoreErr(err?.message ?? "Could not score this email.");
    } finally {
      setScoring(false);
    }
  }

  const claimCount = g?.verdicts?.length ?? 0;
  const supportedCount = g?.verdicts?.filter((v) => v.supported).length ?? 0;

  return (
    <div className="result">
      <div className="row">
        <span className={`pill ${d.status}`}>{STATUS_LABEL[d.status] ?? d.status}</span>
        <span className="muted">{d.domain}</span>
      </div>

      {d.error && <div className="box err">{d.error}</div>}

      {/* reproducibility metadata - what produced this run, what it cost */}
      <dl className="meta">
        <div><dt>Model</dt><dd>{d.model_id ?? "-"}</dd></div>
        <div><dt>Prompt</dt><dd>{d.prompt_version ?? "-"}</dd></div>
        <div><dt>Latency</dt><dd>{d.latency_ms ? `${d.latency_ms}ms` : "-"}</dd></div>
        <div><dt>Tokens</dt><dd>{fmtTokens(d.token_usage)}</dd></div>
        <div><dt>When</dt><dd>{fmtTime(d.created_at)}</dd></div>
        <div><dt>Run</dt><dd className="mono">{d.id.slice(0, 8)}</dd></div>
      </dl>

      {d.tool_calls.length > 0 && (
        <section>
          <h2>Tool calls</h2>
          <ul className="trace">
            {d.tool_calls.map((t, i) => (
              <li key={i}>
                <code>{t.name}</code>
                <span className={t.ok ? "ok" : "bad"}>{t.ok ? "ok" : "failed"}</span>
                <span className="muted">{t.latency_ms}ms</span>
                {t.error && <span className="bad">{t.error}</span>}
              </li>
            ))}
          </ul>
        </section>
      )}

      {co && (
        <section>
          <h2>Research</h2>
          <dl className="facts">
            {co.organization && (<><dt>Company</dt><dd>{co.organization}</dd></>)}
            {co.name && !co.organization && (<><dt>Company</dt><dd>{co.name}</dd></>)}
            {co.industry && (<><dt>Industry</dt><dd>{co.industry}</dd></>)}
            {co.size && (<><dt>Size</dt><dd>{co.size}</dd></>)}
            {co.location && (<><dt>Location</dt><dd>{co.location}</dd></>)}
            {Array.isArray(co.contacts) && co.contacts[0] && (
              <><dt>Contact</dt><dd>{[co.contacts[0].first, co.contacts[0].last].filter(Boolean).join(" ")}{co.contacts[0].position ? ` - ${co.contacts[0].position}` : ""}</dd></>
            )}
          </dl>
        </section>
      )}

      {d.email && (
        <section>
          <h2>
            Drafted email{" "}
            {d.grounded === true && <span className="tag ok">grounded</span>}
            {d.grounded === false && <span className="tag bad">ungrounded claims</span>}
          </h2>
          <div className="email">
            <div className="subj">{d.email.subject}</div>
            <div className="body">{d.email.body}</div>
          </div>
        </section>
      )}

      {/* Quality - show the working, not just a number */}
      {d.email && (
        <section>
          <h2>Quality</h2>

          {g && (
            <div className="metric">
              <div className="metric-head">
                <span>Groundedness</span>
                <b>{(g.score * 100).toFixed(0)}%</b>
                <span className="muted">{supportedCount}/{claimCount} claims backed by tool output</span>
              </div>
              {claimCount > 0 ? (
                <ul className="verdicts">
                  {g.verdicts.map((v, i) => (
                    <li key={i}>
                      <span className={v.supported ? "ok" : "bad"}>{v.supported ? "✓" : "✗"}</span>
                      <span className={v.supported ? "" : "bad"}>{v.text}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted">No factual claims to verify - a generic note. (Nothing to fabricate, so it&apos;s grounded by default.)</p>
              )}
            </div>
          )}

          <div className="metric">
            <div className="metric-head">
              <span>Relevance · Personalization · Tone</span>
              {!scores && (
                <button className="small" onClick={runJudge} disabled={scoring}>
                  {scoring ? "Scoring…" : "Run judge"}
                </button>
              )}
            </div>
            {scoreErr && <div className="box err">{scoreErr}</div>}
            {scores ? (
              <ul className="verdicts">
                <li><b>Relevance {scores.relevance.toFixed(2)}</b> <span className="muted">{scores.reasons?.relevance}</span></li>
                <li><b>Personalization {scores.personalization.toFixed(2)}</b> <span className="muted">{scores.reasons?.personalization}</span></li>
                <li><b>Tone {scores.tone.toFixed(2)}</b> <span className="muted">{scores.reasons?.tone}</span></li>
                {scores.judge_version && <li className="muted">judged by {scores.judge_model} · {scores.judge_version}</li>}
              </ul>
            ) : (
              !scoring && <p className="muted">Not scored yet - the LLM judge rates the email 0–1 on each, with a reason.</p>
            )}
          </div>
        </section>
      )}
    </div>
  );
}

function Legend() {
  return (
    <section className="legend">
      <h2>How quality is measured</h2>
      <p>
        <b>Groundedness</b> is deterministic. The agent tags every factual claim in the email with the snippet
        it came from, the gate checks each tag actually appears in the tools&apos; output (exact or close token
        match - no LLM). The score is <i>supported claims ÷ total claims</i>. An email with no claims has nothing
        to fabricate so it scores 100%. This is what catches the model making things up.
      </p>
      <p>
        <b>Relevance / Personalization / Tone</b> are judgment calls, so an LLM judge scores them 0–1 (pinned
        model, temperature 0, anchored rubric). The judge itself is kept honest by a calibration test against
        human scored examples - if it drifts that test fails before the numbers are trusted. The regression
        suite (<code>pytest eval/</code>) uses these to catch a quality drop if the model is swapped.
      </p>
    </section>
  );
}

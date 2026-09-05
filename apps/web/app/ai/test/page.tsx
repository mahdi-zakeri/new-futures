"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { fmtMoney, fmtNum } from "@/lib/format";

type TaskItem = {
  id: string;
  tier: string;
  schemaFields: Record<string, unknown>;
  defaultPayload: Record<string, unknown>;
};

type TasksResponse = {
  items: TaskItem[];
  defaults: { baseUrl?: string; proxy?: string; apiKeyConfigured?: boolean };
};

type ErrorDetail = { category: string; explanation: string };

type RunResult = {
  ok: boolean;
  data?: Record<string, unknown>;
  error?: string | null;
  errorDetail?: ErrorDetail | null;
  model?: string;
  tokens_in?: number;
  tokens_out?: number;
  cost_usd?: number;
  latency_s?: number;
  keyUsed?: string | null;
  baseUrlUsed?: string;
  proxyUsed?: string | null;
};

type HistoryRow = RunResult & { at: number; mode: string; task?: string; model: string };

type HealthResult = {
  reachable: boolean;
  authValid: boolean;
  creditsRemaining?: number | null;
  limit?: number | null;
  usage?: number | null;
  isFreeTier?: boolean | null;
  errorDetail?: ErrorDetail | null;
  latencyS?: number;
  keyUsed?: string | null;
  baseUrlUsed?: string;
  proxyUsed?: string | null;
};

const MODEL_SUGGESTIONS = [
  "openai/gpt-4o-mini",
  "openai/gpt-4o",
  "anthropic/claude-sonnet-4",
  "google/gemini-2.5-flash",
];

export default function AiTestLabPage() {
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [defaults, setDefaults] = useState<TasksResponse["defaults"]>({});
  const [loadErr, setLoadErr] = useState("");

  const [apiKey, setApiKey] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [proxy, setProxy] = useState("");
  const [model, setModel] = useState("openai/gpt-4o-mini");
  const [mode, setMode] = useState<"raw" | "task">("raw");
  const [prompt, setPrompt] = useState("Reply with the single word: pong");
  const [task, setTask] = useState("");
  const [payloadText, setPayloadText] = useState("{}");
  const [payloadErr, setPayloadErr] = useState("");

  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<RunResult | null>(null);
  const [runErr, setRunErr] = useState("");
  const [history, setHistory] = useState<HistoryRow[]>([]);

  const [healthRunning, setHealthRunning] = useState(false);
  const [healthResult, setHealthResult] = useState<HealthResult | null>(null);
  const [healthErr, setHealthErr] = useState("");

  useEffect(() => {
    api<TasksResponse>("/api/v1/ai/test/tasks")
      .then((r) => {
        setTasks(r.items || []);
        setDefaults(r.defaults || {});
        setBaseUrl(r.defaults?.baseUrl || "");
        setProxy(r.defaults?.proxy || "");
        if (r.items?.length) {
          setTask(r.items[0].id);
          setPayloadText(JSON.stringify(r.items[0].defaultPayload, null, 2));
        }
      })
      .catch((e) => setLoadErr(e.message));
  }, []);

  function selectTask(id: string) {
    setTask(id);
    const found = tasks.find((t) => t.id === id);
    setPayloadText(JSON.stringify(found?.defaultPayload || {}, null, 2));
    setPayloadErr("");
  }

  async function testConnection() {
    setHealthErr("");
    setHealthRunning(true);
    setHealthResult(null);
    try {
      const r = await api<HealthResult>("/api/v1/ai/test/health", {
        method: "POST",
        body: JSON.stringify({
          apiKey: apiKey.trim() || undefined,
          baseUrl: baseUrl.trim() || undefined,
          proxy: proxy.trim() || undefined,
        }),
      });
      setHealthResult(r);
    } catch (e) {
      setHealthErr((e as Error).message);
    } finally {
      setHealthRunning(false);
    }
  }

  async function run() {
    setRunErr("");
    setPayloadErr("");
    if (!model.trim()) {
      setRunErr("Model is required.");
      return;
    }
    let payload: Record<string, unknown> | undefined;
    if (mode === "task") {
      if (!task) {
        setRunErr("Pick a task.");
        return;
      }
      try {
        payload = JSON.parse(payloadText);
      } catch {
        setPayloadErr("Payload is not valid JSON.");
        return;
      }
    }
    setRunning(true);
    setResult(null);
    try {
      const r = await api<RunResult>("/api/v1/ai/test/run", {
        method: "POST",
        body: JSON.stringify({
          apiKey: apiKey.trim() || undefined,
          baseUrl: baseUrl.trim() || undefined,
          proxy: proxy.trim() || undefined,
          model: model.trim(),
          mode,
          prompt: mode === "raw" ? prompt : undefined,
          task: mode === "task" ? task : undefined,
          payload: mode === "task" ? payload : undefined,
        }),
      });
      setResult(r);
      setHistory((h) => [{ ...r, at: Date.now(), mode, task: mode === "task" ? task : undefined, model: model.trim() }, ...h].slice(0, 50));
    } catch (e) {
      setRunErr((e as Error).message);
    } finally {
      setRunning(false);
    }
  }

  return (
    <main>
      <div className="page-head">
        <h1>AI Test Lab</h1>
        <p className="page-kicker">
          Test raw OpenRouter connectivity and the 7 registered AI tasks with an ad-hoc key/proxy/model — before
          writing anything into <code>.env</code>.
        </p>
      </div>

      <div className="banner">
        <p>
          <span className="chip warn">REAL_BILLED_CALL</span> Clicking Run makes a real request to the OpenRouter
          endpoint configured below and may incur real provider cost. <strong>Nothing here is ever written to
          `.env`</strong> — copy a working key/proxy/model there yourself once you're satisfied. This page never uses
          the app's cached AI settings for the values you enter; only fields you leave blank fall back to what's
          already configured.
        </p>
      </div>

      {loadErr ? <p className="err">{loadErr}</p> : null}

      <section className="card" style={{ marginBottom: "var(--space-8)" }}>
        <h2>Connection</h2>
        <div className="qa">
          <div>
            <b>API key</b>
            <input
              type="password"
              autoComplete="off"
              placeholder={defaults.apiKeyConfigured ? "blank = use the configured key" : "blank = no key configured"}
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
            />
          </div>
          <div>
            <b>Base URL</b>
            <input value={baseUrl} onChange={(e) => setBaseUrl(e.target.value)} placeholder="https://openrouter.ai/api/v1" />
          </div>
          <div>
            <b>Proxy</b>
            <input value={proxy} onChange={(e) => setProxy(e.target.value)} placeholder="blank = no proxy" />
          </div>
          <div>
            <b>Model</b>
            <input list="model-suggestions" value={model} onChange={(e) => setModel(e.target.value)} />
            <datalist id="model-suggestions">
              {MODEL_SUGGESTIONS.map((m) => (
                <option key={m} value={m} />
              ))}
            </datalist>
          </div>
        </div>
      </section>

      <section className="card" style={{ marginBottom: "var(--space-8)" }}>
        <h2>Test connection</h2>
        <p className="page-kicker">
          A raw, LangChain-independent check — a plain HTTPS GET to OpenRouter's <code>/key</code> endpoint with
          just your API key. No model, no chat call, no cost. Run this first: if it fails, the problem is
          network/auth/proxy reachability itself, not the AI task pipeline below.
        </p>
        <div className="toolbar">
          <button type="button" className="primary" disabled={healthRunning} onClick={testConnection}>
            {healthRunning ? "Checking…" : "Test connection"}
          </button>
        </div>
        {healthErr ? <p className="err">{healthErr}</p> : null}
        {healthResult ? (
          <div className="kpis kpis6" style={{ marginTop: "var(--space-5)" }}>
            <div className="kpi">
              <span>Reachable</span>
              <strong className={healthResult.reachable ? "up" : "down"}>{healthResult.reachable ? "YES" : "NO"}</strong>
            </div>
            <div className="kpi">
              <span>Auth valid</span>
              <strong className={healthResult.authValid ? "up" : "down"}>{healthResult.authValid ? "YES" : "NO"}</strong>
            </div>
            <div className="kpi">
              <span>Credits remaining</span>
              <strong>{healthResult.creditsRemaining != null ? fmtMoney(healthResult.creditsRemaining) : "—"}</strong>
            </div>
            <div className="kpi">
              <span>Latency</span>
              <strong>{healthResult.latencyS != null ? `${healthResult.latencyS.toFixed(2)}s` : "—"}</strong>
            </div>
            <div className="kpi">
              <span>Key used</span>
              <strong>{healthResult.keyUsed || "none"}</strong>
            </div>
            <div className="kpi">
              <span>Proxy used</span>
              <strong>{healthResult.proxyUsed || "none"}</strong>
            </div>
          </div>
        ) : null}
        {healthResult && !healthResult.authValid && healthResult.errorDetail ? (
          <p className="err" style={{ marginTop: "var(--space-5)" }}>
            <strong>{healthResult.errorDetail.category}</strong> — {healthResult.errorDetail.explanation}
          </p>
        ) : null}
      </section>

      <section className="card" style={{ marginBottom: "var(--space-8)" }}>
        <h2>Request</h2>
        <div className="toolbar">
          <button type="button" className={mode === "raw" ? "primary" : ""} onClick={() => setMode("raw")}>
            Raw prompt
          </button>
          <button type="button" className={mode === "task" ? "primary" : ""} onClick={() => setMode("task")}>
            Task
          </button>
        </div>

        {mode === "raw" ? (
          <textarea
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            rows={4}
            style={{ width: "100%", fontFamily: "monospace", fontSize: 12, marginTop: "var(--space-5)" }}
          />
        ) : (
          <>
            <div className="toolbar" style={{ marginTop: "var(--space-5)" }}>
              {tasks.map((t) => (
                <button key={t.id} type="button" className={task === t.id ? "primary" : ""} onClick={() => selectTask(t.id)}>
                  {t.id}
                </button>
              ))}
            </div>
            <p className="page-kicker">
              Editable JSON payload sent as the task's user message. Defaults for COIN_MARKET_ANALYSIS/CHART_STRUCTURED/
              SIGNAL_CONTEXT/SIGNAL_EXPLAIN are built the same way the real pipeline does (empty live data — no network
              calls); news/research defaults are synthetic fixtures (marked <code>__fixture__</code>).
            </p>
            <textarea
              value={payloadText}
              onChange={(e) => setPayloadText(e.target.value)}
              rows={14}
              style={{ width: "100%", fontFamily: "monospace", fontSize: 12, whiteSpace: "pre" }}
            />
            {payloadErr ? <p className="err">{payloadErr}</p> : null}
          </>
        )}

        <div className="toolbar" style={{ marginTop: "var(--space-8)" }}>
          <button type="button" className="primary" disabled={running} onClick={run}>
            {running ? "Running…" : "Run"}
          </button>
        </div>
        {runErr ? <p className="err">{runErr}</p> : null}
      </section>

      {result ? (
        <section className="card" style={{ marginBottom: "var(--space-8)" }}>
          <h2>Result</h2>
          <div className="kpis kpis6">
            <div className="kpi">
              <span>Status</span>
              <strong className={result.ok ? "up" : "down"}>{result.ok ? "OK" : "FAILED"}</strong>
            </div>
            <div className="kpi">
              <span>Model</span>
              <strong>{result.model || "—"}</strong>
            </div>
            <div className="kpi">
              <span>Latency</span>
              <strong>{result.latency_s != null ? `${result.latency_s.toFixed(2)}s` : "—"}</strong>
            </div>
            <div className="kpi">
              <span>Tokens in/out</span>
              <strong>{fmtNum(result.tokens_in, 0)} / {fmtNum(result.tokens_out, 0)}</strong>
            </div>
            <div className="kpi">
              <span>Cost</span>
              <strong>{fmtMoney(result.cost_usd)}</strong>
            </div>
            <div className="kpi">
              <span>Key used</span>
              <strong>{result.keyUsed || "none"}</strong>
            </div>
          </div>
          <p className="page-kicker" style={{ marginTop: "var(--space-5)" }}>
            baseUrl: {result.baseUrlUsed || "—"} · proxy: {result.proxyUsed || "none"}
          </p>
          {!result.ok && result.errorDetail ? (
            <p className="err">
              <strong>{result.errorDetail.category}</strong> — {result.errorDetail.explanation} (raw: {result.error})
            </p>
          ) : null}
          {result.ok ? (
            <pre style={{ whiteSpace: "pre-wrap", fontSize: 12, marginTop: "var(--space-5)" }}>
              {JSON.stringify(result.data, null, 2)}
            </pre>
          ) : null}
        </section>
      ) : null}

      <section className="card">
        <h2>This session's attempts</h2>
        {history.length === 0 ? (
          <p className="page-kicker">No attempts yet.</p>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Mode</th>
                  <th>Task</th>
                  <th>Model</th>
                  <th>Status</th>
                  <th className="num">Latency</th>
                  <th className="num">Cost</th>
                  <th>Error</th>
                </tr>
              </thead>
              <tbody>
                {history.map((h, i) => (
                  <tr key={i}>
                    <td>{new Date(h.at).toLocaleTimeString()}</td>
                    <td>{h.mode}</td>
                    <td>{h.task || "—"}</td>
                    <td>{h.model}</td>
                    <td>
                      <span className={`chip ${h.ok ? "up" : "down"}`}>{h.ok ? "OK" : "FAILED"}</span>
                    </td>
                    <td className="num">{h.latency_s != null ? `${h.latency_s.toFixed(2)}s` : "—"}</td>
                    <td className="num">{fmtMoney(h.cost_usd)}</td>
                    <td>{h.errorDetail?.category || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </main>
  );
}

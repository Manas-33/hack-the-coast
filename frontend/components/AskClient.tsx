"use client";

import { useEffect, useState } from "react";
import useSWR from "swr";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { toast } from "sonner";
import { Sparkles, Database, Terminal } from "lucide-react";
import { api, fmtNum, type AskResponse, type SqlResponse } from "@/lib/api";
import { AgentTrace } from "./AgentTrace";
import { Markdown } from "./Markdown";
import { PageHeader } from "./PageHeader";

const fetcher = <T,>(url: string) => api<T>(url);

export function AskClient() {
  const [tab, setTab] = useState<"natural" | "sql">("natural");
  const [question, setQuestion] = useState("");
  const [sql, setSql] = useState("SELECT * FROM chargebacks LIMIT 10");
  const [askResp, setAskResp] = useState<AskResponse | null>(null);
  const [sqlResp, setSqlResp] = useState<SqlResponse | null>(null);
  const [busy, setBusy] = useState(false);

  const { data: suggestions } = useSWR<{ questions: string[] }>(
    "/api/ask/suggestions",
    fetcher
  );
  const { data: schema } = useSWR<{ schema_brief: string }>(
    "/api/ask/schema",
    fetcher
  );

  async function ask(q?: string) {
    const text = (q ?? question).trim();
    if (!text) return;
    setBusy(true);
    setAskResp(null);
    try {
      const r = await api<AskResponse>("/api/ask", {
        method: "POST",
        body: JSON.stringify({ question: text, mode: "auto" }),
      });
      setAskResp(r);
      setQuestion(text);
    } catch (e) {
      toast.error(`Ask failed: ${e}`);
    } finally {
      setBusy(false);
    }
  }

  async function runSql() {
    setBusy(true);
    setSqlResp(null);
    try {
      const r = await api<SqlResponse>("/api/ask/sql", {
        method: "POST",
        body: JSON.stringify({ sql }),
      });
      setSqlResp(r);
      if (r.error) toast.error(r.error);
    } catch (e) {
      toast.error(`SQL failed: ${e}`);
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
        if (tab === "natural") ask();
        else runSql();
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, question, sql]);

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Analytics agent"
        title="Ask Copilot anything"
        description="Tier-1 curated tools answer common questions deterministically. The Tier-2 NL→SQL escape hatch is sandboxed to read-only DuckDB queries you can audit before running. Nothing here writes to PoP's ERP."
      />

      <div className="inline-flex items-center gap-1 rounded-lg border border-border/60 bg-card/60 p-1 text-sm dark:bg-card/40">
        <button
          onClick={() => setTab("natural")}
          className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 transition-colors ${
            tab === "natural"
              ? "bg-primary text-primary-foreground shadow-sm"
              : "text-muted-foreground hover:text-foreground"
          }`}
        >
          <Sparkles className="h-3.5 w-3.5" />
          Natural language
        </button>
        <button
          onClick={() => setTab("sql")}
          className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 transition-colors ${
            tab === "sql"
              ? "bg-primary text-primary-foreground shadow-sm"
              : "text-muted-foreground hover:text-foreground"
          }`}
        >
          <Terminal className="h-3.5 w-3.5" />
          NL→SQL sandbox
        </button>
      </div>

      {tab === "natural" ? (
        <div className="space-y-4">
          <div className="rounded-lg border border-border/60 bg-card/30 p-4 space-y-3">
            <textarea
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="e.g. Which 5 customers cost us the most in operational chargebacks last 12 months?"
              className="w-full min-h-24 resize-y rounded-md border border-border/60 bg-background px-3 py-2 text-sm focus:outline-none focus:ring-1 focus:ring-ring"
            />
            <div className="flex items-center justify-between">
              <span className="text-[11px] text-muted-foreground">
                ⌘/Ctrl + Enter to run
              </span>
              <Button size="sm" onClick={() => ask()} disabled={busy}>
                {busy ? "Thinking…" : "Ask Copilot"}
              </Button>
            </div>
          </div>

          {suggestions && (
            <div className="flex flex-wrap gap-2">
              {suggestions.questions.map((q) => (
                <button
                  key={q}
                  onClick={() => ask(q)}
                  className="rounded-full border border-border/60 bg-card/30 px-3 py-1 text-[11px] text-muted-foreground hover:text-foreground hover:border-primary/40"
                >
                  {q}
                </button>
              ))}
            </div>
          )}

          {askResp && (
            <div className="rounded-xl border border-border/60 bg-card/80 p-5 shadow-sm space-y-4 dark:bg-card/60">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="outline" className="text-[10px]">
                  {askResp.source}
                </Badge>
                <Badge variant="secondary" className="text-[10px] font-mono">
                  {askResp.model}
                </Badge>
                <Badge variant="outline" className="text-[10px]">
                  {askResp.tool_trace.length} tool calls
                </Badge>
              </div>
              {askResp.recommendation && (
                <Markdown className="text-[15px] font-semibold leading-snug [&_p]:mb-0 [&_p]:text-foreground [&_p]:font-semibold">
                  {askResp.recommendation}
                </Markdown>
              )}
              {askResp.rationale && (
                <Markdown className="text-sm text-foreground/85">
                  {askResp.rationale}
                </Markdown>
              )}
              <div className="border-t border-border/50 pt-3">
                <div className="mb-2 text-[11px] uppercase tracking-wider text-muted-foreground">
                  Tool trace
                </div>
                <AgentTrace steps={askResp.tool_trace} />
              </div>
            </div>
          )}
        </div>
      ) : (
        <div className="space-y-4">
          <div className="rounded-lg border border-border/60 bg-card/30 p-4 space-y-3">
            <div className="text-[11px] uppercase text-muted-foreground tracking-wider flex items-center gap-2">
              <Database className="h-3.5 w-3.5" />
              Read-only DuckDB sandbox
            </div>
            <textarea
              value={sql}
              onChange={(e) => setSql(e.target.value)}
              spellCheck={false}
              className="w-full min-h-32 resize-y rounded-md border border-border/60 bg-background px-3 py-2 font-mono text-[12px] focus:outline-none focus:ring-1 focus:ring-ring"
            />
            <div className="flex items-center justify-between">
              <span className="text-[11px] text-muted-foreground">
                Single SELECT, max 200 rows. ⌘/Ctrl + Enter to run.
              </span>
              <Button size="sm" onClick={runSql} disabled={busy}>
                {busy ? "Running…" : "Run query"}
              </Button>
            </div>
          </div>

          {sqlResp && (
            <SqlResultPanel resp={sqlResp} />
          )}

          {schema && (
            <details className="rounded-lg border border-border/60 bg-card/30 p-4">
              <summary className="cursor-pointer text-sm font-medium">
                Schema brief (visible to the agent)
              </summary>
              <pre className="mt-3 overflow-x-auto whitespace-pre-wrap text-[11px] font-mono text-muted-foreground">
                {schema.schema_brief}
              </pre>
            </details>
          )}
        </div>
      )}
    </div>
  );
}

function SqlResultPanel({ resp }: { resp: SqlResponse }) {
  if (resp.error) {
    return (
      <div className="rounded-lg border border-red-500/40 bg-red-500/10 p-4 text-[12px] font-mono text-red-700 dark:text-red-300">
        {resp.error}
      </div>
    );
  }
  return (
    <div className="rounded-lg border border-border/60 bg-card/30 overflow-hidden">
      <div className="flex items-center justify-between border-b border-border/40 px-3 py-2 text-[11px] text-muted-foreground">
        <span>
          {fmtNum(resp.row_count)} rows · {resp.elapsed_ms}ms
          {resp.truncated && " · truncated"}
        </span>
        {resp.summary && <span>{resp.summary}</span>}
      </div>
      <div className="overflow-auto max-h-96">
        <table className="w-full text-[11px] font-mono">
          <thead className="bg-muted/30 text-muted-foreground sticky top-0">
            <tr>
              {resp.columns.map((c) => (
                <th key={c} className="px-2 py-1.5 text-left">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-border/40">
            {resp.rows.map((row, i) => (
              <tr key={i} className="hover:bg-muted/20">
                {resp.columns.map((c) => {
                  const v = row[c];
                  return (
                    <td key={c} className="px-2 py-1 align-top">
                      {v == null ? (
                        <span className="text-muted-foreground">∅</span>
                      ) : (
                        String(v)
                      )}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

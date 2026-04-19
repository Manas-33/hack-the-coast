import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { cn } from "@/lib/utils";

/**
 * Smart pre-processor for LLM rationales.
 *
 * LLMs frequently return:
 *   "Top customers: 1. **MDO100A**: 114202.65 USD (131 incidents) 2. **MAM803A**: ..."
 * which react-markdown parses as a single paragraph (only the leading "1." becomes
 * a list). We:
 *   1. Normalise stray "N.\n\n" → "N. "
 *   2. Split inline "N. " runs onto their own lines so we get a real <ol>.
 *   3. If a run of 3+ items all match "**LABEL**: VALUE [UNIT] (DETAIL)", we
 *      rewrite the list as a tidy markdown table.
 *   4. Single-item or pure-prose answers are left alone (rendered as a paragraph).
 */
function preprocess(src: string): string {
  if (!src) return src;
  let text = src.replace(/\r\n/g, "\n");

  // Step A — Merge orphan list markers.
  // When a line is just "N." (any amount of trailing blank lines), pull the
  // next content up onto the same line so it becomes a real list item.
  text = text.replace(
    /(^|\n)[ \t]*(\d+)\.[ \t]*\n+/g,
    (_m, prefix: string, num: string) => `${prefix}${num}. `
  );

  // If the rationale chains multiple inline enumerations (e.g. "…2. X …3. Y…"),
  // we should also pull item 1 out of the preceding prose on the split pass —
  // otherwise it gets stranded in the intro sentence and the table starts at 2.
  const hasChain = /[^\n][ \t]+[2-9]\d*\.[ \t]+[A-Za-z*_`"'$]/.test(text);

  // Step B — Split inline "N. foo  N+1. bar" chains onto their own lines so
  // react-markdown sees a real ordered list instead of one long paragraph.
  text = text.replace(
    /([^\n])[ \t]+(\d+)\.[ \t]+(?=[A-Za-z*_`"'$])/g,
    (match, prev: string, num: string) => {
      const n = Number(num);
      if (n >= 2) return `${prev}\n${num}. `;
      if (n === 1 && hasChain) return `${prev}\n${num}. `;
      return match;
    }
  );

  return convertListRunsToTables(text);
}

function convertListRunsToTables(text: string): string {
  const lines = text.split("\n");
  const out: string[] = [];
  let i = 0;
  const itemRx = /^(\d+)\.\s+(.+)$/;

  while (i < lines.length) {
    if (!itemRx.test(lines[i])) {
      out.push(lines[i]);
      i++;
      continue;
    }
    const runStart = i;
    const run: string[] = [];
    while (i < lines.length && itemRx.test(lines[i])) {
      run.push(lines[i].match(itemRx)![2]);
      i++;
    }
    const table = tryItemsToTable(run);
    if (table) {
      out.push(table);
    } else {
      for (let k = 0; k < run.length; k++) {
        out.push(`${k + 1}. ${run[k]}`);
      }
    }
    // Avoid infinite loop on pathological input
    if (runStart === i) i++;
  }
  return out.join("\n");
}

// Matches "**Label**: rest" or "Label: rest"
const LABEL_RX =
  /^(?:\*\*([^*]+?)\*\*|`([^`]+?)`|([A-Z0-9][\w./\-]{0,40}))\s*[:\-–]\s*(.+?)\s*$/;
// Matches a numeric value optionally followed by a unit. Examples:
//   "114202.65", "114,202.65 USD", "12%", "$45,000", "-$500", "3.5 days"
const VALUE_RX =
  /^(-?\$?[\d][\d.,]*)\s*([A-Za-z%/][A-Za-z%/\s]{0,14})?\s*(?:\((.+?)\))?\s*$/;

function tryItemsToTable(items: string[]): string | null {
  if (items.length < 3) return null;

  type Parsed = { label: string; value: string; unit: string; detail: string };
  const rows: Parsed[] = [];
  for (const raw of items) {
    const m = raw.match(LABEL_RX);
    if (!m) return null;
    const label = (m[1] ?? m[2] ?? m[3] ?? "").trim();
    const rest = m[4].trim();
    const vm = rest.match(VALUE_RX);
    if (!vm) return null;
    rows.push({
      label,
      value: vm[1],
      unit: (vm[2] ?? "").trim(),
      detail: (vm[3] ?? "").trim(),
    });
  }

  const hasUnit = rows.some((r) => r.unit);
  const hasDetail = rows.some((r) => r.detail);

  const headers = ["#", "Item", "Value"];
  if (hasUnit) headers.push("Unit");
  if (hasDetail) headers.push("Detail");

  const sep = headers
    .map((_, idx) => {
      if (idx === 0) return ":---";
      if (idx === 1) return ":---";
      if (headers[idx] === "Detail") return ":---";
      return "---:";
    })
    .join(" | ");

  const body = rows
    .map((r, i) => {
      const cells = [String(i + 1), `**${r.label}**`, formatValue(r.value)];
      if (hasUnit) cells.push(r.unit || "—");
      if (hasDetail) cells.push(r.detail || "—");
      return `| ${cells.join(" | ")} |`;
    })
    .join("\n");

  return `| ${headers.join(" | ")} |\n| ${sep} |\n${body}`;
}

function formatValue(v: string): string {
  const hasDollar = v.includes("$");
  const cleaned = v.replace(/[$,\s]/g, "");
  const n = Number(cleaned);
  if (!Number.isFinite(n)) return v;
  // Round off floating-point noise like 94237.2799999999
  const rounded = Math.round(n * 100) / 100;
  const hasDecimal = Math.abs(rounded - Math.round(rounded)) > 1e-9;
  const abs = Math.abs(rounded).toLocaleString(undefined, {
    minimumFractionDigits: hasDecimal ? 2 : 0,
    maximumFractionDigits: 2,
  });
  const sign = rounded < 0 ? "-" : "";
  return hasDollar ? `${sign}$${abs}` : `${sign}${abs}`;
}

export function Markdown({
  children,
  className,
}: {
  children: string;
  className?: string;
}) {
  const source = preprocess(children ?? "");
  return (
    <div
      className={cn(
        "prose-sm max-w-none text-sm leading-relaxed text-foreground/90",
        className
      )}
    >
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        components={{
          p: ({ children }) => (
            <p className="mb-2 last:mb-0 leading-relaxed text-foreground/90">
              {children}
            </p>
          ),
          strong: ({ children }) => (
            <strong className="font-semibold text-foreground">{children}</strong>
          ),
          em: ({ children }) => <em className="italic">{children}</em>,
          a: ({ href, children }) => (
            <a
              href={href}
              target="_blank"
              rel="noopener noreferrer"
              className="text-primary underline decoration-primary/40 underline-offset-2 hover:decoration-primary"
            >
              {children}
            </a>
          ),
          ul: ({ children }) => (
            <ul className="my-2 ml-4 list-disc space-y-1 marker:text-muted-foreground/70">
              {children}
            </ul>
          ),
          ol: ({ children }) => (
            <ol className="my-2 ml-4 list-decimal space-y-1 tabular-nums marker:text-muted-foreground/70">
              {children}
            </ol>
          ),
          li: ({ children }) => (
            <li className="pl-1 leading-relaxed text-foreground/90">{children}</li>
          ),
          code: ({ className: codeClass, children, ...props }) => {
            const isBlock = (codeClass ?? "").includes("language-");
            if (isBlock) {
              return (
                <code
                  className={cn(
                    "block overflow-x-auto rounded-md border border-border/60 bg-muted/50 px-3 py-2 font-mono text-[12px] leading-snug",
                    codeClass
                  )}
                  {...props}
                >
                  {children}
                </code>
              );
            }
            return (
              <code
                className="rounded border border-border/60 bg-muted/60 px-1 py-[1px] font-mono text-[0.85em] text-foreground"
                {...props}
              >
                {children}
              </code>
            );
          },
          pre: ({ children }) => (
            <pre className="my-2 overflow-x-auto rounded-lg border border-border/60 bg-muted/40 p-3 font-mono text-[12px] leading-snug">
              {children}
            </pre>
          ),
          h1: ({ children }) => (
            <h3 className="mt-3 mb-1.5 font-heading text-base font-semibold">
              {children}
            </h3>
          ),
          h2: ({ children }) => (
            <h3 className="mt-3 mb-1.5 font-heading text-base font-semibold">
              {children}
            </h3>
          ),
          h3: ({ children }) => (
            <h4 className="mt-2 mb-1 font-heading text-sm font-semibold">
              {children}
            </h4>
          ),
          h4: ({ children }) => (
            <h4 className="mt-2 mb-1 font-heading text-sm font-semibold">
              {children}
            </h4>
          ),
          blockquote: ({ children }) => (
            <blockquote className="my-2 border-l-2 border-primary/40 bg-primary/[0.04] px-3 py-1.5 text-foreground/80">
              {children}
            </blockquote>
          ),
          hr: () => <hr className="my-3 border-border/60" />,
          table: ({ children }) => (
            <div className="my-3 overflow-x-auto rounded-lg border border-border/60 bg-card/60 shadow-sm dark:bg-card/40">
              <table className="w-full border-collapse text-[12.5px]">
                {children}
              </table>
            </div>
          ),
          thead: ({ children }) => (
            <thead className="bg-muted/50 text-[10.5px] uppercase tracking-[0.08em] text-muted-foreground">
              {children}
            </thead>
          ),
          tbody: ({ children }) => (
            <tbody className="divide-y divide-border/50">{children}</tbody>
          ),
          tr: ({ children }) => (
            <tr className="hover:bg-muted/30">{children}</tr>
          ),
          th: ({ children, style }) => (
            <th
              className="px-3 py-2 text-left font-medium"
              style={style}
            >
              {children}
            </th>
          ),
          td: ({ children, style }) => {
            // Right-align numeric-looking cells (unless markdown set a style)
            const text = typeof children === "string" ? children : "";
            const isNumber =
              !style && /^\s*-?\$?[\d][\d.,]*\s*[A-Za-z%/]*\s*$/.test(text);
            return (
              <td
                className={cn(
                  "px-3 py-2 align-top",
                  isNumber && "text-right font-mono tabular-nums"
                )}
                style={style}
              >
                {children}
              </td>
            );
          },
        }}
      >
        {source}
      </ReactMarkdown>
    </div>
  );
}

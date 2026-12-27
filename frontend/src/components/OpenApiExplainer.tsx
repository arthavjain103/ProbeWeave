import { useEffect, useRef, useState, type ReactNode } from "react";

import { Badge } from "./ui";
import { cn } from "@/lib/utils";

const YAML_LINES = [
  "openapi: 3.0.0",
  "info:",
  "  title: User API",
  "  version: 1.0.0",
  "  description: Users, profiles, and roles",
  "servers:",
  "  - url: http://localhost:8001",
  "    description: Local development",
  "paths:",
  "  /users:",
  "    post:",
  "      summary: Create a user",
  "      requestBody:",
  "        required: true",
  "        content:",
  "          application/json:",
  "            schema:",
  "              type: object",
  "              required:",
  "                - name",
  "                - email",
  "              properties:",
  "                name:",
  "                  type: string",
  "                email:",
  "                  type: string",
  "                  format: email",
  "                role:",
  "                  type: string",
  "                  enum: [user, manager]",
  "      responses:",
  "        '201':",
  "          description: User created",
  "          content:",
  "            application/json:",
  "              schema:",
  "                $ref: '#/components/schemas/User'",
  "        '400':",
  "          description: Validation error",
  "  /users/{user_id}:",
  "    get:",
  "      summary: Get a user by id",
  "      parameters:",
  "        - name: user_id",
  "          in: path",
  "          required: true",
  "          schema:",
  "            type: integer",
  "      security:",
  "        - BearerAuth: []",
  "      responses:",
  "        '200':",
  "          description: User found",
  "          content:",
  "            application/json:",
  "              schema:",
  "                $ref: '#/components/schemas/User'",
  "        '404':",
  "          description: User not found",
  "components:",
  "  schemas:",
  "    User:",
  "      type: object",
  "      properties:",
  "        id:",
  "          type: integer",
  "        name:",
  "          type: string",
  "        email:",
  "          type: string",
  "        role:",
  "          type: string",
  "  securitySchemes:",
  "    BearerAuth:",
  "      type: http",
  "      scheme: bearer",
];

const YAML_TEXT = YAML_LINES.join("\n");

function findLine(needle: string, from = 0): number {
  const idx = YAML_LINES.findIndex((line, i) => i >= from && line.includes(needle));
  return idx === -1 ? 0 : idx;
}

function rangeUntil(startNeedle: string, endNeedle: string): [number, number] {
  const start = findLine(startNeedle);
  const end = findLine(endNeedle, start + 1);
  return [start, Math.max(start, end - 1)];
}

interface SectionInfo {
  id: string;
  key: string;
  title: string;
  body: string;
  ranges: [number, number][];
}

const SECTIONS: SectionInfo[] = [
  {
    id: "info",
    key: "info",
    title: "Info — name and version",
    body: "Identifies the API: its title, version, and a short description. QA Agent reads this first to label specs and runs.",
    ranges: [rangeUntil("info:", "servers:")],
  },
  {
    id: "servers",
    key: "servers",
    title: "Servers — base URL",
    body: "Where the API lives. QA Agent executes tests against your project's base URL, so this tells it which environment the spec describes.",
    ranges: [rangeUntil("servers:", "paths:")],
  },
  {
    id: "security",
    key: "security",
    title: "Security — who can call it",
    body: "Declares the authentication the endpoint expects (here, a bearer token). QA Agent uses this to mark endpoints protected and test unauthenticated access.",
    ranges: [
      [findLine("security:"), findLine("security:") + 1],
      [findLine("securitySchemes:"), YAML_LINES.length - 1],
    ],
  },
  {
    id: "paths",
    key: "paths",
    title: "Paths — available endpoints",
    body: "Every route the API exposes, grouped by URL. Each path lists its operations (GET, POST, …) — this is the map QA Agent tests against.",
    ranges: [
      [findLine("/users:"), findLine("summary: Create a user")],
      [findLine("/users/{user_id}:"), findLine("summary: Get a user by id")],
    ],
  },
  {
    id: "parameters",
    key: "parameters",
    title: "Parameters — endpoint inputs",
    body: "Inputs that travel in the URL: path, query, or header values, whether each is required, and its type. QA Agent turns these into positive and negative test cases.",
    ranges: [rangeUntil("parameters:", "security:")],
  },
  {
    id: "requestBody",
    key: "requestBody",
    title: "Request body — sent data",
    body: "The payload a POST/PUT sends: which fields exist, which are required, and their types. QA Agent builds valid bodies from this and probes boundary values.",
    ranges: [rangeUntil("requestBody:", "responses:")],
  },
  {
    id: "responses",
    key: "responses",
    title: "Responses — expected results",
    body: "Status codes and response bodies the API should return. QA Agent compares actual responses against these expectations on every run.",
    ranges: [
      [findLine("responses:"), findLine("/users/{user_id}:") - 1],
      [findLine("responses:", findLine("/users/{user_id}:")), findLine("components:") - 1],
    ],
  },
  {
    id: "schemas",
    key: "schemas",
    title: "Components — reusable schemas",
    body: "Shared building blocks like the User object, referenced with $ref so every endpoint describes data the same way. QA Agent validates responses against these shapes.",
    ranges: [[findLine("components:"), findLine("securitySchemes:") - 1]],
  },
];

const FLOW_STEPS = [
  {
    title: "OpenAPI file",
    body: "Upload a spec — or import a Postman collection, converted to OpenAPI automatically.",
  },
  {
    title: "Endpoint analysis",
    body: "Endpoints, parameters, schemas, and security requirements are parsed from the file.",
  },
  {
    title: "Test generation",
    body: "Deterministic cases are generated, plus an LLM-proposed RBAC matrix for your approval.",
  },
  {
    title: "API execution",
    body: "Tests run with per-role credentials against your authorized environment only.",
  },
  {
    title: "Test report",
    body: "Results, regressions, and replay-verified security findings in one report.",
  },
];

function tokenizeValue(value: string): ReactNode {
  const trimmed = value.trim();
  if (
    (trimmed.startsWith("'") && trimmed.endsWith("'")) ||
    (trimmed.startsWith('"') && trimmed.endsWith('"'))
  ) {
    return <span className="text-emerald-300">{value}</span>;
  }
  if (/^(true|false)$/.test(trimmed) || /^-?\d+(\.\d+)?$/.test(trimmed)) {
    return <span className="text-amber-200">{value}</span>;
  }
  if (trimmed.startsWith("[") && trimmed.endsWith("]")) {
    const inner = trimmed.slice(1, -1).split(",").map((part) => part.trim());
    return (
      <span>
        <span className="text-slate-400">[</span>
        {inner.map((part, i) => (
          <span key={i}>
            <span className="text-slate-200">{part}</span>
            {i < inner.length - 1 ? <span className="text-slate-500">, </span> : null}
          </span>
        ))}
        <span className="text-slate-400">]</span>
      </span>
    );
  }
  return <span className="text-slate-200">{value}</span>;
}

function renderYAMLLine(line: string, lineKey: number): ReactNode {
  const indentMatch = /^(\s*)(.*)$/.exec(line);
  const indent = indentMatch?.[1] ?? "";
  const rest = indentMatch?.[2] ?? line;
  const tokens: ReactNode[] = [];
  let consumed = indent;

  const pushIndent = () => {
    if (consumed) tokens.push(<span key="indent">{consumed}</span>);
  };

  if (rest.startsWith("- ")) {
    pushIndent();
    tokens.push(
      <span key="dash" className="text-slate-400">
        -
      </span>,
    );
    tokens.push(<span key="space"> </span>);
    const afterDash = rest.slice(2);
    const colonIdx = afterDash.search(/:(\s|$)/);
    if (colonIdx !== -1) {
      tokens.push(
        <span key="k" className="text-sky-300">
          {afterDash.slice(0, colonIdx)}
        </span>,
        <span key="c" className="text-slate-500">
          :
        </span>,
      );
      const value = afterDash.slice(colonIdx + 1);
      if (value.trim()) tokens.push(<span key="v">{tokenizeValue(value)}</span>);
    } else {
      tokens.push(<span key="v">{tokenizeValue(afterDash)}</span>);
    }
    return <>{tokens}</>;
  }

  pushIndent();
  const colonIdx = rest.search(/:(\s|$)/);
  if (colonIdx === -1) {
    tokens.push(<span key="v">{tokenizeValue(rest)}</span>);
    return <>{tokens}</>;
  }
  tokens.push(
    <span key="k" className="text-sky-300">
      {rest.slice(0, colonIdx)}
    </span>,
    <span key="c" className="text-slate-500">
      :
    </span>,
  );
  const value = rest.slice(colonIdx + 1);
  if (value.trim()) tokens.push(<span key="v">{tokenizeValue(value)}</span>);
  void lineKey;
  return <>{tokens}</>;
}

export function OpenApiExplainer() {
  const [activeId, setActiveId] = useState("paths");
  const [copied, setCopied] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const copiedTimer = useRef<number | null>(null);

  const active = SECTIONS.find((s) => s.id === activeId) ?? SECTIONS[0];
  const activeLines = new Set<number>();
  for (const [start, end] of active.ranges) {
    for (let i = start; i <= end; i++) activeLines.add(i);
  }

  useEffect(() => {
    const container = scrollRef.current;
    if (!container || active.ranges.length === 0) return;
    const firstLine = active.ranges[0][0];
    container.scrollTo({ top: Math.max(0, firstLine * 20 - 60), behavior: "smooth" });
  }, [active]);

  useEffect(() => {
    return () => {
      if (copiedTimer.current) window.clearTimeout(copiedTimer.current);
    };
  }, []);

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(YAML_TEXT);
    } catch {
      const textarea = document.createElement("textarea");
      textarea.value = YAML_TEXT;
      document.body.appendChild(textarea);
      textarea.select();
      document.execCommand("copy");
      document.body.removeChild(textarea);
    }
    setCopied(true);
    copiedTimer.current = window.setTimeout(() => setCopied(false), 2000);
  }

  return (
    <section id="openapi" className="scroll-mt-20 border-t border-border py-14">
      <div className="max-w-2xl">
        <h2 className="text-2xl font-semibold tracking-tight text-ink">What is openapi.yaml?</h2>
        <p className="mt-1 text-sm font-medium text-accent">
          Your API&rsquo;s blueprint. The starting point of intelligent API testing.
        </p>
        <p className="mt-2 text-sm leading-relaxed text-ink-muted">
          An OpenAPI file describes an API in a standard format: its endpoints, the parameters
          and request bodies they accept, the authentication they require, the data schemas they
          use, and the responses you should expect. QA Agent reads that blueprint and turns it
          into executable tests — no test code to write by hand.
        </p>
      </div>

      <div className="mt-8 grid items-start gap-5 lg:grid-cols-[1.15fr_0.85fr]">
        {/* Code panel — sticky on desktop so it stays beside the scrolling cards */}
        <div className="flex flex-col overflow-hidden rounded-xl border border-slate-800 bg-slate-900 shadow-sm lg:sticky lg:top-24">
          <div className="flex items-center gap-2 border-b border-slate-800 px-4 py-2.5">
            <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-slate-700" />
            <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-slate-700" />
            <span aria-hidden="true" className="h-2.5 w-2.5 rounded-full bg-slate-700" />
            <span className="ml-2 font-mono text-xs text-slate-300">openapi.yaml</span>
            <Badge tone="blue">OpenAPI 3.0</Badge>
            <button
              type="button"
              onClick={handleCopy}
              className="ml-auto rounded-md border border-slate-700 px-2.5 py-1 text-xs font-medium text-slate-200 transition-colors hover:border-slate-500 hover:bg-slate-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-blue-400/50"
            >
              {copied ? "Copied!" : "Copy code"}
            </button>
          </div>
          <div
            ref={scrollRef}
            className="max-h-[560px] min-h-[420px] flex-1 overflow-auto py-3 lg:max-h-[calc(100vh-10rem)]"
          >
            {YAML_LINES.map((line, i) => (
              <div
                key={i}
                className={cn(
                  "flex font-mono text-[13px] leading-5",
                  activeLines.has(i) && "bg-blue-400/15 shadow-[inset_2px_0_0_#60A5FA]",
                )}
              >
                <span className="w-10 shrink-0 pr-4 text-right text-slate-600 select-none">
                  {i + 1}
                </span>
                <code className="pr-4 whitespace-pre text-slate-200">{renderYAMLLine(line, i)}</code>
              </div>
            ))}
          </div>
        </div>

        {/* Section cards */}
        <div className="space-y-2.5">
          {SECTIONS.map((section) => {
            const isActive = section.id === activeId;
            return (
              <button
                key={section.id}
                type="button"
                aria-pressed={isActive}
                onClick={() => setActiveId(section.id)}
                className={cn(
                  "w-full rounded-lg border p-3.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40",
                  isActive
                    ? "border-accent bg-accent-soft"
                    : "border-border bg-surface hover:border-border-strong hover:bg-background",
                )}
              >
                <span className="flex items-center gap-2">
                  <code className="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[11px] text-sky-300">
                    {section.key}
                  </code>
                  <span className="text-sm font-medium text-ink">{section.title}</span>
                </span>
                <span className="mt-1 block text-sm leading-relaxed text-ink-muted">
                  {section.body}
                </span>
              </button>
            );
          })}
          <p className="pt-1 text-xs text-ink-faint">
            Click a section to highlight it in the file. This exact structure is what API
            Sentinel parses when you upload a spec (or a Postman collection, converted to this
            shape automatically).
          </p>
        </div>
      </div>

      {/* How QA Agent uses it */}
      <div className="mt-10">
        <h3 className="text-base font-semibold tracking-tight text-ink">How QA Agent uses it</h3>
        <ol className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          {FLOW_STEPS.map((step, i) => (
            <li
              key={step.title}
              className="relative rounded-lg border border-border bg-surface p-4"
            >
              <span className="flex h-6 w-6 items-center justify-center rounded-full bg-accent-soft text-xs font-semibold text-accent">
                {i + 1}
              </span>
              <p className="mt-2.5 text-sm font-medium text-ink">{step.title}</p>
              <p className="mt-1 text-sm leading-relaxed text-ink-muted">{step.body}</p>
              {i < FLOW_STEPS.length - 1 ? (
                <span
                  aria-hidden="true"
                  className="absolute top-1/2 -right-2.5 z-10 hidden -translate-y-1/2 text-ink-faint lg:block"
                >
                  →
                </span>
              ) : null}
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

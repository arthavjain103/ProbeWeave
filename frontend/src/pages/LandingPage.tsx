import { Mascot } from "page-mascot";
import { Link } from "react-router-dom";

import { useAuth } from "../auth/AuthProvider";
import { AuroraText } from "@/components/ui/aurora-text";
import { Dither } from "@/components/ui/dither";
import { ScrollVelocityContainer, ScrollVelocityRow } from "@/components/ui/scroll-based-velocity";
import { SmoothCursor } from "@/components/ui/smooth-cursor";
import { Badge } from "../components/ui";
import { ComparisonUseCases } from "../components/ComparisonUseCases";
import { OpenApiExplainer } from "../components/OpenApiExplainer";

const primaryCta =
  "inline-flex items-center justify-center rounded-md border border-accent bg-accent px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-accent-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40";
const secondaryCta =
  "inline-flex items-center justify-center rounded-md border border-border-strong bg-surface px-4 py-2 text-sm font-medium text-ink transition-colors hover:bg-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40";

const FEATURES = [
  {
    title: "Spec ingestion",
    body: "Upload OpenAPI 3.x JSON/YAML — or import a Postman collection. Endpoints, parameters, and schemas are parsed automatically, with clear validation errors when a file is malformed.",
  },
  {
    title: "Deterministic test generation",
    body: "Positive, negative, boundary, and response-check cases are generated from the spec — the same spec always produces the same tests. No LLM required.",
  },
  {
    title: "Safe execution",
    body: "Runs go through an HTTPX engine with a host allowlist, GET-only default, timeouts, response-size caps, and bounded concurrency.",
  },
  {
    title: "Regression detection",
    body: "Re-run stored tests and compare with the previous run. Every test is classified: still passing, newly failing, newly fixed, or flaky.",
  },
  {
    title: "Replay-verified security findings",
    body: "Describe your roles in plain language and API Sentinel proposes a role-permission matrix for your approval — then deterministic, replay-verified checks test authentication, authorization, and ownership against it.",
  },
  {
    title: "Human-approved fixes",
    body: "Fix suggestions are reviewed by a person — approve, reject, export as a .patch. Nothing is ever applied to your code automatically.",
  },
];

const STEPS = [
  {
    title: "Create a project",
    body: "Point API Sentinel at your API's base URL and mark it authorized if you want security scanning.",
  },
  {
    title: "Upload your spec",
    body: "Drop in your OpenAPI file. API Sentinel parses it, diffs it against the previous version, and generates the test suite.",
  },
  {
    title: "Run and review",
    body: "Execute tests, inspect results and regressions, verify security findings, and review proposed fixes — all in one report.",
  },
];

const SAFEGUARDS = [
  "Host allowlist — only approved hosts can be targeted",
  "GET-only by default — non-GET methods need explicit opt-in",
  "Per-request timeouts, response-size caps, and per-run request limits",
  "Redirects are never followed automatically",
  "Test credentials encrypted at rest and never shown in the dashboard",
  "Finding evidence is redacted before it reaches the UI or reports",
];

const PREVIEW_ROWS = [
  { label: "GET /items/{id} — valid request", meta: "positive", tone: "green" as const, text: "Passed" },
  { label: "GET /profile — missing auth rejected", meta: "security", tone: "green" as const, text: "Passed" },
  { label: "POST /items — boundary price", meta: "boundary", tone: "amber" as const, text: "Flaky" },
  { label: "GET /admin/users — role check", meta: "security", tone: "red" as const, text: "Confirmed finding" },
];

export function LandingPage() {
  const { authenticated } = useAuth();
  const primaryHref = authenticated ? "/projects" : "/login";
  const primaryLabel = authenticated ? "Open dashboard" : "Start testing";

  return (
    <div className="min-h-screen">
      {/* Header */}
      <header className="sticky top-0 z-40 border-b border-border bg-background/90 backdrop-blur-sm">
        <div className="mx-auto flex max-w-6xl items-center gap-6 px-4 py-3 sm:px-6">
          <Link to="/" className="text-sm font-semibold tracking-tight text-ink">
            API <span className="text-accent">Sentinel</span>
          </Link>
          <nav aria-label="Landing" className="hidden items-center gap-5 text-sm text-ink-muted md:flex">
            <a href="#features" className="transition-colors hover:text-ink">Features</a>
            <a href="#how" className="transition-colors hover:text-ink">How it works</a>
            <a href="#openapi" className="transition-colors hover:text-ink">OpenAPI YAML</a>
            <a href="#security" className="transition-colors hover:text-ink">Security</a>
          </nav>
          <div className="ml-auto flex items-center gap-2">
            {authenticated ? (
              <Link to="/projects" className={secondaryCta}>Dashboard</Link>
            ) : (
              <Link to="/login" className={secondaryCta}>Sign in</Link>
            )}
            <Link to={primaryHref} className={primaryCta}>{primaryLabel}</Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 sm:px-6">
        {/* Hero */}
        <section className="pt-16 pb-14 text-center sm:pt-20">
          <Badge tone="blue">OpenAPI-driven API testing</Badge>
          <h1 className="mx-auto mt-5 max-w-3xl text-4xl leading-tight font-semibold tracking-tight text-ink sm:text-5xl">
            Ship APIs with <AuroraText>confidence</AuroraText>, not crossed fingers.
          </h1>
          <p className="mx-auto mt-4 max-w-2xl text-base leading-relaxed text-ink-muted sm:text-lg">
            Upload your OpenAPI spec and API Sentinel generates deterministic tests, runs them
            safely against your API, verifies security findings by replay, and tracks regressions
            between versions.
          </p>
          <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
            <Link to={primaryHref} className={primaryCta}>{primaryLabel}</Link>
            <a href="#how" className={secondaryCta}>See how it works</a>
          </div>
          <p className="mt-3 text-xs text-ink-faint">Self-hosted · No LLM required · Runs locally with Docker</p>
        </section>

        {/* Product preview */}
        <section aria-label="Product preview" className="relative pb-16">
          {/* TV mascot (page-mascot, MIT) — follows the cursor, boop it */}
          <div className="absolute -top-12 right-24 z-10 hidden lg:right-40 lg:block">
            <Mascot
              directions="/mascots/tv-directions.webp"
              reactions="/mascots/tv-reactions.webp"
              size={112}
              label="TV mascot"
            />
          </div>
          <div aria-hidden="true" className="overflow-hidden rounded-xl border border-border bg-surface shadow-sm">
            <div className="flex items-center gap-2 border-b border-border px-4 py-2.5">
              <span className="h-2.5 w-2.5 rounded-full bg-border-strong" />
              <span className="h-2.5 w-2.5 rounded-full bg-border-strong" />
              <span className="h-2.5 w-2.5 rounded-full bg-border-strong" />
              <span className="ml-3 text-xs font-medium text-ink-muted">API Sentinel — Run #42</span>
              <span className="ml-auto"><Badge tone="green">Completed</Badge></span>
            </div>
            <div className="grid gap-0 sm:grid-cols-[180px_1fr]">
              <div className="hidden border-r border-border px-4 py-4 sm:block">
                {["Projects", "API Specs", "Test Runs", "Security Findings", "Fix Suggestions"].map((item, i) => (
                  <p
                    key={item}
                    className={`rounded-md px-2 py-1.5 text-sm ${i === 2 ? "bg-accent-soft font-medium text-accent" : "text-ink-muted"}`}
                  >
                    {item}
                  </p>
                ))}
              </div>
              <div className="px-4 py-4">
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {[
                    ["Pass rate", "96.2%"],
                    ["Tests", "104 / 108"],
                    ["Avg response", "84 ms"],
                    ["P95 response", "210 ms"],
                  ].map(([label, value]) => (
                    <div key={label} className="rounded-md border border-border px-3 py-2.5">
                      <p className="text-[11px] font-medium tracking-wide text-ink-muted uppercase">{label}</p>
                      <p className="mt-0.5 text-sm font-semibold text-ink">{value}</p>
                    </div>
                  ))}
                </div>
                <div className="mt-4 divide-y divide-border rounded-md border border-border">
                  {PREVIEW_ROWS.map((row) => (
                    <div key={row.label} className="flex items-center gap-3 px-3 py-2">
                      <span className="min-w-0 flex-1 truncate font-mono text-xs text-ink">{row.label}</span>
                      <span className="hidden text-xs text-ink-faint sm:inline">{row.meta}</span>
                      <Badge tone={row.tone}>{row.text}</Badge>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Capability strip */}
        <section aria-label="Capabilities" className="border-y border-border py-5">
          <p className="flex flex-wrap items-center justify-center gap-x-6 gap-y-2 text-sm text-ink-muted">
            <span>OpenAPI 3.x</span><span aria-hidden="true" className="text-border-strong">·</span>
            <span>Deterministic generation</span><span aria-hidden="true" className="text-border-strong">·</span>
            <span>Replay-verified findings</span><span aria-hidden="true" className="text-border-strong">·</span>
            <span>Regression classification</span><span aria-hidden="true" className="text-border-strong">·</span>
            <span>Human-approved fixes</span>
          </p>
        </section>

        {/* Scroll velocity strip */}
        <section aria-hidden="true" className="relative overflow-hidden py-10">
          <ScrollVelocityContainer className="text-2xl leading-[1.3] font-semibold tracking-tight text-ink/70 md:text-4xl">
            <ScrollVelocityRow baseVelocity={1} direction={1}>
              OpenAPI • Postman imports • RBAC testing • Replay-verified • Regression tracking •&nbsp;
            </ScrollVelocityRow>
            <ScrollVelocityRow baseVelocity={1} direction={-1}>
              Deterministic tests • Safe execution • Human-approved fixes •&nbsp;
            </ScrollVelocityRow>
          </ScrollVelocityContainer>
          <div
            className="pointer-events-none absolute inset-y-0 left-0 w-1/4"
            style={{ background: "linear-gradient(to right, #f8f7f4, transparent)" }}
          />
          <div
            className="pointer-events-none absolute inset-y-0 right-0 w-1/4"
            style={{ background: "linear-gradient(to left, #f8f7f4, transparent)" }}
          />
        </section>

        {/* Features */}
        <section id="features" className="scroll-mt-20 py-14">
          <h2 className="text-2xl font-semibold tracking-tight text-ink">Everything between spec and ship</h2>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-ink-muted">
            One loop: parse the spec, generate tests, execute safely, verify findings, and show
            you exactly what changed since the last run.
          </p>
          <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((feature) => (
              <div key={feature.title} className="rounded-lg border border-border bg-surface p-5">
                <h3 className="text-sm font-semibold text-ink">{feature.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-ink-muted">{feature.body}</p>
              </div>
            ))}
          </div>
        </section>

        <ComparisonUseCases />

        {/* How it works */}
        <section id="how" className="scroll-mt-20 border-t border-border py-14">
          <h2 className="text-2xl font-semibold tracking-tight text-ink">From spec to report in three steps</h2>
          <div className="mt-8 grid gap-4 md:grid-cols-3">
            {STEPS.map((step, i) => (
              <div key={step.title} className="rounded-lg border border-border bg-surface p-5">
                <p className="text-xs font-semibold tracking-wide text-accent">STEP {i + 1}</p>
                <h3 className="mt-2 text-sm font-semibold text-ink">{step.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-ink-muted">{step.body}</p>
              </div>
            ))}
          </div>
          <div className="mt-6 overflow-hidden rounded-lg border border-border bg-surface">
            <p className="border-b border-border px-4 py-2 text-xs font-medium tracking-wide text-ink-muted uppercase">
              Prefer the command line?
            </p>
            <pre className="overflow-x-auto px-4 py-3 font-mono text-xs leading-relaxed text-ink">
{`sentinel run --spec openapi.yaml --base-url http://localhost:8001 --report report.html`}
            </pre>
          </div>
        </section>

        <OpenApiExplainer />

        {/* Security */}
        <section id="security" className="scroll-mt-20 border-t border-border py-14">
          <div className="grid gap-8 md:grid-cols-2">
            <div>
              <h2 className="text-2xl font-semibold tracking-tight text-ink">Aggressive about coverage. Conservative about safety.</h2>
              <p className="mt-2 text-sm leading-relaxed text-ink-muted">
                A testing tool should never become the risk. API Sentinel refuses unsafe targets,
                caps every run, and keeps credentials out of reports — findings are only marked
                confirmed when they reproduce on replay.
              </p>
            </div>
            <ul className="space-y-2.5">
              {SAFEGUARDS.map((item) => (
                <li key={item} className="flex gap-2.5 text-sm text-ink">
                  <span aria-hidden="true" className="mt-0.5 text-accent">✓</span>
                  <span>{item}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* CTA */}
        <section className="border-t border-border py-14">
          <div className="relative isolate flex min-h-[360px] flex-col items-center justify-center overflow-hidden rounded-xl border border-border px-6 py-12 text-center select-none">
            <Dither
              pattern="horizon"
              colors={["#EFF6FF", "#BFDBFE", "#60A5FA"]}
              className="[--dither-low:#EFF6FF] [--dither-mid:#BFDBFE] [--dither-high:#60A5FA]"
            />
            <div className="relative z-10 flex flex-col items-center">
              <h2 className="max-w-xl text-2xl font-semibold tracking-tight text-balance text-ink sm:text-3xl">
                Run your first suite in <AuroraText>minutes</AuroraText>
              </h2>
              <p className="mx-auto mt-2 max-w-xl text-sm leading-relaxed text-balance text-ink-muted">
                Create a project, upload your OpenAPI spec, and get a deterministic test suite with
                an HTML report — locally, in one Docker command.
              </p>
              <div className="mt-6 flex flex-wrap items-center justify-center gap-3">
                <Link
                  to={primaryHref}
                  className="inline-flex h-9 items-center justify-center rounded-full bg-accent px-4 text-sm font-medium whitespace-nowrap text-white transition-colors hover:bg-accent-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40 md:h-10 md:px-5"
                >
                  {primaryLabel}
                </Link>
                <a
                  href="#features"
                  className="inline-flex h-9 items-center justify-center rounded-full border border-border-strong bg-white/80 px-4 text-sm font-medium whitespace-nowrap text-ink backdrop-blur transition-colors hover:bg-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40 md:h-10 md:px-5"
                >
                  Explore features
                </a>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-border">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-4 px-4 py-5 text-sm text-ink-muted sm:px-6">
          <span className="font-medium text-ink">API <span className="text-accent">Sentinel</span></span>
          <span>OpenAPI-driven API testing, security checks, and regression tracking.</span>
          <nav aria-label="Footer" className="ml-auto flex gap-4">
            <a href="#features" className="hover:text-ink">Features</a>
            <a href="#compare" className="hover:text-ink">Why us</a>
            <a href="#use-cases" className="hover:text-ink">Use cases</a>
            <a href="#security" className="hover:text-ink">Security</a>
            <Link to="/login" className="hover:text-ink">Sign in</Link>
          </nav>
        </div>
      </footer>

      <SmoothCursor />
    </div>
  );
}

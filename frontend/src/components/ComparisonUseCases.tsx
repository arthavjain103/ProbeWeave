import type { ReactNode } from "react";

const COMPARISON_ROWS: { capability: string; manual: string; sentinel: string }[] = [
  {
    capability: "Test authoring",
    manual: "Hand-written collections and scripts, one per endpoint",
    sentinel: "Auto-generated from your OpenAPI or Postman spec — positive, negative, boundary",
  },
  {
    capability: "When the API changes",
    manual: "Collections drift out of date; someone updates them by hand",
    sentinel: "Spec diffing versions every upload; unchanged tests are reused automatically",
  },
  {
    capability: "Regression detection",
    manual: "Re-run everything and eyeball the results",
    sentinel: "Automatic classification vs the previous run — newly failing, newly fixed, flaky",
  },
  {
    capability: "Security checks",
    manual: "Ad-hoc manual probes, easy to miss endpoints",
    sentinel: "Auth, BOLA, and authorization checks on every spec endpoint, replay-verified",
  },
  {
    capability: "Role access testing",
    manual: "Swap tokens by hand and trust your memory",
    sentinel: "LLM-proposed RBAC matrix with QA approval, probed with each role's credentials",
  },
  {
    capability: "Credentials",
    manual: "Tokens sitting in shared collections and chats",
    sentinel: "Encrypted at rest, never shown in the dashboard or reports",
  },
  {
    capability: "Reporting",
    manual: "Screenshots and exports scattered across tools",
    sentinel: "One HTML report plus full run history in the dashboard",
  },
];

function Icon({ children }: { children: ReactNode }) {
  return (
    <svg
      width="22"
      height="22"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

const USE_CASES: {
  audience: string;
  title: string;
  pitch: string;
  bullets: string[];
  icon: ReactNode;
  href: string;
  linkLabel: string;
  featured?: boolean;
}[] = [
  {
    audience: "For QA engineers",
    title: "A regression safety net for every release",
    pitch: "Stop maintaining test collections by hand. Upload the spec and get a suite that re-runs itself.",
    bullets: [
      "Spec-change diffs show exactly what to re-test",
      "Newly failing vs flaky classification on every run",
      "Shareable HTML reports for stakeholders",
    ],
    href: "#how",
    linkLabel: "See the QA workflow",
    icon: (
      <>
        <rect x="5" y="4" width="14" height="17" rx="2" />
        <path d="M9 4a3 3 0 0 1 6 0" />
        <path d="m9 14 2 2 4-4" />
      </>
    ),
  },
  {
    audience: "For developers",
    title: "Catch contract breaks before code review",
    pitch: "Your spec becomes executable tests in seconds — locally, in Docker, or from the sentinel CLI in CI.",
    bullets: [
      "Instant suites from OpenAPI or Postman collections",
      "Response-schema and boundary validation built in",
      "Quality gate fails the build on regressions or confirmed findings",
    ],
    href: "#openapi",
    linkLabel: "See what a spec contains",
    featured: true,
    icon: (
      <>
        <path d="m8 8-4 4 4 4" />
        <path d="m16 8 4 4-4 4" />
        <path d="M13.5 4l-3 16" />
      </>
    ),
  },
  {
    audience: "For security teams",
    title: "Verify access control systematically",
    pitch: "Describe your roles in plain language and get replay-verified evidence for every violation.",
    bullets: [
      "RBAC matrix proposed by LLM, approved by QA before execution",
      "Privilege-escalation and BOLA/IDOR probes per role",
      "Redacted evidence and reproduction steps on every finding",
    ],
    href: "#security",
    linkLabel: "How we keep testing safe",
    icon: (
      <>
        <path d="M12 3l7 3v5c0 4.6-3 8.6-7 10-4-1.4-7-5.4-7-10V6l7-3z" />
        <path d="m9 12 2 2 4-4" />
      </>
    ),
  },
];

export function ComparisonUseCases() {
  return (
    <>
      {/* Comparison */}
      <section id="compare" className="scroll-mt-20 border-t border-border py-14">
        <h2 className="text-2xl font-semibold tracking-tight text-ink">
          Manual testing doesn&rsquo;t scale. API Sentinel does.
        </h2>
        <p className="mt-2 max-w-2xl text-sm leading-relaxed text-ink-muted">
          The work around testing — authoring, upkeep, regression hunting, access checks — is
          where manual processes break down. Here is the side-by-side:
        </p>
        <div className="mt-8 overflow-x-auto rounded-xl border border-border bg-surface">
          <table className="w-full min-w-[640px] text-left text-sm">
            <thead>
              <tr className="border-b border-border text-xs tracking-wide uppercase">
                <th className="px-4 py-3 font-medium text-ink-muted">Capability</th>
                <th className="px-4 py-3 font-medium text-ink-muted">Manual testing</th>
                <th className="bg-accent-soft px-4 py-3 font-semibold text-accent">API Sentinel</th>
              </tr>
            </thead>
            <tbody>
              {COMPARISON_ROWS.map((row) => (
                <tr key={row.capability} className="border-b border-border last:border-0">
                  <td className="px-4 py-3 font-medium whitespace-nowrap text-ink">{row.capability}</td>
                  <td className="px-4 py-3 text-ink-muted">
                    <span className="mr-2 font-medium text-red-500/80" aria-hidden="true">
                      ✕
                    </span>
                    {row.manual}
                  </td>
                  <td className="bg-accent-soft/50 px-4 py-3 text-ink">
                    <span className="mr-2 font-semibold text-accent" aria-hidden="true">
                      ✓
                    </span>
                    {row.sentinel}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Use cases */}
      <section id="use-cases" className="scroll-mt-20 border-t border-border py-14">
        <h2 className="text-2xl font-semibold tracking-tight text-ink">
          Built for the teams who ship APIs
        </h2>
        <p className="mt-2 max-w-2xl text-sm leading-relaxed text-ink-muted">
          Same engine, three jobs: keep regressions out, catch contract breaks early, and prove
          access control actually works.
        </p>
        <div className="mt-8 grid gap-5 md:grid-cols-3">
          {USE_CASES.map((useCase, index) => (
            <article
              key={useCase.audience}
              className={`group relative flex flex-col overflow-hidden rounded-2xl border bg-surface p-6 transition-all duration-300 hover:-translate-y-1 hover:shadow-[0_16px_40px_-16px_rgb(37_99_235/0.25)] ${
                useCase.featured
                  ? "border-accent/40 shadow-[0_10px_36px_-16px_rgb(37_99_235/0.3)]"
                  : "border-border hover:border-accent/30"
              }`}
            >
              {/* Accent hairline + hover glow */}
              <span
                aria-hidden="true"
                className="absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-accent via-sky-400 to-accent opacity-0 transition-opacity duration-300 group-hover:opacity-100"
              />
              <span
                aria-hidden="true"
                className="pointer-events-none absolute -top-20 -right-16 h-44 w-44 rounded-full bg-accent/10 opacity-0 blur-3xl transition-opacity duration-500 group-hover:opacity-100"
              />
              <span
                aria-hidden="true"
                className="pointer-events-none absolute top-3 right-5 text-4xl font-bold text-ink/5 select-none"
              >
                {String(index + 1).padStart(2, "0")}
              </span>

              <div className="relative flex items-center gap-3">
                <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-accent-soft text-accent transition-colors duration-300 group-hover:bg-accent group-hover:text-white">
                  <Icon>{useCase.icon}</Icon>
                </span>
                <div>
                  <p className="text-xs font-semibold tracking-widest text-accent uppercase">
                    {useCase.audience}
                  </p>
                  {useCase.featured ? (
                    <p className="mt-0.5 text-[11px] font-medium text-ink-faint">Start here</p>
                  ) : null}
                </div>
              </div>

              <h3 className="relative mt-4 text-lg leading-snug font-semibold tracking-tight text-ink">
                {useCase.title}
              </h3>
              <p className="relative mt-1.5 text-sm leading-relaxed text-ink-muted">
                {useCase.pitch}
              </p>

              <ul className="relative mt-5 flex-1 space-y-2.5 border-t border-border pt-5">
                {useCase.bullets.map((bullet) => (
                  <li key={bullet} className="flex items-start gap-2.5 text-sm text-ink">
                    <span
                      aria-hidden="true"
                      className="mt-0.5 flex h-4.5 w-4.5 shrink-0 items-center justify-center rounded-full bg-accent-soft text-[10px] font-bold text-accent"
                    >
                      ✓
                    </span>
                    <span>{bullet}</span>
                  </li>
                ))}
              </ul>

              <a
                href={useCase.href}
                className="relative mt-6 inline-flex items-center gap-1.5 text-sm font-medium text-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/40"
              >
                {useCase.linkLabel}
                <span
                  aria-hidden="true"
                  className="transition-transform duration-300 group-hover:translate-x-1"
                >
                  →
                </span>
              </a>
            </article>
          ))}
        </div>
      </section>
    </>
  );
}

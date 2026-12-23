import { NavLink, Outlet, useNavigate } from "react-router-dom";

import { useAuth } from "../auth/AuthProvider";
import { ProjectSelector } from "./ProjectSelector";
import { Button } from "./ui";

const NAV_ITEMS = [
  { to: "/projects", label: "Projects" },
  { to: "/specs", label: "API Specs" },
  { to: "/runs", label: "Test Runs" },
  { to: "/rbac", label: "RBAC Testing" },
  { to: "/findings", label: "Security Findings" },
  { to: "/suggestions", label: "Fix Suggestions" },
];

export function AppLayout() {
  const { logout } = useAuth();
  const navigate = useNavigate();

  async function handleLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  const linkClass = ({ isActive }: { isActive: boolean }) =>
    `rounded-md px-3 py-1.5 text-sm transition-colors ${
      isActive
        ? "bg-accent-soft font-medium text-accent"
        : "text-ink-muted hover:bg-background hover:text-ink"
    }`;

  return (
    <div className="min-h-screen">
      <header className="border-b border-border bg-surface">
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 sm:px-6">
          <span className="text-sm font-semibold tracking-tight text-ink">
            API <span className="text-accent">Sentinel</span>
          </span>
          <nav aria-label="Primary" className="flex flex-wrap items-center gap-1">
            {NAV_ITEMS.map((item) => (
              <NavLink key={item.to} to={item.to} className={linkClass}>
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <ProjectSelector />
            <Button variant="ghost" onClick={handleLogout}>
              Log out
            </Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-6xl px-4 py-6 sm:px-6">
        <Outlet />
      </main>
    </div>
  );
}

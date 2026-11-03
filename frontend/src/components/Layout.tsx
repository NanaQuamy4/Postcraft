import type { ReactNode } from "react";
import { useApp } from "../store";
import { Icon, type IconName } from "./Icon";

const NAV: { page: string; label: string; icon: IconName; soon?: boolean }[] = [
  { page: "home", label: "Home", icon: "home" },
  { page: "bucket", label: "Bucket", icon: "bucket" },
  { page: "review", label: "Review", icon: "review" },
  { page: "calendar", label: "Calendar", icon: "calendar" },
  { page: "settings", label: "Settings", icon: "gear" },
];

export function Logo({ size = 32 }: { size?: number }) {
  return (
    <div className="logo">
      <img src="/brand/postcraft-icon.svg" width={size} height={size} alt="" />
      <span><b>Post</b>craft</span>
    </div>
  );
}

export function Layout({ page, children }: { page: string; children: ReactNode }) {
  const { status } = useApp();
  return (
    <>
      <div className="app">
        <aside className="sidebar">
          <Logo />
          {NAV.map(n => (
            <a key={n.page} className={`nav-btn${page === n.page ? " active" : ""}`} href={`#/${n.page}`}
              aria-current={page === n.page ? "page" : undefined}>
              <Icon name={n.icon} />{n.label}{n.soon && <span className="soon">Soon</span>}
              {n.page === "review" && status.counts.review > 0 && <span className="badge">{status.counts.review}</span>}
            </a>
          ))}
          <div className="sidebar-foot">
            Postcraft {status.version} · Open source (AGPL-3.0) ·{" "}
            <a href="https://github.com/NanaQuamy4/Postcraft" target="_blank" rel="noopener noreferrer">Source code</a>
          </div>
        </aside>
        <main>{children}</main>
      </div>
      <nav className="bottom-nav">
        {NAV.map(n => (
          <a key={n.page} className={page === n.page ? "active" : ""} href={`#/${n.page}`} aria-label={n.label}>
            <Icon name={n.icon} />
            {n.page === "review" && status.counts.review > 0 && <span className="badge">{status.counts.review}</span>}
          </a>
        ))}
      </nav>
    </>
  );
}

export function PageHead({ title, back, children }: { title: string; back?: string; children?: ReactNode }) {
  return (
    <div className="page-head">
      <div className="title-row">
        {back && <a className="icon-btn back" href={back} aria-label="Back"><Icon name="back" /></a>}
        <h1>{title}</h1>
      </div>
      {children}
    </div>
  );
}

export function EmptyState({ icon, title, children }: { icon: IconName; title: string; children: ReactNode }) {
  return (
    <div className="card empty">
      <div className="empty-icon"><Icon name={icon} /></div>
      <h2>{title}</h2>
      {children}
    </div>
  );
}

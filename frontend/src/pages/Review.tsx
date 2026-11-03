import { useEffect, useState } from "react";
import { bucketApi, reviewApi, type ProjectList, type ProjectSummary } from "../api";
import { EmptyState, PageHead } from "../components/Layout";
import { fmtDateTime, fromNow } from "../time";

const TABS: { id: ProjectList; label: string; empty: string }[] = [
  { id: "review", label: "Needs review", empty: "Nothing waiting. New carousels show up here once Postcraft has captioned them." },
  { id: "scheduled", label: "Scheduled", empty: "Nothing scheduled. Approve a project to schedule it." },
  { id: "posted", label: "Posted", empty: "Nothing posted yet." },
  { id: "problems", label: "Problems", empty: "No problems." },
  { id: "rejected", label: "Rejected", empty: "Nothing rejected." },
];

export function statusLine(p: ProjectSummary): string {
  const n = p.slides.length;
  const slides = `${n} ${n === 1 ? "slide" : "slides"}`;
  switch (p.status) {
    case "approved": return `${slides} · Scheduled for ${p.scheduled_time ? fmtDateTime(p.scheduled_time) : "soon"}`;
    case "posting": return `${slides} · Posting now…`;
    case "posted": {
      const at = p.posted_instagram || p.posted_facebook;
      return `${slides} · Posted ${at ? fromNow(at) : ""}`;
    }
    case "failed": return `${slides} · Couldn't post`;
    case "rejected": return `${slides} · Rejected`;
    default: return `${slides} · Ready ${p.created_at ? fromNow(p.created_at) : ""}`;
  }
}

export function Review() {
  const [tab, setTab] = useState<ProjectList>(() =>
    (new URLSearchParams(window.location.hash.split("?")[1]).get("tab") as ProjectList) || "review");
  const [data, setData] = useState<{ projects: ProjectSummary[]; counts: Record<ProjectList, number> } | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let alive = true;
    const load = () => reviewApi.list(tab)
      .then(d => { if (alive) { setData(d); setFailed(false); } })
      .catch(() => alive && setFailed(true));
    load();
    // Keep "Posting now…" and new arrivals up to date
    const timer = window.setInterval(load, 10000);
    return () => { alive = false; window.clearInterval(timer); };
  }, [tab]);

  const current = TABS.find(t => t.id === tab)!;

  return (
    <section className="page">
      <PageHead title="Review" />
      <div className="tabs" role="tablist" style={{ marginBottom: 18 }}>
        {TABS.map(t => (
          <button key={t.id} role="tab" aria-selected={tab === t.id} className={`tab${tab === t.id ? " active" : ""}`}
            onClick={() => { setTab(t.id); window.history.replaceState(null, "", `#/review?tab=${t.id}`); }}>
            {t.label}{!!data?.counts[t.id] && <span className="count">{data.counts[t.id]}</span>}
          </button>
        ))}
      </div>

      {failed && !data && <p className="muted">Couldn't load projects. Is Postcraft still running?</p>}
      {data && data.projects.length === 0 && (
        <EmptyState icon="review" title={current.label}><p className="muted">{current.empty}</p>
          {tab === "review" && <a className="btn btn-accent" href="#/bucket">Open the Bucket</a>}
        </EmptyState>
      )}

      <div className="project-list">
        {data?.projects.map(p => (
          <a key={p.id} className="project-card" href={`#/review/${p.id}`}>
            <div className="project-thumbs">
              {p.slides.slice(0, 4).map(s => <img key={s.design_id} src={bucketApi.thumb(s.design_id)} alt="" loading="lazy" />)}
              {p.slides.length > 4 && <span className="more">+{p.slides.length - 4}</span>}
            </div>
            <div className="project-info">
              <b>{p.name}</b>
              <span className={`small ${p.status === "failed" ? "bad-text" : "muted"}`}>{statusLine(p)}</span>
              {p.status === "failed" && p.post_error && <span className="small muted clamp">{p.post_error}</span>}
              {p.status !== "failed" && p.caption_preview && <span className="small muted clamp">{p.caption_preview}</span>}
            </div>
          </a>
        ))}
      </div>
    </section>
  );
}

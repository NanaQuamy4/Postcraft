import { useEffect, useState } from "react";
import { bucketApi, reviewApi, type ActivityEvent } from "../api";
import { brandInitial, ConnectionChips } from "../components/Chips";
import { Icon, type IconName } from "../components/Icon";
import { EmptyState } from "../components/Layout";
import { useApp } from "../store";
import { fmtDateTime, fromNow } from "../time";

const EVENT: Record<ActivityEvent["kind"], { icon: IconName; cls: string }> = {
  ready: { icon: "review", cls: "ic-blue" },
  scheduled: { icon: "calendar", cls: "ic-green" },
  posted: { icon: "check", cls: "ic-green" },
  failed: { icon: "x", cls: "ic-red" },
  rejected: { icon: "x", cls: "ic-grey" },
};

function describe(e: ActivityEvent) {
  const slides = `${e.slides} ${e.slides === 1 ? "design" : "designs"}`;
  switch (e.kind) {
    case "ready": return <><b>{e.project}</b> is ready to review <span className="muted">· {slides}</span></>;
    case "scheduled": return <><b>{e.project}</b> is scheduled for {e.at ? fmtDateTime(e.at) : "later"}</>;
    case "posted": return <>Posted <b>{e.project}</b> to {e.platform === "facebook" ? "Facebook" : "Instagram"}</>;
    case "failed": return <>Couldn't post <b>{e.project}</b></>;
    case "rejected": return <>You rejected <b>{e.project}</b></>;
  }
}

export function Home() {
  const { status } = useApp();
  const [events, setEvents] = useState<ActivityEvent[] | null>(null);
  const b = status.brand;
  const c = status.connections;
  const aiReady = c.gemini || c.groq || c.openrouter;
  const audience = b.target_audience.split(/[—-]/)[0].trim();

  useEffect(() => {
    reviewApi.activity().then(r => setEvents(r.events)).catch(() => setEvents([]));
  }, []);

  return (
    <section className="page">
      <div className="brand-head">
        <div className="cover" />
        <div className="brand-body">
          <div className="avatar">{brandInitial(b.brand_name)}</div>
          <div className="brand-info">
            <h2>{b.brand_name}</h2>
            <div className="muted">{[b.brand_niche, b.brand_instagram].filter(Boolean).join(" · ")}</div>
            <div className="meta">
              {b.brand_location && <span>📍 {b.brand_location}</span>}
              {audience && <span>🌍 Audience: {audience}</span>}
              <span className={`chip ${aiReady ? "ok" : "warn"}`}>AI {aiReady ? "ready" : "not set"}</span>
              <ConnectionChips only={["facebook", "instagram"]} />
            </div>
          </div>
          <div className="stats">
            <a className="stat" href="#/review?tab=review"><b>{status.counts.review}</b><span className="small muted">To review</span></a>
            <a className="stat" href="#/review?tab=scheduled"><b>{status.counts.scheduled}</b><span className="small muted">Scheduled</span></a>
            <a className="stat" href="#/review?tab=posted"><b>{status.counts.posted}</b><span className="small muted">Posted</span></a>
          </div>
        </div>
      </div>

      <div className="page-head"><h2>Activity</h2></div>
      {events && events.length === 0 && (
        <EmptyState icon="bucket" title="Start with the Bucket">
          <p className="muted">Drop finished designs in the Bucket. Postcraft reads them, groups related ones into carousels and writes the captions.</p>
          <a className="btn btn-accent" href="#/bucket">Open the Bucket</a>
        </EmptyState>
      )}
      <div className="feed">
        {events?.map((e, i) => (
          <a key={i} className={`item${e.kind === "ready" || e.kind === "failed" ? " hl" : ""}`} href={`#/review/${e.project_id}`}>
            <div className={`item-icon ${EVENT[e.kind].cls}`}><Icon name={EVENT[e.kind].icon} /></div>
            <div className="item-main">
              <div className="item-top"><div>{describe(e)}</div><span className="muted small">{fromNow(e.time)}</span></div>
              {e.kind === "failed" && e.error && <div className="small muted">{e.error}</div>}
              {e.design_id && (e.kind === "ready" || e.kind === "posted") && (
                <img className="item-thumb" src={bucketApi.thumb(e.design_id)} alt="" loading="lazy" />
              )}
            </div>
          </a>
        ))}
      </div>
    </section>
  );
}

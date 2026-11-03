import { brandInitial, ConnectionChips } from "../components/Chips";
import { EmptyState } from "../components/Layout";
import { useApp } from "../store";

export function Home() {
  const { status } = useApp();
  const b = status.brand;
  const c = status.connections;
  const aiReady = c.gemini || c.groq || c.openrouter;
  const audience = b.target_audience.split(/[—-]/)[0].trim();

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
            </div>
          </div>
          <div className="conn">
            <span className={`chip ${aiReady ? "ok" : "warn"}`}>AI {aiReady ? "ready" : "not set"}</span>
            <ConnectionChips only={["facebook", "instagram"]} />
          </div>
        </div>
      </div>

      <div className="page-head"><h2>Activity</h2></div>
      <EmptyState icon="bucket" title="Start with the Bucket">
        <p className="muted">
          Drop finished designs in the Bucket. Postcraft reads them, groups related ones into carousels and writes the captions.
          Your activity feed is the next part being built.
        </p>
        <a className="btn btn-accent" href="#/bucket">Open the Bucket</a>
        {status.watch_folder.exists && (
          <p className="small muted">Designs added to <b>{status.watch_folder.path}</b> show up in the Bucket too.</p>
        )}
      </EmptyState>
    </section>
  );
}

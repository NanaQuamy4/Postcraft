import { useCallback, useEffect, useMemo, useState } from "react";
import { bucketApi, errorMessage, reviewApi, type ContentField, type ProjectContent, type ProjectDetail, type Suggestion } from "../api";
import { Icon } from "../components/Icon";
import { PageHead } from "../components/Layout";
import { useApp } from "../store";
import { fmtDateTime, fromNow, toInputValue } from "../time";

type Platform = "instagram" | "tiktok" | "facebook";

const PLATFORMS: { id: Platform; label: string; limit: number; hook: ContentField | null; caption: ContentField; tags: ContentField }[] = [
  { id: "instagram", label: "Instagram", limit: 2200, hook: "hook_instagram", caption: "caption_instagram", tags: "hashtags_instagram" },
  { id: "tiktok", label: "TikTok", limit: 4000, hook: "hook_tiktok", caption: "caption_tiktok", tags: "hashtags_tiktok" },
  { id: "facebook", label: "Facebook", limit: 63206, hook: null, caption: "caption_facebook", tags: "hashtags_facebook" },
];

const STATUS_CHIP: Record<ProjectDetail["status"], { label: string; cls: string }> = {
  ready: { label: "Needs review", cls: "warn" },
  approved: { label: "Scheduled", cls: "ok" },
  posting: { label: "Posting now", cls: "busy" },
  posted: { label: "Posted", cls: "ok" },
  failed: { label: "Couldn't post", cls: "bad" },
  rejected: { label: "Rejected", cls: "off" },
};

export function ReviewDetail({ id }: { id: number }) {
  const { status, reload, toast } = useApp();
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [missing, setMissing] = useState(false);
  const [draft, setDraft] = useState<ProjectContent | null>(null);
  const [platform, setPlatform] = useState<Platform>("instagram");
  const [slide, setSlide] = useState(0);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const p = await reviewApi.get(id);
      setProject(p);
      setDraft(d => d ?? p.content);
    } catch {
      setMissing(true);
    }
  }, [id]);

  useEffect(() => { load(); }, [load]);

  // While posting, check back until it finishes
  useEffect(() => {
    if (project?.status !== "posting" && project?.status !== "approved") return;
    const timer = window.setInterval(load, project.status === "posting" ? 3000 : 30000);
    return () => window.clearInterval(timer);
  }, [project?.status, load]);

  const dirty = useMemo(() => {
    if (!project || !draft) return {};
    const out: Partial<ProjectContent> = {};
    for (const k of Object.keys(draft) as ContentField[]) if (draft[k] !== project.content[k]) out[k] = draft[k];
    return out;
  }, [project, draft]);
  const hasChanges = Object.keys(dirty).length > 0;

  if (missing) return <section className="page"><PageHead title="Not found" back="#/review" /><p className="muted">This project doesn't exist anymore.</p></section>;
  if (!project || !draft) return <section className="page"><PageHead title="Loading…" back="#/review" /></section>;

  const p = project;
  const chip = STATUS_CHIP[p.status];
  const fbConnected = status.connections.facebook;
  const current = PLATFORMS.find(x => x.id === platform)!;
  const set = (field: ContentField, value: string) => setDraft({ ...draft, [field]: value });

  /** Save edits (if any), then run the action. */
  const run = async (action: () => Promise<ProjectDetail>, done: string) => {
    setBusy(true);
    try {
      if (hasChanges) await reviewApi.edit(p.id, dirty);
      const updated = await action();
      setProject(updated);
      setDraft(updated.content);
      await reload();
      toast(done);
    } catch (e) {
      toast(errorMessage(e), true);
      await load();
    } finally {
      setBusy(false);
    }
  };

  const saveEdits = () => run(() => reviewApi.edit(p.id, dirty), "Changes saved");

  return (
    <section className="page">
      <PageHead title={draft.name || "Untitled"} back="#/review">
        <span className={`chip ${chip.cls}`}>{chip.label}</span>
      </PageHead>

      <div className="review">
        <div className="card carousel">
          {p.slides.length > 0 ? (
            <>
              <div className="stage">
                <img src={reviewApi.image(p.slides[slide].design_id)} alt={`Slide ${slide + 1}`} />
                {p.slides.length > 1 && (
                  <>
                    <button className="nav prev" aria-label="Previous slide" disabled={slide === 0} onClick={() => setSlide(slide - 1)}><Icon name="back" /></button>
                    <button className="nav next" aria-label="Next slide" disabled={slide === p.slides.length - 1} onClick={() => setSlide(slide + 1)}><Icon name="chev" /></button>
                  </>
                )}
              </div>
              <div className="slide-label small muted">
                Slide {slide + 1} of {p.slides.length}{p.slides[slide].label ? ` · ${p.slides[slide].label}` : ""}
              </div>
              {p.slides.length > 1 && (
                <div className="strip">
                  {p.slides.map((s, i) => (
                    <button key={s.design_id} className={i === slide ? "on" : ""} onClick={() => setSlide(i)} aria-label={`Slide ${i + 1}`}>
                      <img src={bucketApi.thumb(s.design_id)} alt="" />
                    </button>
                  ))}
                </div>
              )}
            </>
          ) : <p className="muted">This project has no images.</p>}
        </div>

        <div className="side">
          <div className="card">
            <div className="tabs" role="tablist" style={{ marginBottom: 16 }}>
              {PLATFORMS.map(x => (
                <button key={x.id} role="tab" aria-selected={platform === x.id}
                  className={`tab${platform === x.id ? " active" : ""}`} onClick={() => setPlatform(x.id)}>{x.label}</button>
              ))}
            </div>
            {current.hook && (
              <div className="field">
                <label htmlFor="hook">Hook</label>
                <input id="hook" value={draft[current.hook]} disabled={!p.editable} onChange={e => set(current.hook!, e.target.value)} />
                <span className="help">The first line people see. {platform === "tiktok" ? "Use it as the on-screen text." : ""}</span>
              </div>
            )}
            <div className="field">
              <label htmlFor="caption">Caption</label>
              <textarea id="caption" value={draft[current.caption]} disabled={!p.editable}
                onChange={e => set(current.caption, e.target.value)} />
              <span className={`counter${draft[current.caption].length > current.limit ? " over" : ""}`}>
                {draft[current.caption].length.toLocaleString()} / {current.limit.toLocaleString()}
              </span>
            </div>
            <div className="field">
              <label htmlFor="tags">Hashtags</label>
              <input id="tags" value={draft[current.tags]} disabled={!p.editable} onChange={e => set(current.tags, e.target.value)} />
            </div>
            {platform === "tiktok" && <p className="note small">TikTok isn't posted automatically yet. Copy this caption when you post it yourself.</p>}
            {p.editable && (
              <div className="form-actions">
                <button className="btn" disabled={!hasChanges || busy} onClick={saveEdits}>Save changes</button>
                {hasChanges && <button className="btn btn-ghost" disabled={busy} onClick={() => setDraft(p.content)}>Undo</button>}
              </div>
            )}
          </div>

          {/* key: start fresh (no open time picker) whenever the schedule changes */}
          <ScheduleCard key={`${p.status}-${p.scheduled_time ?? ""}`} project={p} busy={busy} fbConnected={fbConnected} run={run} />

          <details className="card more">
            <summary>More from the AI</summary>
            <div className="field"><label htmlFor="name">Project name</label>
              <input id="name" value={draft.name} disabled={!p.editable} onChange={e => set("name", e.target.value)} /></div>
            <div className="field"><label htmlFor="intro">Text on slide 1</label>
              <input id="intro" value={draft.carousel_intro_text} disabled={!p.editable} onChange={e => set("carousel_intro_text", e.target.value)} /></div>
            <div className="field"><label htmlFor="story">Story idea</label>
              <textarea id="story" className="short" value={draft.story_idea} disabled={!p.editable} onChange={e => set("story_idea", e.target.value)} /></div>
            {p.suggested_tags && <p className="small"><b>Accounts to tag:</b> <span className="muted">{p.suggested_tags}</span></p>}
            {p.repurpose_plan.length > 0 && (
              <div className="small"><b>Ways to reuse it</b>
                <ol className="muted">{p.repurpose_plan.map((r, i) => <li key={i}>{r}</li>)}</ol></div>
            )}
            {p.why_grouped && <p className="small"><b>Why these slides are together:</b> <span className="muted">{p.why_grouped}</span></p>}
            {p.editable && hasChanges && <button className="btn" disabled={busy} onClick={saveEdits}>Save changes</button>}
          </details>
        </div>
      </div>
    </section>
  );
}

function ScheduleCard({ project: p, busy, fbConnected, run }: {
  project: ProjectDetail; busy: boolean; fbConnected: boolean;
  run: (action: () => Promise<ProjectDetail>, done: string) => Promise<void>;
}) {
  const [suggestion, setSuggestion] = useState<Suggestion | null>(null);
  const [picking, setPicking] = useState(false);
  const [picked, setPicked] = useState("");

  useEffect(() => {
    if (p.status === "ready" || p.status === "failed") reviewApi.suggest().then(setSuggestion).catch(() => undefined);
  }, [p.status]);

  const minTime = toInputValue(new Date(Date.now() + 60000));
  const confirmPostNow = () =>
    window.confirm("Post this to Facebook and Instagram right now?") && run(() => reviewApi.postNow(p.id), "Posting now");
  const confirmReject = () => window.confirm(`Reject “${p.name}”? You can restore it later.`) && run(() => reviewApi.reject(p.id), "Rejected");

  const connectNote = !fbConnected && (
    <p className="note small">Connect Facebook &amp; Instagram in <a href="#/settings/meta">Settings</a> to schedule posts.</p>
  );

  const timePicker = (
    <div className="field">
      <label htmlFor="when">Post at</label>
      <input id="when" type="datetime-local" min={minTime} value={picked} onChange={e => setPicked(e.target.value)} />
    </div>
  );

  if (p.status === "posting") {
    return <div className="card schedule"><div className="banner"><span className="spinner" />Posting to Facebook and Instagram…</div></div>;
  }

  if (p.status === "posted") {
    return (
      <div className="card schedule">
        <h2>Posted</h2>
        {p.posted_facebook && <p className="small">Facebook · {fmtDateTime(p.posted_facebook)}
          {p.posted_facebook_id && <> · <a href={`https://www.facebook.com/${p.posted_facebook_id}`} target="_blank" rel="noopener noreferrer">View post</a></>}</p>}
        {p.posted_instagram && <p className="small">Instagram · {fmtDateTime(p.posted_instagram)}</p>}
        {p.post_error && <p className="small bad-text">{p.post_error}</p>}
      </div>
    );
  }

  if (p.status === "rejected") {
    return (
      <div className="card schedule">
        <p className="muted small">You rejected this project.</p>
        <button className="btn" disabled={busy} onClick={() => run(() => reviewApi.restore(p.id), "Restored")}>Restore to review</button>
      </div>
    );
  }

  if (p.status === "approved" && p.scheduled_time) {
    return (
      <div className="card schedule">
        <div className="slot"><Icon name="calendar" /><div className="grow">
          <b>{fmtDateTime(p.scheduled_time)}</b><div className="small muted">Scheduled · {fromNow(p.scheduled_time)}</div></div></div>
        {picking && timePicker}
        <div className="actions">
          {picking
            ? <button className="btn btn-accent" disabled={busy || !picked} onClick={() => run(() => reviewApi.approve(p.id, picked), "Rescheduled").then(() => setPicking(false))}>Save new time</button>
            : <button className="btn" disabled={busy} onClick={() => { setPicked(toInputValue(new Date(p.scheduled_time!))); setPicking(true); }}>Change time</button>}
          <button className="btn" disabled={busy || !fbConnected} onClick={confirmPostNow}>Post now</button>
          <button className="btn btn-ghost" disabled={busy} onClick={() => run(() => reviewApi.unschedule(p.id), "Moved back to review")}>Unschedule</button>
        </div>
        <p className="small muted">Postcraft needs to be running at that time to post it.</p>
      </div>
    );
  }

  // ready or failed
  return (
    <div className="card schedule">
      {p.status === "failed" && p.post_error && <p className="note small bad-text">{p.post_error}</p>}
      {connectNote}
      {!suggestion && !picking && (
        <div className="slot"><span className="spinner" aria-hidden="true" /><div className="grow small muted">Working out the best time to post…</div></div>
      )}
      {suggestion && !picking && (
        <div className="slot"><Icon name="calendar" /><div className="grow">
          <b>{fmtDateTime(suggestion.time)}</b><div className="small muted">Suggested time</div></div>
          <button className="btn btn-ghost" onClick={() => { setPicked(suggestion.time.slice(0, 16)); setPicking(true); }}>Change</button>
        </div>
      )}
      {picking && timePicker}
      {suggestion && !picking && (
        <details className="why"><summary>Why this time?</summary><p>{suggestion.context} Based on {suggestion.why}.</p></details>
      )}
      <div className="actions">
        <button className="btn btn-accent grow-btn" disabled={busy || !fbConnected || (picking && !picked)}
          onClick={() => run(() => reviewApi.approve(p.id, picking ? picked : null), "Scheduled")}>
          {p.status === "failed" ? "Schedule again" : "Approve & schedule"}
        </button>
        <button className="btn" disabled={busy || !fbConnected} onClick={confirmPostNow}>Post now</button>
        <button className="btn btn-danger" disabled={busy} onClick={confirmReject}>Reject</button>
      </div>
    </div>
  );
}

import { useCallback, useEffect, useRef, useState, type DragEvent } from "react";
import { bucketApi, type BucketItem, type BucketList, type DesignState, type UploadResult } from "../api";
import { Icon } from "../components/Icon";
import { PageHead } from "../components/Layout";
import { useApp } from "../store";

const MAX_PER_UPLOAD = 30;

const STATE_CHIP: Record<DesignState, { label: string; cls: string }> = {
  waiting: { label: "Waiting", cls: "busy" },
  analyzing: { label: "Analyzing", cls: "busy" },
  ready: { label: "Ready to review", cls: "ok" },
  scheduled: { label: "Scheduled", cls: "ok" },
  posted: { label: "Posted", cls: "" },
  rejected: { label: "Rejected", cls: "off" },
  failed: { label: "Couldn't read", cls: "bad" },
};

const FILTERS: { id: string; label: string; match: (s: DesignState) => boolean }[] = [
  { id: "all", label: "All", match: () => true },
  { id: "progress", label: "In progress", match: s => s === "waiting" || s === "analyzing" },
  { id: "ready", label: "Ready", match: s => s === "ready" || s === "scheduled" },
  { id: "posted", label: "Posted", match: s => s === "posted" },
  { id: "problems", label: "Problems", match: s => s === "failed" },
];

function summarize(results: UploadResult[]): string {
  const added = results.filter(r => r.result === "added").length;
  const dupes = results.filter(r => r.result === "duplicate").length;
  const rejected = results.filter(r => r.result === "rejected").length;
  return [
    added && `${added} added`,
    dupes && `${dupes} already in Postcraft`,
    rejected && `${rejected} couldn't be added`,
  ].filter(Boolean).join(" · ") || "Nothing added";
}

export function Bucket() {
  const { toast } = useApp();
  const [list, setList] = useState<BucketList | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [uploading, setUploading] = useState<{ count: number; progress: number } | null>(null);
  const [problems, setProblems] = useState<UploadResult[]>([]);
  const [filter, setFilter] = useState("all");
  const [dragOver, setDragOver] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    try {
      setList(await bucketApi.list());
      setLoadFailed(false);
    } catch {
      setLoadFailed(true);
    }
  }, []);

  // Check every 2 s while the engine is working, otherwise every 20 s
  useEffect(() => {
    refresh();
    const timer = window.setInterval(refresh, list?.busy ? 2000 : 20000);
    return () => window.clearInterval(timer);
  }, [refresh, list?.busy]);

  const upload = async (picked: File[]) => {
    const isImage = (f: File) => /\.(jpe?g|png|webp)$/i.test(f.name) || f.type.startsWith("image/");
    const images = picked.filter(isImage);
    const skipped = picked.filter(f => !isImage(f));
    if (!images.length) {
      toast("Only JPG, PNG or WEBP images can go in the Bucket", true);
      return;
    }
    const results: UploadResult[] = [];
    try {
      for (let i = 0; i < images.length; i += MAX_PER_UPLOAD) {
        const chunk = images.slice(i, i + MAX_PER_UPLOAD);
        setUploading({ count: images.length, progress: i / images.length });
        const res = await bucketApi.upload(chunk, f =>
          setUploading({ count: images.length, progress: (i + f * chunk.length) / images.length }));
        results.push(...res.results);
        setList(res);
      }
      results.push(...skipped.map(f => ({ name: f.name, result: "rejected" as const, reason: "Not JPG, PNG or WEBP" })));
      setProblems(results.filter(r => r.result !== "added"));
      toast(summarize(results), !results.some(r => r.result === "added"));
    } catch {
      toast("Upload failed. Is Postcraft still running?", true);
    } finally {
      setUploading(null);
    }
  };

  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setDragOver(false);
    if (!uploading) upload(Array.from(e.dataTransfer.files));
  };

  const act = async (fn: () => Promise<BucketList>, done: string) => {
    try { setList(await fn()); toast(done); } catch { toast("That didn't work. Try again.", true); }
  };

  const items = list?.items ?? [];
  const shown = items.filter(i => FILTERS.find(f => f.id === filter)!.match(i.state));
  const waiting = items.some(i => i.state === "waiting");
  const working = items.some(i => i.state === "analyzing");

  return (
    <section className="page"
      onDragOver={e => { e.preventDefault(); if (!uploading) setDragOver(true); }}
      onDragLeave={e => { if (e.currentTarget === e.target) setDragOver(false); }}
      onDrop={onDrop}>
      <PageHead title="Bucket" />
      <p className="muted lead-text">Drop finished designs here. Drop all the slides of one project together and Postcraft groups them into a carousel.</p>

      <div className={`drop${dragOver ? " over" : ""}${uploading ? " uploading" : ""}`}
        role="button" tabIndex={0} aria-label="Add designs"
        onClick={() => !uploading && fileInput.current?.click()}
        onKeyDown={e => { if ((e.key === "Enter" || e.key === " ") && !uploading) { e.preventDefault(); fileInput.current?.click(); } }}>
        {uploading ? (
          <>
            <h2>Uploading {uploading.count} {uploading.count === 1 ? "design" : "designs"}…</h2>
            <div className="progress" aria-label="Upload progress"><span style={{ width: `${Math.round(uploading.progress * 100)}%` }} /></div>
          </>
        ) : (
          <>
            <div className="drop-icon"><Icon name="bucket" /></div>
            <h2>{dragOver ? "Drop to add" : "Drag & drop designs"}</h2>
            <p className="muted">JPG, PNG or WEBP, up to 50 MB each</p>
            <span className="btn btn-accent">Browse files</span>
          </>
        )}
        <input ref={fileInput} type="file" multiple accept="image/jpeg,image/png,image/webp" hidden
          onChange={e => { upload(Array.from(e.target.files ?? [])); e.target.value = ""; }} />
      </div>

      {(waiting || working) && (
        <div className="banner">
          <span className="spinner" aria-hidden="true" />
          <span>{waiting
            ? `Waiting ${list?.waiting_seconds ?? 0}s for more files, so related designs are grouped together.`
            : "Postcraft is reading your designs and writing captions. This takes about a minute."}</span>
        </div>
      )}

      {problems.length > 0 && (
        <div className="card problems">
          <div className="problems-head"><b>Not added</b>
            <button className="btn btn-ghost" onClick={() => setProblems([])}>Dismiss</button></div>
          {problems.map((p, i) => <div key={i} className="small"><b>{p.name}</b>: <span className="muted">{p.reason}</span></div>)}
        </div>
      )}

      {items.length > 0 && (
        <div className="page-head bucket-head">
          <h2>Designs</h2>
          <div className="tabs" role="tablist">
            {FILTERS.map(f => {
              const count = items.filter(i => f.match(i.state)).length;
              return (
                <button key={f.id} role="tab" aria-selected={filter === f.id}
                  className={`tab${filter === f.id ? " active" : ""}`} onClick={() => setFilter(f.id)}>
                  {f.label}{f.id !== "all" && count > 0 && <span className="count">{count}</span>}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {loadFailed && !list && <p className="muted">Couldn't load your designs. Is Postcraft still running?</p>}

      {items.some(i => i.state === "ready") && (
        <p className="small muted">
          Designs marked Ready to review are waiting in <a href="#/review">Review</a>. Click one to open its project.
        </p>
      )}

      <div className="grid">
        {shown.map(item => <Tile key={item.id} item={item}
          onRetry={() => act(() => bucketApi.retry(item.id), "Trying again")}
          onRemove={() => window.confirm(`Remove ${item.name}?`) && act(() => bucketApi.remove(item.id), "Removed")} />)}
      </div>
      {list && items.length > 0 && shown.length === 0 && <p className="muted">Nothing here.</p>}
    </section>
  );
}

function Tile({ item, onRetry, onRemove }: { item: BucketItem; onRetry: () => void; onRemove: () => void }) {
  const chip = STATE_CHIP[item.state];
  const body = (
    <>
      <img className="thumb" src={bucketApi.thumb(item.id)} alt="" loading="lazy" />
      <div className="tile-body">
        <span className="tile-name" title={item.name}>{item.name}</span>
        {item.project && item.state !== "failed" && <span className="tile-project small muted" title={item.project}>{item.project}</span>}
        <span className={`chip ${chip.cls}`}>{chip.label}</span>
      </div>
    </>
  );
  // Designs that belong to a project open it in Review
  if (item.project_id && item.state !== "failed" && item.state !== "waiting" && item.state !== "analyzing") {
    return <a className="tile tile-link" href={`#/review/${item.project_id}`}>{body}</a>;
  }
  return (
    <div className="tile">
      {body}
      {item.state === "failed" && (
        <div className="tile-actions">
          <button className="btn" onClick={onRetry}>Retry</button>
          <button className="btn btn-danger" onClick={onRemove}>Remove</button>
        </div>
      )}
    </div>
  );
}

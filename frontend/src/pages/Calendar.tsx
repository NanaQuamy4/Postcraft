import { useEffect, useMemo, useState } from "react";
import { bucketApi, reviewApi, type CalendarItem } from "../api";
import { PageHead } from "../components/Layout";
import { dayKey, fmtTime } from "../time";

const STATE: Record<string, { label: string; cls: string }> = {
  approved: { label: "Scheduled", cls: "ok" },
  posting: { label: "Posting", cls: "busy" },
  posted: { label: "Posted", cls: "" },
  failed: { label: "Couldn't post", cls: "bad" },
};

/** Monday of the week containing d */
function weekStart(d: Date): Date {
  const out = new Date(d.getFullYear(), d.getMonth(), d.getDate());
  out.setDate(out.getDate() - ((out.getDay() + 6) % 7));
  return out;
}

export function Calendar() {
  const [start, setStart] = useState(() => weekStart(new Date()));
  const [items, setItems] = useState<CalendarItem[] | null>(null);

  const days = useMemo(() => Array.from({ length: 7 }, (_, i) => {
    const d = new Date(start);
    d.setDate(d.getDate() + i);
    return d;
  }), [start]);

  useEffect(() => {
    let alive = true;
    setItems(null);
    reviewApi.calendar(dayKey(days[0]), dayKey(days[6]))
      .then(r => alive && setItems(r.items))
      .catch(() => alive && setItems([]));
    return () => { alive = false; };
  }, [days]);

  const shift = (weeks: number) => {
    const d = new Date(start);
    d.setDate(d.getDate() + weeks * 7);
    setStart(d);
  };
  const today = dayKey(new Date());
  const range = `${days[0].toLocaleDateString(undefined, { day: "numeric", month: "short" })} – ${days[6].toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })}`;

  return (
    <section className="page">
      <PageHead title="Calendar">
        <div className="cal-nav">
          <button className="btn btn-ghost" onClick={() => shift(-1)} aria-label="Previous week">‹</button>
          <button className="btn btn-ghost" onClick={() => setStart(weekStart(new Date()))}>This week</button>
          <button className="btn btn-ghost" onClick={() => shift(1)} aria-label="Next week">›</button>
        </div>
      </PageHead>
      <p className="muted lead-text">{range}</p>

      <div className="week">
        {days.map(d => {
          const key = dayKey(d);
          const mine = (items ?? []).filter(i => i.when.slice(0, 10) === key);
          return (
            <div key={key} className={`day${key === today ? " today" : ""}${mine.length ? "" : " empty-day"}`}>
              <div className="day-h">
                <span>{d.toLocaleDateString(undefined, { weekday: "short" })}</span><b>{d.getDate()}</b>
              </div>
              {mine.map(i => {
                const s = STATE[i.status] ?? STATE.approved;
                return (
                  <a key={i.id} className="post" href={`#/review/${i.id}`}>
                    {i.slides[0] && <img src={bucketApi.thumb(i.slides[0].design_id)} alt="" />}
                    <span className="post-text">
                      <span className="post-name">{i.name}</span>
                      <span className="small muted">{fmtTime(i.when)}</span>
                      <span className={`chip ${s.cls}`}>{s.label}</span>
                    </span>
                  </a>
                );
              })}
            </div>
          );
        })}
      </div>
      {items && items.length === 0 && <p className="muted" style={{ marginTop: 16 }}>Nothing scheduled or posted this week.</p>}
    </section>
  );
}

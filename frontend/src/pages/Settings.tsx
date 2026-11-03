import { useState, type FormEvent } from "react";
import { brandInitial, ConnectionChips } from "../components/Chips";
import { Icon } from "../components/Icon";
import { PageHead } from "../components/Layout";
import { SettingField, useSettingsForm } from "../components/SettingField";
import { useApp } from "../store";
import { GROUPS } from "./groups";
import type { SettingGroup } from "../api";

const ACCENTS = [["lime", "#d4ff3a"], ["blue", "#3b5bdb"], ["orange", "#ff6b2c"]] as const;

function usePreference(name: "theme" | "accent", fallback: string) {
  const [value, setValue] = useState(() => document.documentElement.dataset[name] ?? fallback);
  const update = (v: string) => {
    document.documentElement.dataset[name] = v;
    localStorage.setItem(`pc-${name}`, v);
    setValue(v);
  };
  return [value, update] as const;
}

export function Settings() {
  const { status } = useApp();
  const [theme, setTheme] = usePreference("theme", "dark");
  const [accent, setAccent] = usePreference("accent", "lime");
  const b = status.brand;
  const folder = status.watch_folder;

  return (
    <section className="page">
      <PageHead title="Settings" />
      <div className="settings">
        <div className="group">
          <a className="row" href="#/settings/brand">
            <div className="avatar sm">{brandInitial(b.brand_name)}</div>
            <div className="grow"><b>{b.brand_name || "Your brand"}</b>
              <div className="small muted">Brand profile · handles, niche, tone, audience</div></div>
            <Icon name="chev" className="chev" />
          </a>
        </div>

        <div className="group-title">Engine</div>
        <div className="group">
          <a className="row" href="#/settings/ai">
            <Icon name="key" className="ri" /><div className="grow">AI providers</div>
            <span className="chips"><ConnectionChips only={["gemini", "groq", "openrouter"]} /></span>
            <Icon name="chev" className="chev" />
          </a>
          <a className="row" href="#/settings/engine">
            <Icon name="folder" className="ri" />
            <div className="grow">Folder &amp; grouping
              <div className="small muted">
                {folder.path ? `${folder.path}${folder.exists ? "" : " (not found)"}` : "Not watching a folder"}
              </div></div>
            <Icon name="chev" className="chev" />
          </a>
        </div>

        <div className="group-title">Posting</div>
        <div className="group">
          <a className="row" href="#/settings/meta">
            <Icon name="link" className="ri" /><div className="grow">Facebook &amp; Instagram</div>
            <span className="chips"><ConnectionChips only={["facebook", "instagram"]} /></span>
            <Icon name="chev" className="chev" />
          </a>
        </div>

        <div className="group-title">App</div>
        <div className="group">
          <a className="row" href="#/settings/telegram">
            <Icon name="bell" className="ri" />
            <div className="grow">Telegram alerts<div className="small muted">Optional · get notified on your phone</div></div>
            <span className="chips"><ConnectionChips only={["telegram"]} /></span>
            <Icon name="chev" className="chev" />
          </a>
          <div className="row">
            <Icon name="moon" className="ri" /><div className="grow">Dark mode</div>
            <button className={`toggle${theme === "dark" ? " on" : ""}`} role="switch" aria-checked={theme === "dark"}
              aria-label="Dark mode" onClick={() => setTheme(theme === "dark" ? "light" : "dark")} />
          </div>
          <div className="row">
            <Icon name="palette" className="ri" /><div className="grow">Accent colour</div>
            <div className="swatches">
              {ACCENTS.map(([name, hex]) => (
                <button key={name} className={`swatch${accent === name ? " on" : ""}`} style={{ background: hex }}
                  aria-label={name} aria-pressed={accent === name} onClick={() => setAccent(name)} />
              ))}
            </div>
          </div>
          <a className="row" href="#/setup">
            <Icon name="wand" className="ri" /><div className="grow">Run the setup wizard again</div>
            <Icon name="chev" className="chev" />
          </a>
        </div>
      </div>
    </section>
  );
}

export function SettingsGroupPage({ group }: { group: SettingGroup }) {
  const { groupSettings, toast } = useApp();
  const keys = groupSettings(group).map(s => s.key);
  const form = useSettingsForm(keys);
  const g = GROUPS[group];

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!Object.keys(form.changed()).length) { toast("No changes to save"); return; }
    const result = await form.save();
    if (result.ok) toast(result.notices.length ? `Saved. ${result.notices.join(" ")}` : "Saved");
  };

  return (
    <section className="page">
      <PageHead title={g.title} back="#/settings" />
      <form className="form" noValidate onSubmit={onSubmit}>
        <p className="note">{g.intro}</p>
        {keys.map(k => <SettingField key={k} {...form.fieldProps(k)} />)}
        <div className="form-actions">
          <button className="btn btn-accent btn-block" type="submit" disabled={form.saving}>
            {form.saving ? "Saving…" : "Save changes"}
          </button>
        </div>
      </form>
    </section>
  );
}

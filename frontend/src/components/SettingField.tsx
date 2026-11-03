import { useState, type ReactNode } from "react";
import { api, ApiError, type FieldErrors, type SettingItem, type SettingKey, type TestResult } from "../api";
import { useApp } from "../store";
import { Icon } from "./Icon";

/** Turns URLs in help text into links. */
function HelpText({ text }: { text: string }) {
  const parts: ReactNode[] = [];
  const re = /https?:\/\/[^\s)]+/g;
  let last = 0;
  for (const match of text.matchAll(re)) {
    parts.push(text.slice(last, match.index));
    parts.push(<a key={match.index} href={match[0]} target="_blank" rel="noopener noreferrer">{match[0].replace(/^https?:\/\//, "")}</a>);
    last = (match.index ?? 0) + match[0].length;
  }
  parts.push(text.slice(last));
  return <span className="help">{parts}</span>;
}

interface FieldProps {
  item: SettingItem;
  value: string;
  onChange: (value: string) => void;
  error?: string;
  autoFocus?: boolean;
}

export function SettingField({ item, value, onChange, error, autoFocus }: FieldProps) {
  const { settings, reload, toast } = useApp();
  const [testing, setTesting] = useState(false);
  const [result, setResult] = useState<TestResult | null>(null);
  const id = `f-${item.key}`;
  const testable = settings.testable.includes(item.key);

  const runTest = async () => {
    setTesting(true);
    try {
      setResult(await api.test(item.key, value));
    } catch {
      setResult({ ok: false, message: "Couldn't reach Postcraft. Is it still running?" });
    } finally {
      setTesting(false);
    }
  };

  const remove = async () => {
    if (!window.confirm(`Remove the saved ${item.label}?`)) return;
    try {
      await api.save({}, [item.key]);
      await reload();
      toast(`${item.label} removed`);
    } catch {
      toast("Couldn't remove it. Is Postcraft still running?", true);
    }
  };

  const input = (
    <input
      id={id}
      name={item.key}
      type={item.secret ? "password" : item.kind === "int" ? "number" : "text"}
      min={item.kind === "int" ? 0 : undefined}
      inputMode={item.kind === "int" ? "numeric" : undefined}
      autoComplete="off"
      spellCheck={false}
      autoFocus={autoFocus}
      aria-invalid={!!error}
      placeholder={item.secret ? (item.is_set ? "Saved. Type a new key to replace it" : "Paste key") : item.default}
      value={value}
      onChange={e => { onChange(e.target.value); setResult(null); }}
    />
  );

  return (
    <div className={`field${error ? " has-error" : ""}`}>
      <label htmlFor={id}>{item.label}{item.optional && <span className="optional">Optional</span>}</label>
      {item.help && <HelpText text={item.help} />}
      {testable ? (
        <div className="key-row">
          {input}
          <button type="button" className="btn" onClick={runTest} disabled={testing}>
            {testing ? <span className="spinner" aria-label="Testing" /> : "Test"}
          </button>
        </div>
      ) : input}
      {item.secret && item.is_set && (
        <div className="saved-note">
          <Icon name="check" /> Saved ({item.value}) · <button type="button" onClick={remove}>Remove</button>
        </div>
      )}
      {(item.link || item.steps.length > 0) && (
        <div className="get-it">
          {item.link && (
            <a className="btn btn-ghost btn-small" href={item.link} target="_blank" rel="noopener noreferrer">
              {item.link_label || "Where to get this"} ↗
            </a>
          )}
          {item.steps.length > 0 && (
            <details className="how-to">
              <summary>How to get this</summary>
              <ol>{item.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
            </details>
          )}
        </div>
      )}
      {result && (
        <div className={`test-result ${result.ok ? "ok" : "bad"}`}>
          <Icon name={result.ok ? "check" : "x"} /><span>{result.message}</span>
        </div>
      )}
      {error && <span className="error">{error}</span>}
    </div>
  );
}

/** Form state for a set of settings: what's typed, what changed, saving and errors. */
export function useSettingsForm(keys: SettingKey[]) {
  const { setting, reload, toast } = useApp();
  // Secrets start empty (the saved value is never sent to the browser); others start with their value
  const initial = () => Object.fromEntries(keys.map(k => [k, setting(k).secret ? "" : setting(k).value])) as Record<SettingKey, string>;
  const [values, setValues] = useState(initial);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [saving, setSaving] = useState(false);

  const changed = () => {
    const out: Partial<Record<SettingKey, string>> = {};
    for (const k of keys) {
      const item = setting(k);
      const v = values[k] ?? "";
      if (item.secret ? v.trim() !== "" : v !== item.value) out[k] = v.trim();
    }
    return out;
  };

  /** Saves changed values. ok is true on success (or when nothing changed). */
  const save = async (): Promise<{ ok: boolean; notices: string[] }> => {
    const toSave = changed();
    if (!Object.keys(toSave).length) return { ok: true, notices: [] };
    setErrors({});
    setSaving(true);
    try {
      const res = await api.save(toSave);
      await reload();
      // Clear typed secrets now that they're saved
      setValues(v => Object.fromEntries(keys.map(k => [k, setting(k).secret ? "" : v[k]])) as Record<SettingKey, string>);
      return { ok: true, notices: res.notices ?? [] };
    } catch (e) {
      if (e instanceof ApiError && e.fieldErrors) setErrors(e.fieldErrors);
      else toast("Couldn't save. Is Postcraft still running?", true);
      return { ok: false, notices: [] };
    } finally {
      setSaving(false);
    }
  };

  const fieldProps = (key: SettingKey) => ({
    item: setting(key),
    value: values[key] ?? "",
    error: errors[key],
    onChange: (v: string) => {
      setValues(prev => ({ ...prev, [key]: v }));
      if (errors[key]) setErrors(prev => ({ ...prev, [key]: undefined }));
    },
  });

  return { values, errors, setErrors, saving, changed, save, fieldProps };
}

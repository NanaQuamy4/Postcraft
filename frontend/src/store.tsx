import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import { api, SETTING_KEYS, type SettingGroup, type SettingItem, type SettingKey, type SettingsResponse, type Status } from "./api";

interface AppState {
  status: Status;
  settings: SettingsResponse;
  /** Re-read status and settings from the server (after a save). */
  reload: () => Promise<void>;
  setting: (key: SettingKey) => SettingItem;
  groupSettings: (group: SettingGroup) => SettingItem[];
  toast: (message: string, bad?: boolean) => void;
}

const AppContext = createContext<AppState | null>(null);

export function useApp(): AppState {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error("useApp must be used inside <AppProvider>");
  return ctx;
}

type Load = { state: "loading" } | { state: "error" } | { state: "ready"; status: Status; settings: SettingsResponse };

export function AppProvider({ children, fallback }: { children: ReactNode; fallback: (failed: boolean) => ReactNode }) {
  const [load, setLoad] = useState<Load>({ state: "loading" });
  const [toastMsg, setToastMsg] = useState<{ text: string; bad: boolean; shown: boolean }>({ text: "", bad: false, shown: false });
  const toastTimer = useRef<number | undefined>(undefined);

  const reload = useCallback(async () => {
    const [status, settings] = await Promise.all([api.status(), api.settings()]);
    setLoad({ state: "ready", status, settings });
  }, []);

  useEffect(() => {
    reload()
      .then(() => undefined)
      .catch(() => setLoad({ state: "error" }));
  }, [reload]);

  // Catch the server and this app drifting apart (a setting added on one side only)
  useEffect(() => {
    if (load.state !== "ready") return;
    const server = new Set(load.settings.settings.map(s => s.key as string));
    const missing = SETTING_KEYS.filter(k => !server.has(k));
    const extra = [...server].filter(k => !(SETTING_KEYS as readonly string[]).includes(k));
    if (missing.length || extra.length) console.warn("Setting list out of sync with server", { missing, extra });
  }, [load]);

  const toast = useCallback((text: string, bad = false) => {
    setToastMsg({ text, bad, shown: true });
    window.clearTimeout(toastTimer.current);
    // Longer messages stay up longer so there's time to read them
    toastTimer.current = window.setTimeout(() => setToastMsg(t => ({ ...t, shown: false })), Math.max(2600, text.length * 60));
  }, []);

  if (load.state !== "ready") return <>{fallback(load.state === "error")}</>;

  const { status, settings } = load;
  const value: AppState = {
    status,
    settings,
    reload,
    toast,
    setting: key => {
      const found = settings.settings.find(s => s.key === key);
      if (!found) throw new Error(`Unknown setting ${key}`);
      return found;
    },
    groupSettings: group => settings.settings.filter(s => s.group === group),
  };

  return (
    <AppContext.Provider value={value}>
      {children}
      <div className={`toast${toastMsg.shown ? " show" : ""}${toastMsg.bad ? " bad" : ""}`} role="status">{toastMsg.text}</div>
    </AppContext.Provider>
  );
}

/** Current page from the address bar: #/settings/ai → ["settings", "ai"] */
export function useHashRoute(): [string, string | undefined] {
  const read = () => {
    // "#/review/12?tab=posted" → ["review", "12"]; the query part is read by the page itself
    const [page, sub] = window.location.hash.replace(/^#\/?/, "").split("?")[0].split("/");
    return [page || "home", sub] as [string, string | undefined];
  };
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const onChange = () => { setRoute(read()); window.scrollTo({ top: 0 }); };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

export const navigate = (hash: string) => { window.location.hash = hash; };

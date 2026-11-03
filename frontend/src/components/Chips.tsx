import type { Connection } from "../api";
import { useApp } from "../store";

const NAMES: Record<Connection, string> = {
  gemini: "Gemini", groq: "Groq", openrouter: "OpenRouter",
  facebook: "Facebook", instagram: "Instagram", telegram: "Telegram",
};

export function ConnectionChips({ only }: { only: Connection[] }) {
  const { status } = useApp();
  return (
    <>
      {only.map(c => (
        <span key={c} className={`chip ${status.connections[c] ? "ok" : "off"}`}>{NAMES[c]}</span>
      ))}
    </>
  );
}

/** First letter of the brand name, for the round avatar. */
export const brandInitial = (name: string) => (name.replace(/^[^a-z0-9]+/i, "")[0] ?? "?").toUpperCase();

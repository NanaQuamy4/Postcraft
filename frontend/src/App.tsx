import { useEffect } from "react";
import { EmptyState, Layout } from "./components/Layout";
import { Home } from "./pages/Home";
import { isGroup } from "./pages/groups";
import { Settings, SettingsGroupPage } from "./pages/Settings";
import { Setup } from "./pages/Setup";
import { AppProvider, navigate, useApp, useHashRoute } from "./store";

const SOON: Record<string, { title: string; text: string }> = {
  bucket: { title: "Bucket", text: "Drag and drop finished designs here instead of using a folder. Postcraft will group and caption them for you." },
  review: { title: "Review", text: "Check each carousel, edit the captions for every platform, then approve, schedule or reject. This replaces the Telegram buttons." },
  calendar: { title: "Calendar", text: "See what's scheduled and what's been posted, with results for each post." },
};

function Pages() {
  const { status } = useApp();
  const [page, sub] = useHashRoute();
  const needsSetup = status.needs_setup.length > 0;

  useEffect(() => {
    if (needsSetup && page !== "setup") navigate("#/setup");
  }, [needsSetup, page]);

  if (page === "setup" || needsSetup) return <main><Setup /></main>;

  let content;
  if (page === "settings") content = isGroup(sub) ? <SettingsGroupPage key={sub} group={sub} /> : <Settings />;
  else if (SOON[page]) content = (
    <section className="page">
      <div className="page-head"><h1>{SOON[page].title}</h1></div>
      <EmptyState icon="wand" title="Coming in the next update"><p className="muted">{SOON[page].text}</p></EmptyState>
    </section>
  );
  else content = <Home />;

  return <Layout page={page in SOON || page === "settings" ? page : "home"}>{content}</Layout>;
}

function Unreachable({ failed }: { failed: boolean }) {
  if (!failed) return null; // still loading; the first load is near-instant
  return (
    <main>
      <EmptyState icon="x" title="Can't reach Postcraft">
        <p className="muted">Make sure Postcraft is running on this computer (python main.py), then reload this page.</p>
      </EmptyState>
    </main>
  );
}

export default function App() {
  return (
    <AppProvider fallback={failed => <Unreachable failed={failed} />}>
      <Pages />
    </AppProvider>
  );
}

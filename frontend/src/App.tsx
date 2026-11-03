import { useEffect } from "react";
import { EmptyState, Layout } from "./components/Layout";
import { Bucket } from "./pages/Bucket";
import { Calendar } from "./pages/Calendar";
import { Home } from "./pages/Home";
import { isGroup } from "./pages/groups";
import { Review } from "./pages/Review";
import { ReviewDetail } from "./pages/ReviewDetail";
import { Settings, SettingsGroupPage } from "./pages/Settings";
import { Setup } from "./pages/Setup";
import { AppProvider, navigate, useApp, useHashRoute } from "./store";

const PAGES = ["home", "bucket", "review", "calendar", "settings"];

function Pages() {
  const { status } = useApp();
  const [page, sub] = useHashRoute();
  const needsSetup = status.needs_setup.length > 0;

  useEffect(() => {
    if (needsSetup && page !== "setup") navigate("#/setup");
  }, [needsSetup, page]);

  if (page === "setup" || needsSetup) return <main><Setup /></main>;

  let content;
  if (page === "bucket") content = <Bucket />;
  else if (page === "review") content = sub && /^\d+$/.test(sub) ? <ReviewDetail key={sub} id={Number(sub)} /> : <Review />;
  else if (page === "calendar") content = <Calendar />;
  else if (page === "settings") content = isGroup(sub) ? <SettingsGroupPage key={sub} group={sub} /> : <Settings />;
  else content = <Home />;

  return <Layout page={PAGES.includes(page) ? page : "home"}>{content}</Layout>;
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

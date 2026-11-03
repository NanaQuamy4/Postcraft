import { useEffect, useState, type FormEvent } from "react";
import type { FieldErrors, SettingKey } from "../api";
import { Logo } from "../components/Layout";
import { SettingField, useSettingsForm } from "../components/SettingField";
import { navigate, useApp } from "../store";

const AI_KEYS: SettingKey[] = ["GEMINI_API_KEY", "GROQ_API_KEY", "OPENROUTER_API_KEY"];

interface Step {
  title: string;
  lead: string;
  note?: string;
  keys: SettingKey[];
  skippable?: boolean;
  /** Returns field errors that block Continue, or null. */
  check?: (values: Record<SettingKey, string>, isSaved: (k: SettingKey) => boolean) => FieldErrors | null;
}

const STEPS: Step[] = [
  {
    title: "Your brand",
    lead: "This is how Postcraft writes about you. You can change it later in Settings.",
    keys: ["BRAND_NAME", "BRAND_NICHE", "BRAND_INSTAGRAM", "BRAND_TIKTOK", "BRAND_LOCATION", "TARGET_AUDIENCE"],
    check: v => (v.BRAND_NAME.trim() ? null : { BRAND_NAME: "Add your brand name to continue" }),
  },
  {
    title: "AI keys",
    lead: "Postcraft reads your designs with AI. You need at least one key. Gemini is free and takes about a minute: click the button under it to get one.",
    keys: AI_KEYS,
    check: (v, isSaved) =>
      AI_KEYS.some(k => v[k].trim() || isSaved(k)) ? null : { GEMINI_API_KEY: "Add at least one AI key to continue" },
  },
  {
    title: "Connect Facebook & Instagram",
    lead: "This lets Postcraft post for you and read how your posts do. Nothing is posted without your approval. It takes about 10 minutes the first time; you can skip it and come back from Settings.",
    note: "You'll need a Facebook Page, and an Instagram professional account linked to it. Fill these in from top to bottom: each field has a button that opens the right page and steps for what to click. A one-click Facebook sign-in will replace this in a later version.",
    keys: ["META_APP_ID", "META_APP_SECRET", "FACEBOOK_PAGE_TOKEN", "FACEBOOK_PAGE_ID", "IMGBB_API_KEY"],
    skippable: true,
  },
  {
    title: "Phone alerts (optional)",
    lead: "Get a Telegram message when posts are ready, with Approve and Reject buttons for when you're away from your computer. Everything else happens in Postcraft.",
    keys: ["TELEGRAM_BOT_TOKEN"],
    skippable: true,
  },
  {
    title: "You're set",
    lead: "Postcraft has what it needs. Next, drop your finished designs in the Bucket and Postcraft will caption them.",
    keys: [],
  },
];

export function Setup() {
  const { status } = useApp();
  const [step, setStep] = useState(0);
  // Only offer "Close" when setup was opened from Settings, not on a first run
  const [required] = useState(status.needs_setup.length > 0);

  const go = (delta: number) => { setStep(s => s + delta); window.scrollTo({ top: 0 }); };
  const finish = () => navigate("#/bucket");

  return (
    <section className="wizard">
      <Logo size={34} />
      <div className="steps" aria-label={`Step ${step + 1} of ${STEPS.length}`}>
        {STEPS.map((_, i) => <span key={i} className={i <= step ? "on" : ""} />)}
      </div>
      <WizardStep key={step} step={STEPS[step]} index={step} required={required}
        onBack={() => go(-1)} onNext={() => go(1)} onFinish={finish} />
    </section>
  );
}

function WizardStep({ step, index, required, onBack, onNext, onFinish }: {
  step: Step; index: number; required: boolean;
  onBack: () => void; onNext: () => void; onFinish: () => void;
}) {
  const { setting, toast } = useApp();
  const form = useSettingsForm(step.keys);
  const last = index === STEPS.length - 1;

  useEffect(() => { document.title = `${step.title} · Postcraft`; return () => { document.title = "Postcraft"; }; }, [step.title]);

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (last) { onFinish(); return; }
    const problems = step.check?.(form.values, k => setting(k).is_set);
    if (problems) { form.setErrors(problems); return; }
    const result = await form.save();
    if (!result.ok) return;
    if (result.notices.length) toast(result.notices.join(" "));
    onNext();
  };

  return (
    <form className="wiz-step" noValidate onSubmit={onSubmit}>
      <h1>{step.title}</h1>
      <p className="lead">{step.lead}</p>
      {step.note && <p className="note">{step.note}</p>}
      {step.keys.map((k, i) => <SettingField key={k} {...form.fieldProps(k)} autoFocus={i === 0} />)}
      <div className="wiz-nav">
        <div>
          {index > 0 && !last && <button type="button" className="btn btn-ghost" onClick={onBack}>Back</button>}
          {!required && !last && <button type="button" className="btn btn-ghost" onClick={onFinish}>Close</button>}
        </div>
        <div className="right">
          {step.skippable && <button type="button" className="btn" onClick={onNext}>Skip for now</button>}
          <button type="submit" className="btn btn-accent" disabled={form.saving}>
            {last ? "Open the Bucket" : form.saving ? "Saving…" : "Continue"}
          </button>
        </div>
      </div>
    </form>
  );
}

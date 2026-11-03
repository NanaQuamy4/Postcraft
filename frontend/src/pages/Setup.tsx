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
    lead: "Postcraft reads your designs with AI. Add at least one key. Gemini has a free tier.",
    keys: AI_KEYS,
    check: (v, isSaved) =>
      AI_KEYS.some(k => v[k].trim() || isSaved(k)) ? null : { GEMINI_API_KEY: "Add at least one AI key to continue" },
  },
  {
    title: "Connect Facebook & Instagram",
    lead: "Add these to let Postcraft post for you. Nothing is posted without your approval. You can skip this and add them later.",
    note: "You'll find these in your Meta developer app at developers.facebook.com. A one-click Facebook sign-in will replace these fields in a later version.",
    keys: ["FACEBOOK_PAGE_ID", "FACEBOOK_PAGE_TOKEN", "META_APP_ID", "META_APP_SECRET", "IMGBB_API_KEY"],
    skippable: true,
  },
  {
    title: "You're set",
    lead: "Postcraft has what it needs. The Bucket, where you drop designs, is the next part being built. Until then the engine keeps watching your folder if you set one.",
    keys: [],
  },
];

export function Setup() {
  const { status } = useApp();
  const [step, setStep] = useState(0);
  // Only offer "Close" when setup was opened from Settings, not on a first run
  const [required] = useState(status.needs_setup.length > 0);

  const go = (delta: number) => { setStep(s => s + delta); window.scrollTo({ top: 0 }); };
  const finish = () => navigate("#/home");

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
            {last ? "Open Postcraft" : form.saving ? "Saving…" : "Continue"}
          </button>
        </div>
      </div>
    </form>
  );
}

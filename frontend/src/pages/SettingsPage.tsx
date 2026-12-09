import { useEffect, useId, useState } from "react";
import { CircleAlert, CircleCheck, ExternalLink, KeyRound, Lock } from "lucide-react";
import { useAiSettings, useSaveAiSettings, useTestAi } from "@/api/hooks";
import type { AIChoice, AIKeyProvider, AIProviderSettings, AISettings, AITestResult } from "@/api/types";
import { PageHeader } from "@/components/layout/PageHeader";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Input, Label } from "@/components/ui/Field";
import { ErrorState, Skeleton, errorMessage } from "@/components/ui/Feedback";
import { useToast } from "@/components/ui/Toast";
import { useI18n, type TKey } from "@/i18n";
import { cn } from "@/lib/cn";

const CHOICES: AIChoice[] = ["auto", "gemini", "openai", "anthropic", "offline"];
const PROVIDERS: AIKeyProvider[] = ["gemini", "openai", "anthropic"];

const INFO: Record<AIKeyProvider, { name: string; company: string; keyUrl: string; keyPrefix: string }> = {
  gemini: { name: "Gemini", company: "Google", keyUrl: "https://aistudio.google.com/apikey", keyPrefix: "AIza…" },
  openai: { name: "ChatGPT", company: "OpenAI", keyUrl: "https://platform.openai.com/api-keys", keyPrefix: "sk-…" },
  anthropic: { name: "Claude", company: "Anthropic", keyUrl: "https://console.anthropic.com/settings/keys", keyPrefix: "sk-ant-…" },
};

function choiceName(t: (k: TKey) => string, c: AIChoice): string {
  if (c === "auto") return t("settings.choice.auto");
  if (c === "offline") return t("settings.choice.offline");
  return `${INFO[c].name} (${INFO[c].company})`;
}

function ProviderChoice({ data }: { data: AISettings }) {
  const { t } = useI18n();
  const toast = useToast();
  const save = useSaveAiSettings();
  const name = useId();

  const pick = (provider: AIChoice) => {
    if (provider === data.provider) return;
    save.mutate(
      { provider },
      {
        onSuccess: () => toast({ tone: "success", title: t("settings.saved") }),
        onError: (e) => toast({ tone: "error", title: t("error.title"), description: errorMessage(e, t) }),
      },
    );
  };

  return (
    <Card className="p-5">
      <fieldset disabled={!data.editable || save.isPending}>
        <legend className="text-[15px] font-semibold">{t("settings.provider.title")}</legend>
        <p className="mt-1 text-[13.5px] text-fg-muted">{t("settings.provider.body")}</p>
        <div className="mt-4 grid gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-2 xl:grid-cols-5">
          {CHOICES.map((c) => {
            const missingKey = c !== "auto" && c !== "offline" && !data.providers[c].key_set;
            const selected = data.provider === c;
            return (
              <label
                key={c}
                className={cn(
                  "flex cursor-pointer items-start gap-2.5 bg-surface px-3.5 py-3 transition-colors has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-brand",
                  selected ? "bg-surface-2" : "hover:bg-surface-2/60",
                  c === "offline" && "sm:col-span-2 xl:col-span-1",
                  !data.editable && "cursor-default",
                )}
              >
                <input type="radio" name={name} value={c} checked={selected} onChange={() => pick(c)} className="mt-1 accent-[var(--brand)]" />
                <span className="min-w-0">
                  <span className="block text-[14px] font-medium">{choiceName(t, c)}</span>
                  <span className={cn("mt-0.5 block text-xs leading-relaxed", missingKey ? "text-medium" : "text-fg-subtle")}>
                    {missingKey ? t("settings.choice.needs_key") : t(`settings.choice.${c}.hint` as TKey)}
                  </span>
                </span>
              </label>
            );
          })}
        </div>
      </fieldset>
      <p className="mt-3 flex items-center gap-2 text-[13px] text-fg-muted">
        <span className={cn("size-2 rounded-full", data.active === "offline" ? "bg-fg-subtle" : "bg-ok")} aria-hidden />
        {t("settings.in_use", { name: choiceName(t, data.active) })}
      </p>
    </Card>
  );
}

function KeyStatus({ p }: { p: AIProviderSettings }) {
  const { t } = useI18n();
  if (!p.key_set) return <span className="text-[13px] text-fg-subtle">{t("settings.key.none")}</span>;
  return (
    <span className="inline-flex items-center gap-1.5 text-[13px] text-ok">
      <CircleCheck className="size-3.5" aria-hidden />
      {t(p.key_source === "app" ? "settings.key.app" : "settings.key.env")}
      <bdi dir="ltr" className="font-mono text-xs text-fg-muted">{p.key_hint}</bdi>
    </span>
  );
}

function ProviderCard({ id, p, editable }: { id: AIKeyProvider; p: AIProviderSettings; editable: boolean }) {
  const { t } = useI18n();
  const toast = useToast();
  const save = useSaveAiSettings();
  const test = useTestAi();
  const [key, setKey] = useState("");
  const [model, setModel] = useState(p.model === p.default_model ? "" : p.model);
  const [result, setResult] = useState<AITestResult | null>(null);
  const info = INFO[id];
  const keyId = `${id}-key`;
  const modelId = `${id}-model`;

  useEffect(() => setModel(p.model === p.default_model ? "" : p.model), [p.model, p.default_model]);

  const savedModel = p.model === p.default_model ? "" : p.model;
  const dirty = key.trim() !== "" || model.trim() !== savedModel;
  const onError = (e: unknown) => toast({ tone: "error", title: t("error.title"), description: errorMessage(e, t) });

  const onSave = () => {
    const body: { api_key?: string; model?: string } = { model: model.trim() };
    if (key.trim()) body.api_key = key.trim();
    save.mutate({ [id]: body }, {
      onSuccess: () => { setKey(""); setResult(null); toast({ tone: "success", title: t("settings.saved") }); },
      onError,
    });
  };
  const onRemove = () =>
    save.mutate({ [id]: { api_key: "" } }, {
      onSuccess: () => { setResult(null); toast({ tone: "success", title: t("settings.key.removed") }); },
      onError,
    });
  const onTest = () =>
    test.mutate(
      { provider: id, api_key: key.trim() || undefined, model: model.trim() || undefined },
      { onSuccess: setResult, onError },
    );

  return (
    <Card className="flex flex-col p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h3 className="text-[15px] font-semibold">
          {info.name} <span className="font-normal text-fg-subtle">· {info.company}</span>
        </h3>
        <KeyStatus p={p} />
      </div>
      <a
        href={info.keyUrl} target="_blank" rel="noreferrer noopener"
        className="mt-1 inline-flex w-fit items-center gap-1 text-[13px] text-brand hover:underline"
      >
        {t("settings.key.get", { company: info.company })}
        <ExternalLink className="size-3" aria-hidden />
      </a>

      <form
        className="mt-4 flex flex-1 flex-col gap-3"
        onSubmit={(e) => { e.preventDefault(); if (dirty) onSave(); }}
      >
        <fieldset disabled={!editable} className="contents">
          <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-1">
          <div>
            <Label htmlFor={keyId}>{t("settings.key.label")}</Label>
            <Input
              id={keyId} type="password" dir="ltr" autoComplete="off" spellCheck={false}
              value={key} onChange={(e) => { setKey(e.target.value); setResult(null); }}
              placeholder={p.key_set ? t("settings.key.replace") : info.keyPrefix}
              className="font-mono placeholder:font-sans"
            />
          </div>
          <div>
            <Label htmlFor={modelId} hint={t("settings.model.hint")}>{t("settings.model.label")}</Label>
            <Input
              id={modelId} dir="ltr" autoComplete="off" spellCheck={false}
              value={model} onChange={(e) => { setModel(e.target.value); setResult(null); }}
              placeholder={p.default_model}
              className="font-mono"
            />
          </div>
          </div>

          {result && (
            <p
              role="status"
              className={cn("flex items-start gap-1.5 text-[13px]", result.ok ? "text-ok" : "text-critical")}
            >
              {result.ok ? <CircleCheck className="mt-0.5 size-3.5 shrink-0" aria-hidden /> : <CircleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden />}
              <span>
                {result.ok ? t("settings.test.ok", { model: result.model, ms: result.latency_ms }) : result.message}
              </span>
            </p>
          )}

          <div className="mt-auto flex flex-wrap items-center gap-2 pt-1">
            <Button type="submit" variant="primary" size="sm" loading={save.isPending} disabled={!dirty}>
              {t("action.save")}
            </Button>
            <Button size="sm" onClick={onTest} loading={test.isPending} disabled={!p.key_set && !key.trim()}>
              {t("settings.test")}
            </Button>
            {p.key_source === "app" && (
              <Button variant="ghost" size="sm" onClick={onRemove} disabled={save.isPending} className="ms-auto text-critical hover:text-critical">
                {t("settings.key.remove")}
              </Button>
            )}
          </div>
        </fieldset>
      </form>
    </Card>
  );
}

export default function SettingsPage() {
  const { t } = useI18n();
  const { data, error, refetch } = useAiSettings();

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader title={t("nav.settings")} subtitle={t("settings.subtitle")} />
      {error ? (
        <ErrorState error={error} onRetry={() => void refetch()} />
      ) : !data ? (
        <div className="space-y-4">
          <Skeleton className="h-44 rounded-2xl" />
          <div className="grid gap-4 xl:grid-cols-3">
            {PROVIDERS.map((p) => <Skeleton key={p} className="h-72 rounded-2xl" />)}
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          {!data.editable && (
            <p className="flex items-start gap-2 rounded-lg border border-line bg-surface-2/60 px-4 py-3 text-[13.5px] text-fg-muted">
              <Lock className="mt-0.5 size-4 shrink-0" aria-hidden />
              {t("settings.locked")}
            </p>
          )}
          <ProviderChoice data={data} />
          <div className="grid gap-4 xl:grid-cols-3">
            {PROVIDERS.map((id) => <ProviderCard key={id} id={id} p={data.providers[id]} editable={data.editable} />)}
          </div>
          <p className="flex items-start gap-2 text-[13px] leading-relaxed text-fg-subtle">
            <KeyRound className="mt-0.5 size-4 shrink-0" aria-hidden />
            {t("settings.privacy")}
          </p>
        </div>
      )}
    </div>
  );
}

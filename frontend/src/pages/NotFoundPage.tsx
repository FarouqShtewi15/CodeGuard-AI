import { Compass } from "lucide-react";
import { EmptyState } from "@/components/ui/Feedback";
import { LinkButton } from "@/components/ui/Button";
import { useI18n } from "@/i18n";

export default function NotFoundPage() {
  const { t } = useI18n();
  return (
    <div className="mx-auto max-w-xl py-16">
      <div className="mb-2 text-center font-display text-8xl font-semibold tracking-tight text-fg-subtle">404</div>
      <EmptyState
        icon={<Compass className="size-6" />}
        title={t("notfound.title")}
        body={t("notfound.body")}
        action={<LinkButton to="/" variant="primary">{t("notfound.cta")}</LinkButton>}
      />
    </div>
  );
}

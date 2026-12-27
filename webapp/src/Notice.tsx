import { errorMessage, messages } from "./i18n";
import type { Locale } from "./i18n";

interface NoticeProps {
  locale: Locale;
  error: Error | string;
  onClose?: () => void;
  onRetry?: () => void;
}

export default function Notice({ locale, error, onClose, onRetry }: NoticeProps) {
  const t = messages[locale];
  return (
    <div className="notice" role="status">
      <span>{typeof error === "string" ? error : errorMessage(error, locale)}</span>
      {onRetry && <button className="notice-retry" type="button" onClick={onRetry}>{t.retry}</button>}
      {onClose && <button type="button" onClick={onClose} aria-label={t.close}>×</button>}
    </div>
  );
}

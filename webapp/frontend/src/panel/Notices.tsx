import { ExclamationIcon, RetryIcon } from "../ui/icons";

interface ErrorNoticeProps {
  message: string;
  onRetry?: (() => void) | undefined;
  onClose: () => void;
}

export function ErrorNotice({ message, onRetry, onClose }: ErrorNoticeProps) {
  return (
    <section className="error-notice" role="alert">
      <span className="tone-badge tone-alert-badge" aria-hidden="true">
        <ExclamationIcon size={16} strokeWidth={2.4} />
      </span>
      <h2 className="progress-title">Nie udało się</h2>
      <p>{message}</p>
      <div className="notice-actions">
        {onRetry ? (
          <button
            type="button"
            className="button button-primary"
            onClick={onRetry}
          >
            <RetryIcon size={16} />
            Spróbuj ponownie
          </button>
        ) : null}
        <button
          type="button"
          className="button button-secondary"
          onClick={onClose}
        >
          Wybierz inną działkę
        </button>
      </div>
    </section>
  );
}

interface WaitingNoticeProps {
  parcelLabel: string;
  message: string;
  hasPartial: boolean;
  polling: boolean;
  onWait: () => void;
  onCancel: () => void;
}

export function WaitingNotice({
  parcelLabel,
  message,
  hasPartial,
  polling,
  onWait,
  onCancel,
}: WaitingNoticeProps) {
  return (
    <section className="waiting-notice no-print" aria-labelledby="wait-title">
      <h2 id="wait-title" className="progress-title">
        {hasPartial ? "Dostępne dane" : parcelLabel}
      </h2>
      <p role="status">{message}</p>
      <div className="notice-actions">
        {polling ? (
          <p className="waiting-state">Czekam na pełny raport…</p>
        ) : (
          <button
            className="button button-primary"
            type="button"
            onClick={onWait}
          >
            Czekaj na pełny raport
          </button>
        )}
        <button
          className="button button-secondary"
          type="button"
          onClick={onCancel}
        >
          Wróć do działki
        </button>
      </div>
    </section>
  );
}

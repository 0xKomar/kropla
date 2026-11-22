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

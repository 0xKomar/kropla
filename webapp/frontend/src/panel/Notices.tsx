import { CloseIcon, ExclamationIcon, RetryIcon } from "../ui/icons";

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
      <h1 className="progress-title">Nie udało się</h1>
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

interface HintCardProps {
  onDismiss: () => void;
}

export function HintCard({ onDismiss }: HintCardProps) {
  return (
    <section className="hint" aria-labelledby="hint-title">
      <div className="card-topbar">
        <h1 id="hint-title" className="hint-title">
          Woda na działce
        </h1>
        <button
          type="button"
          className="icon-button"
          aria-label="Zamknij podpowiedź"
          onClick={onDismiss}
        >
          <CloseIcon size={16} />
        </button>
      </div>
      <p className="muted">
        Sprawdź, gdzie zatrzymać wodę na polu i jak susza dotykała Twoją uprawę.
      </p>
      <ol className="hint-steps">
        <li>Przybliż mapę do swojego pola</li>
        <li>Kliknij działkę</li>
        <li>Wybierz uprawę i zobacz raport</li>
      </ol>
    </section>
  );
}

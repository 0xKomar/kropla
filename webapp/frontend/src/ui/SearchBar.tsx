import { useId, useState } from "react";
import { CloseIcon, DropIcon, SearchIcon, WaveIcon } from "./icons";

interface SearchBarProps {
  pending: boolean;
  error: string | null;
  onRetry?: (() => void) | undefined;
  onSearch: (query: string) => void;
  onClearError: () => void;
}

export function LookupNotice({
  message,
  id,
  retry,
  dismiss,
}: {
  message: string;
  id?: string;
  retry?: (() => void) | undefined;
  dismiss: () => void;
}) {
  return (
    <div className="search-error no-print">
      <p id={id} role="alert">
        {message}
      </p>
      <div className="search-error-actions">
        {retry ? (
          <button type="button" className="button" onClick={retry}>
            Spróbuj ponownie
          </button>
        ) : null}
        <button
          type="button"
          className="button button-secondary"
          onClick={dismiss}
        >
          Zamknij komunikat
        </button>
      </div>
    </div>
  );
}

export function SearchBar({
  pending,
  error,
  onRetry,
  onSearch,
  onClearError,
}: SearchBarProps) {
  const [query, setQuery] = useState("");
  const inputId = useId();
  const errorId = useId();
  const trimmed = query.trim();

  return (
    <search className="search">
      <form
        className="search-field"
        onSubmit={(event) => {
          event.preventDefault();
          if (trimmed.length >= 3) onSearch(trimmed);
        }}
      >
        <label htmlFor={inputId} className="visually-hidden">
          Numer działki
        </label>
        <span className="search-brand" aria-hidden="true">
          <DropIcon size={21} />
          <WaveIcon size={20} />
        </span>
        <input
          id={inputId}
          className="search-input"
          type="search"
          enterKeyHint="search"
          autoComplete="off"
          spellCheck={false}
          placeholder="Wpisz numer działki lub kliknij ją na mapie"
          value={query}
          aria-describedby={error ? errorId : undefined}
          aria-invalid={error ? true : undefined}
          onChange={(event) => {
            setQuery(event.target.value);
            if (error) onClearError();
          }}
        />
        {query && !pending ? (
          <button
            type="button"
            className="icon-button search-clear"
            aria-label="Wyczyść"
            onClick={() => {
              setQuery("");
              onClearError();
            }}
          >
            <CloseIcon size={14} />
          </button>
        ) : null}
        <button
          type="submit"
          className="search-submit"
          aria-label="Szukaj działki"
          disabled={trimmed.length < 3 || pending}
        >
          {pending ? (
            <span className="spinner" aria-hidden="true" />
          ) : (
            <SearchIcon />
          )}
        </button>
      </form>
      {pending ? (
        <p className="search-progress" role="status">
          Szukam działki…
        </p>
      ) : null}
      {error ? (
        <LookupNotice
          message={error}
          id={errorId}
          retry={onRetry}
          dismiss={onClearError}
        />
      ) : null}
    </search>
  );
}

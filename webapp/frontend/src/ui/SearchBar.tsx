import { useId, useState } from "react";
import { CloseIcon, SearchIcon } from "./icons";

interface SearchBarProps {
  pending: boolean;
  error: string | null;
  onSearch: (query: string) => void;
  onClearError: () => void;
}

/** Spotlight-like search field floating at the top of the map. */
export function SearchBar({
  pending,
  error,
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
        {pending ? (
          <span className="spinner" role="status" aria-label="Szukam działki" />
        ) : (
          <SearchIcon className="search-icon" />
        )}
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
        {query ? (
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
      </form>
      {error ? (
        <p id={errorId} className="search-error" role="alert">
          {error}
        </p>
      ) : null}
    </search>
  );
}

import { useState } from "react";

const tonnes = new Intl.NumberFormat("pl-PL", { maximumSignificantDigits: 3 });

export function BreakEven() {
  const [cost, setCost] = useState("");
  const [margin, setMargin] = useState("");
  const parse = (text: string) => {
    const value = text.trim().replace(",", ".");
    const amount = Number(value);
    return /^\d+(\.\d+)?$/.test(value) && Number.isFinite(amount)
      ? amount
      : NaN;
  };
  const annualCost = parse(cost);
  const marginPerTonne = parse(margin);
  const threshold = annualCost / marginPerTonne;
  const valid =
    annualCost >= 0 && marginPerTonne > 0 && Number.isFinite(threshold);

  return (
    <>
      <details className="break-even">
        <summary>Ile plonu musi się uratować, żeby koszt się zwrócił?</summary>
        <p>
          Wpisz swoje kwoty dla jednego sezonu. Przy inwestycji wieloletniej
          dolicz roczną część wydatku i utrzymanie. Uwzględnij tylko przyznane
          dopłaty.
        </p>
        <label>
          Twój koszt na sezon (zł)
          <input
            inputMode="decimal"
            value={cost}
            onChange={(e) => setCost(e.target.value)}
          />
        </label>
        <label>
          Kwota ze sprzedaży dodatkowej tony po odjęciu kosztów jej zbioru i
          sprzedaży (zł/t)
          <input
            inputMode="decimal"
            value={margin}
            onChange={(e) => setMargin(e.target.value)}
          />
        </label>
        <output aria-live="polite">
          {valid
            ? `Próg zwrotu to ok. ${tonnes.format(threshold)} t plonu łącznie w sezonie. Faktyczny wpływ działania na plon pozostaje nieznany.`
            : cost && margin
              ? "Podaj koszt równy co najmniej zero i dodatnią kwotę za tonę."
              : ""}
        </output>
      </details>
      {valid && (
        <p className="print-only break-even-result">
          Próg zwrotu przy koszcie {cost} zł na sezon i marży {margin} zł/t
          wynosi ok. {tonnes.format(threshold)} t dodatkowego plonu na sezon.
        </p>
      )}
    </>
  );
}

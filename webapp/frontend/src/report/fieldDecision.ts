import type { Action, ParcelReport, Risk } from "../api/types";
import { formatNumber } from "../lib/format";

const firstStep: Record<Action["kind"], string> = {
  pond: "Po większym deszczu sprawdź na mapie i w terenie, czy woda zbiera się we wskazanym miejscu. Przed decyzją poproś o wycenę wykopu i utrzymania.",
  weir: "Obejrzyj wskazany odcinek rowu z jego zarządcą i ustal, które pola objęłoby spiętrzenie.",
  windbreak:
    "Zmierz na mapie proponowany pas. Do kosztu sadzenia i pielęgnacji dolicz powierzchnię wyłączoną z uprawy.",
  depression:
    "Po deszczu sprawdź zasięg zastoiska. Porównaj plon z tego fragmentu pola z kosztem jego uprawy.",
  soil: "Zacznij od fragmentu pola. Zapisz koszt zabiegu i porównaj plon z podobnym fragmentem uprawianym jak dotąd.",
  drainage:
    "Po opadzie sprawdź na polu przebieg odpływu. Przed pracami ustal z zarządcą, dokąd trafi woda.",
};

const checks: Record<Risk["kind"], string> = {
  waterlogging:
    "Po deszczu sprawdź, gdzie woda utrudnia wjazd. Porównaj plon z tych miejsc z resztą pola.",
  erosion:
    "Po ulewie obejrzyj zaznaczony stok i sprawdź, którędy odpływa ziemia.",
  inflow: "Po większym deszczu sprawdź miejsce, w którym woda wpływa na pole.",
  drying: "Porównaj wschody na wzniesieniach i w niższej części pola.",
  drought: "Porównaj plony z suchych sezonów z plonami z pozostałych lat.",
  wind: "Sprawdź w terenie, czy rośliny przy odsłoniętej granicy pola przesychają szybciej.",
};

export function fieldDecision(report: ParcelReport, reason: string | null) {
  const action =
    !reason && [...report.actions].sort((a, b) => a.priority - b.priority)[0];
  if (action)
    return {
      action,
      title: action.title,
      benefit: action.benefit,
      step: firstStep[action.kind],
    };
  const risks = report.risks.filter((r) => r.level === "high");
  const risk = risks.find((r) => r.kind === "waterlogging") ?? risks[0];
  if (!risk) return null;
  const wetArea =
    risk.kind === "waterlogging" && risk.share_of_parcel_pct != null
      ? (report.parcel.area_ha * risk.share_of_parcel_pct) / 100
      : null;
  return {
    risk,
    title: wetArea
      ? `Na ok. ${formatNumber(wetArea, wetArea < 0.1 ? 2 : 1)} ha może stać woda`
      : risk.title,
    step: checks[risk.kind],
  };
}

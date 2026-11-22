import type { LocalFunding } from "../api/types";

/**
 * Example "Nabory w twojej okolicy" result for the Zakrzów demo parcel (gm. Skalbmierz).
 * Served in `?mock=1` mode and used by tests. The calls are illustrative, not real
 * announcements, so every title says "Przykład" and links point at institution home pages.
 */
export const skalbmierzLocalFunding: LocalFunding = {
  status: "ok",
  checked_at: "2026-11-20T09:30:00+01:00",
  commune: "Skalbmierz",
  county: "kazimierski",
  voivodeship: "świętokrzyskie",
  note: "Dane przykładowe – w trybie demonstracyjnym nie łączymy się z wyszukiwarką.",
  items: [
    {
      title: "Przykład: nabór wniosków o dotację na małą retencję",
      institution: "WFOŚiGW w Kielcach",
      level: "wojewodztwo",
      topic: "retencja",
      status: "unknown",
      open_from: null,
      open_to: null,
      rate: null,
      cap: null,
      eligible: null,
      url: "https://www.wfos.com.pl/",
      published: "2026-09-03",
      source_domain: "wfos.com.pl",
    },
    {
      title:
        "Przykład: zalesianie i tworzenie zadrzewień śródpolnych (PS WPR I.10.12)",
      institution: "ARiMR",
      level: "kraj",
      topic: "zadrzewienia",
      status: "closed",
      open_from: "2026-06-02",
      open_to: "2026-07-31",
      rate: "stawka ryczałtowa za 1 ha",
      cap: null,
      eligible: "rolnicy i właściciele gruntów ornych",
      url: "https://www.gov.pl/web/arimr",
      published: "2026-05-29",
      source_domain: "gov.pl",
    },
    {
      title: "Przykład: dotacja celowa dla spółek wodnych na 2027 r.",
      institution: "Świętokrzyski Urząd Wojewódzki w Kielcach",
      level: "wojewodztwo",
      topic: "spolka_wodna",
      status: "upcoming",
      open_from: "2027-01-12",
      open_to: "2027-02-13",
      rate: "do 50% kosztów",
      cap: null,
      eligible: "spółki wodne, których członkami są rolnicy",
      url: "https://www.gov.pl/web/uw-swietokrzyski",
      published: "2026-11-14",
      source_domain: "gov.pl",
    },
    {
      title: "Przykład: dotacja do budowy studni głębinowej w gospodarstwie",
      institution: "Urząd Miasta i Gminy Skalbmierz",
      level: "gmina",
      topic: "studnia",
      status: "open",
      open_from: "2026-11-02",
      open_to: "2026-12-11",
      rate: "50% kosztów",
      cap: "do 6000 zł",
      eligible: "właściciele gospodarstw rolnych z terenu gminy",
      url: "https://www.skalbmierz.pl/",
      published: "2026-10-28",
      source_domain: "skalbmierz.pl",
    },
  ],
};

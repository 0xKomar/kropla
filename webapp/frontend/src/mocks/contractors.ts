import type {
  Advisor,
  ContractorKind,
  Firm,
  NearbyContractors,
} from "../api/types";

/**
 * Example "Kto to zrobi w okolicy" answers for the Zakrzów demo parcel (gm. Skalbmierz,
 * pow. kazimierski). Served in `?mock=1` mode and used by tests. Everything here is
 * illustrative: offices say "Przykład", firms are "Przykładowa firma…", phone numbers are
 * placeholders and firm links point at example.com.
 */
const services: Record<ContractorKind, string> = {
  pond: "kopanie stawów, roboty ziemne, budowa zbiorników wodnych",
  weir: "melioracje, budowa zastawek, konserwacja rowów",
  drainage: "melioracje, budowa zastawek, konserwacja rowów",
  windbreak:
    "szkółka drzew i krzewów, nasadzenia zadrzewień, zakładanie żywopłotów",
};

const odr: Advisor = {
  kind: "odr",
  name: "Przykład: Powiatowy Zespół Doradztwa Rolniczego w Kazimierzy Wielkiej",
  helps_with:
    "Bezpłatna porada w gospodarstwie, pomoc przy wniosku o dotację i wyborze rozwiązania.",
  town: "Kazimierza Wielka",
  phone: "41 000 00 00",
  email: null,
  website: "https://www.sodr.pl",
  url: "https://www.sodr.pl/",
  source_domain: "sodr.pl",
  quote:
    "Przykład: Powiatowy Zespół Doradztwa Rolniczego w Kazimierzy Wielkiej, 28-500 Kazimierza Wielka, tel. 41 000 00 00",
  verified: true,
  distance_km: 8.5,
};

const water: Advisor = {
  kind: "wody_polskie",
  name: "Przykład: Nadzór Wodny w Kazimierzy Wielkiej",
  helps_with:
    "Zgłoszenie wodnoprawne lub pozwolenie na staw, zastawkę albo zmianę rowu.",
  town: "Kazimierza Wielka",
  phone: "41 000 00 01",
  email: null,
  website: "https://www.gov.pl",
  url: "https://www.gov.pl/web/wody-polskie",
  source_domain: "gov.pl",
  quote: null,
  verified: true,
  distance_km: 8.5,
};

const spolka: Advisor = {
  kind: "spolka_wodna",
  name: "Przykład: Gminna Spółka Wodna w Skalbmierzu",
  helps_with:
    "Rowy i urządzenia melioracyjne na terenie spółki, uzgodnienie zastawki.",
  town: null,
  phone: null,
  email: null,
  website: null,
  url: null,
  source_domain: null,
  quote: null,
  verified: false,
  distance_km: null,
};

function exampleFirm(
  n: number,
  town: string,
  distance: number,
  servicesList: string[],
  quote: string,
): Firm {
  return {
    name: `Przykładowa firma ${n}`,
    town,
    distance_km: distance,
    services: servicesList,
    area_served: "powiat kazimierski i okolice",
    phone: n === 1 ? "600 000 000" : null,
    email: null,
    nip: null,
    website: `https://example.com/firma-${n}`,
    url: `https://example.com/firma-${n}/oferta`,
    source_domain: "example.com",
    quote,
  };
}

const firms: Record<ContractorKind, Firm[]> = {
  pond: [
    exampleFirm(
      1,
      "Skalbmierz",
      2.1,
      ["kopanie stawów", "roboty ziemne"],
      "Przykład: wykonujemy kopanie stawów i zbiorników retencyjnych dla gospodarstw.",
    ),
    exampleFirm(
      2,
      "Kazimierza Wielka",
      8.5,
      ["roboty ziemne", "usługi koparką"],
      "Przykład: roboty ziemne koparką gąsienicową, wykopy pod stawy i oczka wodne.",
    ),
  ],
  weir: [
    exampleFirm(
      1,
      "Działoszyce",
      14.0,
      ["konserwacja rowów", "budowa zastawek"],
      "Przykład: konserwacja i odmulanie rowów melioracyjnych, budowa zastawek.",
    ),
  ],
  drainage: [
    exampleFirm(
      1,
      "Działoszyce",
      14.0,
      ["konserwacja rowów", "drenaże"],
      "Przykład: konserwacja i odmulanie rowów melioracyjnych, naprawa drenażu.",
    ),
  ],
  windbreak: [
    exampleFirm(
      1,
      "Pacanów",
      46.2,
      ["szkółka drzew i krzewów", "sadzonki"],
      "Przykład: szkółka drzew i krzewów liściastych, sadzonki do zadrzewień śródpolnych.",
    ),
  ],
};

export function mockContractors(kind: ContractorKind): NearbyContractors {
  const ditches = kind === "weir" || kind === "drainage";
  return {
    status: "ok",
    kind,
    service: services[kind],
    commune: "Skalbmierz",
    county: "kazimierski",
    voivodeship: "świętokrzyskie",
    advisors: ditches ? [odr, water, spolka] : [odr, water],
    firms: firms[kind],
    checked_at: "2026-11-20T09:30:00+01:00",
    note: "Dane przykładowe – w trybie demonstracyjnym nie łączymy się z wyszukiwarką.",
    disclaimer:
      "Lista do porównania, nie rekomendacja. Poproś 2–3 firmy o wycenę.",
  };
}

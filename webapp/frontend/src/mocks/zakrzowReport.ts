/**
 * Demo report for parcel 260305_5.0022.271/2 (Zakrzów, gm. Skalbmierz).
 *
 * Terrain results (flow paths, depressions, pond basins, weirs, windbreak, BDOT10k context)
 * come from a real terrain run stored in `data/terrain/260305_5.0022.271_2.*`.
 * The 10-season water history and soil description are illustrative values for the
 * dev-only mock mode (`?mock=1`) and unit tests; the live report comes from the API.
 */
import type {
  Crop,
  FeatureCollection,
  MapLayer,
  ParcelReport,
  ParcelSummary,
} from "../api/types";
import layerData from "./zakrzowLayers.json";

type LayerId = keyof typeof layerData;

const geo = layerData as unknown as Record<LayerId, FeatureCollection>;

export const mockCrops: Crop[] = [
  { code: "winter_wheat", label: "Pszenica ozima" },
  { code: "winter_rapeseed", label: "Rzepak ozimy" },
  { code: "spring_barley", label: "Jęczmień jary" },
  { code: "maize", label: "Kukurydza" },
  { code: "potato", label: "Ziemniaki" },
  { code: "sugar_beet", label: "Burak cukrowy" },
  { code: "grassland", label: "Łąka lub pastwisko" },
];

export const zakrzowParcel: ParcelSummary = {
  id: "260305_5.0022.271/2",
  number: "271/2",
  precinct: "Zakrzów",
  commune: "Skalbmierz",
  county: "kazimierski",
  voivodeship: "świętokrzyskie",
  area_ha: 0.992,
  geometry: {
    type: "Polygon",
    coordinates: [
      [
        [20.386368, 50.299939],
        [20.386861, 50.300054],
        [20.387636, 50.300306],
        [20.38803, 50.299387],
        [20.386725, 50.29908],
        [20.386368, 50.299939],
      ],
    ],
  },
  centroid: [20.387196, 50.29969],
};

function layer(id: LayerId, meta: Omit<MapLayer, "id" | "data">): MapLayer {
  return { id, ...meta, data: geo[id] };
}

const neighbour = (id: string): FeatureCollection["features"][number] => {
  const feature = geo.neighbours.features.find((f) => f.properties?.id === id);
  if (!feature) throw new Error(`Brak działki ${id} w danych przykładowych.`);
  return feature;
};

export const zakrzowReport: ParcelReport = {
  terrain_mode: "native",
  parcel: zakrzowParcel,
  analysis_date: "2026-06-15",
  crop: "winter_wheat",
  generated_at: "2026-06-15T10:24:08Z",
  headline:
    "Na Twoje pole spływa woda z 22 ha wyżej położonych gruntów – najwięcej zyskasz, zatrzymując ją w zbiorniku u sąsiada (P1), 125 m od Twojej granicy.",
  findings: [
    {
      id: "inflow",
      tone: "warning",
      title: "Przez pole przepływa woda z sąsiednich gruntów",
      text: "Działka leży w dolnej części stoku. Po ulewie spływa przez nią woda z ok. 22 ha pól powyżej, zabierając glebę i nawozy.",
      why: {
        summary:
          "Z numerycznego modelu terenu wyznaczyliśmy, skąd i dokąd płynie woda po deszczu. Powyżej działki zbiera się ją z obszaru ponad 20 razy większego niż samo pole.",
        facts: [
          { label: "Obszar, z którego woda spływa na pole", value: "22,0 ha" },
          { label: "Powierzchnia działki", value: "0,99 ha" },
          { label: "Średni spadek terenu", value: "5,0°" },
          { label: "Wysokość terenu", value: "241,9–254,2 m n.p.m." },
          { label: "Odpływ po ulewie 50 mm", value: "11,9 mm" },
        ],
        method:
          "Model spływu D8 na NMT 1 m po wypełnieniu zagłębień; rowy i cieki z BDOT10k wypalone w modelu. Odpływ metodą SCS-CN (CN 78).",
        source_ids: ["nmt", "bdot10k", "uldk"],
      },
      layer_ids: ["flow-main"],
    },
    {
      id: "best-pond",
      tone: "good",
      title: "Jest dobre miejsce na zbiornik – u sąsiada",
      text: "Najlepsze miejsce na mały zbiornik (P1) leży na działce 174/1, 125 m od Twojej granicy. Zatrzyma ok. 520 m³ wody, czyli całą wodę z ulewy 35 mm z jego zlewni.",
      why: {
        summary:
          "Szukaliśmy zagłębień w promieniu 150 m, do których spływa dużo wody, z dala od dróg, budynków, lasu i cieków.",
        facts: [
          { label: "Zlewnia zbiornika P1", value: "8,8 ha" },
          { label: "Dopływ po ulewie 35 mm", value: "408 m³" },
          { label: "Pojemność przy grobli 1,5 m", value: "520 m³" },
          { label: "Powierzchnia zalewu", value: "789 m²" },
          { label: "Odległość od Twojej działki", value: "125 m" },
        ],
        method:
          "Kandydaci wyznaczeni z akumulacji przepływu, objętość niecki liczona z NMT dla grobli 1, 1,5 i 2 m. Strefy wykluczone z BDOT10k z buforami.",
        source_ids: ["nmt", "bdot10k", "uldk"],
      },
      layer_ids: ["pond-basins", "neighbours"],
    },
    {
      id: "drought",
      tone: "alert",
      title: "W 6 z 10 ostatnich sezonów pszenicy brakowało wody",
      text: "Najgorzej było w latach 2018 i 2023. Gleba dobrze trzyma wodę, ale ze stoku duża część opadu po prostu spływa.",
      why: {
        summary:
          "Porównaliśmy opady z zapotrzebowaniem pszenicy na wodę w kolejnych sezonach, uwzględniając zapas wody w glebie.",
        facts: [
          { label: "Sezony suche lub bardzo suche", value: "6 z 10" },
          { label: "Największy niedobór (2018)", value: "112 mm" },
          { label: "Średni niedobór", value: "62 mm" },
        ],
        method:
          "Dzienny bilans wodny gleby (FAO-56): ET0 Penmana-Monteitha, współczynniki uprawowe Kc, pojemność wodna gleby z mapy glebowo-rolniczej.",
        source_ids: ["meteo", "era5", "soil"],
      },
      layer_ids: [],
    },
    {
      id: "standing-water",
      tone: "info",
      title: "Woda prawie nie stoi na polu",
      text: "Zastoiska po deszczu zajmują ok. 1% działki i mieszczą tylko ok. 5 m³ wody – to nie jest problem.",
      why: {
        summary:
          "Szukaliśmy na działce zamkniętych zagłębień terenu, w których po deszczu zbiera się woda.",
        facts: [
          { label: "Powierzchnia zagłębień", value: "98 m²" },
          { label: "Objętość wody", value: "5 m³" },
          { label: "Największa głębokość", value: "0,14 m" },
        ],
        method: "Różnica między NMT po wypełnieniu zagłębień a NMT pierwotnym.",
        source_ids: ["nmt"],
      },
      layer_ids: ["depressions"],
    },
    {
      id: "wind",
      tone: "info",
      title: "Pole wysusza wiatr z zachodu",
      text: "W okresie wegetacji najsilniej wieje z zachodu i południowego zachodu. Pas drzew na zachodniej granicy osłoni ok. 150 m pola.",
      why: {
        summary:
          "Policzyliśmy, z których kierunków wiatr wieje najczęściej i najmocniej od kwietnia do lipca.",
        facts: [
          { label: "Kierunek najsilniejszego wiatru", value: "zachodni (WSW)" },
          { label: "Średnia prędkość wiatru IV–VII", value: "2,8 m/s" },
          { label: "Stacje", value: "Kraków-Balice, Kielce-Suków" },
        ],
        method:
          "Róża wiatrów z danych godzinowych 2023–2025, ważona sześcianem prędkości (siła wysuszania).",
        source_ids: ["meteo"],
      },
      layer_ids: ["windbreak", "shelter"],
    },
  ],
  water: {
    status: "available",
    crop: "winter_wheat",
    summary:
      "W 6 z ostatnich 10 sezonów pszenicy ozimej brakowało wody. Najgorsze były lata 2018 i 2023.",
    seasons: [
      {
        year: 2017,
        partial: false,
        rain_mm: 312,
        et0_mm: 455,
        balance_mm: -143,
        crop_deficit_mm: 38,
        stress_days: 9,
        rating: "normal",
      },
      {
        year: 2018,
        partial: false,
        rain_mm: 228,
        et0_mm: 520,
        balance_mm: -292,
        crop_deficit_mm: 112,
        stress_days: 31,
        rating: "very_dry",
      },
      {
        year: 2019,
        partial: false,
        rain_mm: 265,
        et0_mm: 498,
        balance_mm: -233,
        crop_deficit_mm: 84,
        stress_days: 22,
        rating: "dry",
      },
      {
        year: 2020,
        partial: false,
        rain_mm: 284,
        et0_mm: 476,
        balance_mm: -192,
        crop_deficit_mm: 71,
        stress_days: 19,
        rating: "dry",
      },
      {
        year: 2021,
        partial: false,
        rain_mm: 356,
        et0_mm: 440,
        balance_mm: -84,
        crop_deficit_mm: 18,
        stress_days: 4,
        rating: "wet",
      },
      {
        year: 2022,
        partial: false,
        rain_mm: 247,
        et0_mm: 505,
        balance_mm: -258,
        crop_deficit_mm: 96,
        stress_days: 27,
        rating: "dry",
      },
      {
        year: 2023,
        partial: false,
        rain_mm: 238,
        et0_mm: 512,
        balance_mm: -274,
        crop_deficit_mm: 104,
        stress_days: 29,
        rating: "very_dry",
      },
      {
        year: 2024,
        partial: false,
        rain_mm: 289,
        et0_mm: 486,
        balance_mm: -197,
        crop_deficit_mm: 66,
        stress_days: 17,
        rating: "dry",
      },
      {
        year: 2025,
        partial: false,
        rain_mm: 330,
        et0_mm: 462,
        balance_mm: -132,
        crop_deficit_mm: 34,
        stress_days: 8,
        rating: "normal",
      },
      {
        year: 2026,
        partial: true,
        rain_mm: 182,
        et0_mm: 340,
        balance_mm: -158,
        crop_deficit_mm: 41,
        stress_days: 11,
        rating: "normal",
      },
    ],
    dry_seasons: 6,
    soil: {
      complex_code: "2",
      complex_name: "pszenny dobry",
      soil_type: "gleba brunatna na lessie",
      water_capacity: "high",
      awc_mm: 190,
      plain:
        "Gleba lessowa, która dobrze trzyma wodę – ale na stoku łatwo ją zmywa ulewa.",
    },
    stations: ["Kielce-Suków", "Kraków-Balice"],
    why: {
      summary:
        "Dla każdego sezonu od siewu do zbioru porównaliśmy opady z tym, ile wody pszenica potrzebowała, i policzyliśmy dni, w których brakowało jej wody w glebie.",
      facts: [
        { label: "Średnie opady w sezonie", value: "273 mm" },
        { label: "Średnie parowanie (ET0)", value: "469 mm" },
        { label: "Zapas wody w glebie", value: "190 mm" },
        { label: "Dni ze stresem wodnym (średnio)", value: "18" },
      ],
      method:
        "Dzienny bilans wodny gleby (FAO-56), sezon pszenicy ozimej od października do lipca. Sezon 2026 liczony do daty analizy.",
      source_ids: ["meteo", "era5", "soil"],
    },
  },
  actions: [
    {
      id: "P1",
      kind: "pond",
      priority: 1,
      title: "Mały zbiornik na działce sąsiada",
      where: "na działce 174/1, 125 m na zachód od Twojej granicy",
      benefit:
        "zatrzyma ok. 520 m³ wody po ulewie, zanim spłynie przez Twoje pole",
      effort: "high",
      permits: ["Zgoda właściciela działki", "Zgłoszenie wodnoprawne"],
      location: { type: "Point", coordinates: [20.384616, 50.299852] },
      in_own_parcel: false,
      on_parcel_id: "260305_5.0022.174/1",
      partner_ids: ["owner-174-1", "road-manager"],
      why: {
        summary:
          "To zagłębienie zbiera wodę z 8,8 ha. Przy grobli 1,5 m niecka mieści więcej, niż dopływa po typowej ulewie 35 mm.",
        facts: [
          { label: "Zlewnia", value: "8,8 ha" },
          {
            label: "Dopływ po deszczu 20 / 35 / 50 mm",
            value: "37 / 408 / 1045 m³",
          },
          {
            label: "Pojemność (grobla 1 / 1,5 / 2 m)",
            value: "201 / 520 / 1008 m³",
          },
          { label: "Spadek terenu", value: "5,3°" },
          { label: "W pobliżu", value: "droga, zabudowa" },
        ],
        method:
          "Objętość niecki z NMT 1 m dla zadanej wysokości grobli; dopływ metodą SCS-CN (CN 78).",
        source_ids: ["nmt", "bdot10k", "uldk"],
      },
      layer_ids: ["pond-basins", "flow-main"],
    },
    {
      id: "U",
      kind: "soil",
      priority: 2,
      title: "Uprawa w poprzek stoku i międzyplon",
      where: "na całej Twojej działce",
      benefit: "mniej spływu i erozji, więcej wody wsiąka w glebę",
      effort: "low",
      permits: [],
      location: { type: "Point", coordinates: [20.387196, 50.29969] },
      in_own_parcel: true,
      on_parcel_id: "260305_5.0022.271/2",
      partner_ids: [],
      why: {
        summary:
          "Stok o spadku 5° i duży dopływ z góry sprzyjają erozji. Bruzdy w poprzek stoku i okrywa roślinna zimą spowalniają wodę.",
        facts: [
          { label: "Średni spadek", value: "5,0°" },
          { label: "Kierunek spadku", value: "na wschód" },
        ],
        method: "Zalecenie agrotechniczne na podstawie spadków z NMT.",
        source_ids: ["nmt"],
      },
      layer_ids: ["flow-main"],
    },
    {
      id: "W",
      kind: "windbreak",
      priority: 3,
      title: "Pas drzew i krzewów od zachodu",
      where: "wzdłuż zachodniej granicy Twojej działki",
      benefit: "osłoni pole przed wysuszającym wiatrem na ok. 150 m",
      effort: "medium",
      permits: [],
      location: {
        type: "LineString",
        coordinates: [
          [20.386781, 50.298865],
          [20.386035, 50.300083],
        ],
      },
      in_own_parcel: true,
      on_parcel_id: "260305_5.0022.271/2",
      partner_ids: [],
      why: {
        summary:
          "Najsilniejszy wiatr w okresie wegetacji wieje z zachodu. Pas zadrzewień chroni przed nim teren do ok. 10–15 wysokości drzew.",
        facts: [
          { label: "Kierunek wiatru", value: "247° (WSW)" },
          { label: "Długość pasa", value: "150 m" },
        ],
        method: "Róża wiatrów IV–VII ważona siłą wysuszania.",
        source_ids: ["meteo"],
      },
      layer_ids: ["windbreak", "shelter"],
    },
    {
      id: "P2",
      kind: "pond",
      priority: 4,
      title: "Zbiornik przy strumieniu",
      where: "na działce 220/2, 67 m na wschód od Twojej granicy",
      benefit: "zatrzyma ok. 210 m³ wody po ulewie 35 mm",
      effort: "high",
      permits: ["Zgoda właściciela działki", "Pozwolenie wodnoprawne"],
      location: { type: "Point", coordinates: [20.388971, 50.299386] },
      in_own_parcel: false,
      on_parcel_id: "260305_5.0022.220/2",
      partner_ids: ["owner-220-2", "water-authority"],
      why: {
        summary:
          "Niecka jest duża, ale zlewnia mniejsza niż przy P1, więc zbiornik rzadko się zapełni.",
        facts: [
          { label: "Zlewnia", value: "4,5 ha" },
          { label: "Dopływ po deszczu 35 mm", value: "210 m³" },
          { label: "Pojemność (grobla 1,5 m)", value: "830 m³" },
          { label: "W pobliżu", value: "las, strumień" },
        ],
        method: "Jak dla P1.",
        source_ids: ["nmt", "bdot10k"],
      },
      layer_ids: ["pond-basins"],
    },
    {
      id: "P3",
      kind: "pond",
      priority: 5,
      title: "Oczko wodne na działce 173",
      where: "na działce 173, 98 m na północny zachód",
      benefit: "zatrzyma ok. 50 m³ wody – mało, ale tanio",
      effort: "low",
      permits: ["Zgoda właściciela działki"],
      location: { type: "Point", coordinates: [20.385107, 50.300296] },
      in_own_parcel: false,
      on_parcel_id: "260305_5.0022.173",
      partner_ids: ["owner-173"],
      why: {
        summary: "Mała niecka, która przepełnia się już przy słabym deszczu.",
        facts: [
          { label: "Zlewnia", value: "2,5 ha" },
          { label: "Pojemność (grobla 1,5 m)", value: "48 m³" },
        ],
        method: "Jak dla P1.",
        source_ids: ["nmt"],
      },
      layer_ids: ["pond-basins"],
    },
    {
      id: "Z1",
      kind: "weir",
      priority: 6,
      title: "Zastawka na strumieniu",
      where: "na strumieniu 90 m na południowy zachód",
      benefit: "zatrzyma tylko ok. 14 m³ – strumień ma za duży spadek",
      effort: "medium",
      permits: ["Pozwolenie wodnoprawne"],
      location: { type: "Point", coordinates: [20.385136, 50.298917] },
      in_own_parcel: false,
      on_parcel_id: null,
      partner_ids: ["water-authority"],
      why: {
        summary:
          "Piętrzenie o 0,6 m cofa wodę tylko na 31 m, bo dno strumienia szybko opada.",
        facts: [
          { label: "Zlewnia powyżej", value: "19,5 ha" },
          { label: "Spadek dna", value: "1,96%" },
          { label: "Zasięg cofki", value: "31 m" },
        ],
        method: "Objętość klina cofki przy piętrzeniu 0,6 m.",
        source_ids: ["nmt", "bdot10k"],
      },
      layer_ids: ["stream"],
    },
  ],
  partners: [
    {
      id: "owner-174-1",
      kind: "neighbour",
      name: "Właściciel działki 174/1",
      parcel_id: "260305_5.0022.174/1",
      reason:
        "Na jego działce jest najlepsze miejsce na zbiornik. Woda zatrzymana u niego przestanie płynąć przez Twoje pole, a on zyska zapas wody.",
      action_ids: ["P1"],
      geometry: neighbour("260305_5.0022.174/1").geometry,
    },
    {
      id: "owner-220-2",
      kind: "neighbour",
      name: "Właściciel działki 220/2",
      parcel_id: "260305_5.0022.220/2",
      reason: "Druga możliwość zbiornika, przy strumieniu na jego gruncie.",
      action_ids: ["P2"],
      geometry: neighbour("260305_5.0022.220/2").geometry,
    },
    {
      id: "owner-173",
      kind: "neighbour",
      name: "Właściciel działki 173",
      parcel_id: "260305_5.0022.173",
      reason: "Na jego działce zmieści się małe oczko wodne.",
      action_ids: ["P3"],
      geometry: neighbour("260305_5.0022.173").geometry,
    },
    {
      id: "road-manager",
      kind: "road_manager",
      name: "Zarząd drogi gminnej (Gmina Skalbmierz)",
      parcel_id: null,
      reason:
        "Zbiornik P1 leży przy drodze gminnej – trzeba uzgodnić odstęp od drogi i odprowadzenie wody z rowu przydrożnego.",
      action_ids: ["P1"],
      geometry: {
        type: "LineString",
        coordinates: [
          [20.390235, 50.300062],
          [20.390339, 50.300069],
          [20.390444, 50.300088],
          [20.390636, 50.300137],
          [20.390666, 50.300147],
          [20.390773, 50.300182],
        ],
      },
    },
    {
      id: "water-authority",
      kind: "water_authority",
      name: "Wody Polskie – zarząd zlewni",
      parcel_id: null,
      reason:
        "Piętrzenie wody na strumieniu i zbiornik przy cieku wymagają pozwolenia wodnoprawnego.",
      action_ids: ["P2", "Z1"],
      geometry: null,
    },
    {
      id: "kowr",
      kind: "kowr",
      name: "KOWR – oddział terenowy",
      parcel_id: null,
      reason:
        "Doradzi w sprawie wsparcia małej retencji i sprawdzi, czy w okolicy są grunty Zasobu Własności Rolnej Skarbu Państwa.",
      action_ids: ["P1", "P2"],
      geometry: null,
    },
  ],
  risks: [
    {
      id: "inflow",
      kind: "inflow",
      level: "high",
      title: "Woda z pól powyżej",
      text: "Po ulewie przez pole płynie woda z 22 ha – głównie wzdłuż wschodniej granicy.",
      share_of_parcel_pct: 18,
      why: {
        summary:
          "Linie spływu z modelu terenu przechodzą przez działkę z zachodu na wschód.",
        facts: [
          { label: "Zlewnia powyżej działki", value: "22,0 ha" },
          { label: "Łączna zlewnia na wylocie", value: "23,0 ha" },
        ],
        method: "Akumulacja przepływu D8 na NMT 1 m.",
        source_ids: ["nmt"],
      },
      layer_ids: ["flow-main"],
    },
    {
      id: "erosion",
      kind: "erosion",
      level: "medium",
      title: "Zmywanie gleby na stoku",
      text: "Na linii spływu ulewa może wymywać glebę i tworzyć rozmycia.",
      share_of_parcel_pct: 12,
      why: {
        summary:
          "Erozja jest największa tam, gdzie łączy się duży spadek i skupiony spływ wody.",
        facts: [
          { label: "Średni spadek", value: "5,0°" },
          { label: "Odpływ po ulewie 50 mm", value: "11,9 mm" },
        ],
        method: "Indeks spadku i akumulacji przepływu z NMT.",
        source_ids: ["nmt"],
      },
      layer_ids: ["flow-main", "flow-minor"],
    },
    {
      id: "waterlogging",
      kind: "waterlogging",
      level: "low",
      title: "Zastoiska po deszczu",
      text: "Kilka małych zagłębień, w których woda stoi krótko po deszczu.",
      share_of_parcel_pct: 1,
      why: {
        summary: "Zamknięte zagłębienia terenu wyznaczone z NMT.",
        facts: [
          { label: "Powierzchnia", value: "98 m²" },
          { label: "Objętość", value: "5 m³" },
        ],
        method: "Wypełnianie zagłębień NMT.",
        source_ids: ["nmt"],
      },
      layer_ids: ["depressions"],
    },
    {
      id: "wind",
      kind: "wind",
      level: "medium",
      title: "Wysuszający wiatr",
      text: "Pole jest otwarte od zachodu, skąd w okresie wegetacji wieje najsilniej.",
      share_of_parcel_pct: null,
      why: {
        summary:
          "Brak zadrzewień od strony najsilniejszego wiatru w promieniu 150 m.",
        facts: [{ label: "Średnia prędkość wiatru IV–VII", value: "2,8 m/s" }],
        method: "Róża wiatrów i zadrzewienia z BDOT10k.",
        source_ids: ["meteo", "bdot10k"],
      },
      layer_ids: ["shelter"],
    },
    {
      id: "drought",
      kind: "drought",
      level: "high",
      title: "Susza w czasie wzrostu",
      text: "W 6 z 10 ostatnich sezonów pszenicy brakowało wody w maju i czerwcu.",
      share_of_parcel_pct: null,
      why: {
        summary: "Wynik bilansu wodnego gleby z 10 sezonów.",
        facts: [{ label: "Sezony suche", value: "6 z 10" }],
        method: "Dzienny bilans wodny gleby FAO-56.",
        source_ids: ["meteo", "era5", "soil"],
      },
      layer_ids: [],
    },
  ],
  layers: [
    layer("flow-main", {
      title: "Którędy spływa woda",
      description: "Główne drogi wody po ulewie",
      group: "water",
      visible: true,
      style: { kind: "line", color: "#1565c0", weight: 3.5 },
    }),
    layer("flow-minor", {
      title: "Drobne strużki",
      description: "Mniejsze ścieżki wody na stoku",
      group: "water",
      visible: false,
      style: { kind: "line", color: "#64b5f6", weight: 1.5 },
    }),
    layer("depressions", {
      title: "Gdzie stoi woda",
      description: "Zagłębienia, w których zbiera się woda po deszczu",
      group: "water",
      visible: true,
      style: { kind: "fill", color: "#00b8d4", fill_opacity: 0.6, weight: 0 },
    }),
    layer("stream", {
      title: "Strumień",
      description: "Ciek wodny w pobliżu działki",
      group: "water",
      visible: true,
      style: { kind: "line", color: "#01579b", weight: 3 },
    }),
    layer("surface-water", {
      title: "Oczka i stawy",
      description: "Istniejące wody powierzchniowe",
      group: "water",
      visible: false,
      style: { kind: "fill", color: "#1e88e5", fill_opacity: 0.6, weight: 1 },
    }),
    layer("pond-basins", {
      title: "Miejsca na zbiornik",
      description: "Zasięg wody przy grobli 1,5 m",
      group: "retention",
      visible: true,
      style: {
        kind: "fill",
        color: "#e0a800",
        fill_opacity: 0.45,
        weight: 1.5,
      },
    }),
    layer("neighbours", {
      title: "Działki sąsiadów",
      description: "Działki, na których jest miejsce na zbiornik",
      group: "retention",
      visible: true,
      style: {
        kind: "fill",
        color: "#ff9800",
        fill_opacity: 0.06,
        weight: 2,
        dash: "4 4",
      },
    }),
    layer("windbreak", {
      title: "Proponowany pas drzew",
      description: "Osłona przed wysuszającym wiatrem",
      group: "retention",
      visible: true,
      style: { kind: "line", color: "#2e7d32", weight: 7 },
    }),
    layer("shelter", {
      title: "Strefa osłonięta od wiatru",
      description: "Część pola, którą osłoni pas drzew",
      group: "risk",
      visible: false,
      style: { kind: "fill", color: "#43a047", fill_opacity: 0.18, weight: 0 },
    }),
    layer("exclusion", {
      title: "Tu nie zbudujesz zbiornika",
      description: "Drogi, budynki, las i woda z odstępem",
      group: "risk",
      visible: false,
      style: { kind: "fill", color: "#616161", fill_opacity: 0.3, weight: 0 },
    }),
    layer("search-area", {
      title: "Obszar poszukiwań",
      description: "150 m wokół Twojej działki",
      group: "context",
      visible: true,
      style: { kind: "line", color: "#e53935", weight: 1.5, dash: "6 6" },
    }),
    layer("roads", {
      title: "Drogi",
      description: "Drogi z bazy obiektów topograficznych",
      group: "context",
      visible: false,
      style: { kind: "line", color: "#424242", weight: 3 },
    }),
    layer("buildings", {
      title: "Budynki",
      description: "Budynki w pobliżu",
      group: "context",
      visible: false,
      style: { kind: "fill", color: "#c62828", fill_opacity: 0.6, weight: 1 },
    }),
    layer("forest", {
      title: "Las",
      description: "Lasy i zadrzewienia",
      group: "context",
      visible: false,
      style: { kind: "fill", color: "#2e7d32", fill_opacity: 0.35, weight: 0 },
    }),
  ],
  sources: [
    {
      id: "nmt",
      name: "Numeryczny model terenu 1 m (LiDAR)",
      provider: "GUGiK",
      url: "https://www.geoportal.gov.pl/pl/dane/numeryczny-model-terenu-nmt/",
      data_date: "2023-05-09",
      used_for:
        "ukształtowanie terenu, spływ wody, zagłębienia i niecki zbiorników",
    },
    {
      id: "bdot10k",
      name: "Baza Danych Obiektów Topograficznych BDOT10k",
      provider: "GUGiK",
      url: "https://www.geoportal.gov.pl/pl/dane/baza-danych-obiektow-topograficznych-bdot10k/",
      data_date: "2024-03-12",
      used_for: "drogi, budynki, lasy i cieki – gdzie nie można budować",
    },
    {
      id: "uldk",
      name: "Usługa Lokalizacji Działek Katastralnych (ULDK)",
      provider: "GUGiK",
      url: "https://uldk.gugik.gov.pl/",
      data_date: "2026-06-15",
      used_for: "granice Twojej działki i działek sąsiadów",
    },
    {
      id: "meteo",
      name: "Dane meteorologiczne ze stacji synoptycznych",
      provider: "IMGW-PIB",
      url: "https://danepubliczne.imgw.pl/",
      data_date: "2016-10-01 – 2026-06-15",
      used_for: "opady, temperatura i wiatr",
    },
    {
      id: "era5",
      name: "ERA5-Land",
      provider: "Copernicus / ECMWF",
      url: "https://cds.climate.copernicus.eu/",
      data_date: "2016-10-01 – 2026-06-10",
      used_for: "parowanie i wilgotność gleby",
    },
    {
      id: "soil",
      name: "Mapa glebowo-rolnicza 1:25 000",
      provider: "GUGiK / IUNG-PIB",
      url: "https://mapy.geoportal.gov.pl/",
      data_date: "opracowanie archiwalne",
      used_for: "rodzaj gleby i ile wody może zatrzymać",
    },
  ],
  limitations: [
    "Objętości zbiorników to szacunki do wstępnego wyboru miejsca, a nie projekt techniczny.",
    "Model terenu pochodzi z 2023 roku – nie widzi późniejszych zmian, np. nowych rowów.",
    "Dane pogodowe pochodzą ze stacji oddalonych o kilkadziesiąt kilometrów.",
    "Raport nie zastępuje uzgodnień z Wodami Polskimi ani projektu urządzeń wodnych.",
  ],
  compute_seconds: 14.3,
};

import type { ReactNode, SVGProps } from "react";

type IconProps = Omit<SVGProps<SVGSVGElement>, "children"> & { size?: number };

function Icon({
  size = 18,
  paths,
  ...props
}: IconProps & { paths: ReactNode }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
      {...props}
    >
      {paths}
    </svg>
  );
}

function icon(paths: ReactNode) {
  return (props: IconProps) => <Icon paths={paths} {...props} />;
}

export const SearchIcon = icon(
  <>
    <circle cx="11" cy="11" r="6.5" />
    <path d="m20 20-4.2-4.2" />
  </>,
);
export const CloseIcon = icon(<path d="M6 6l12 12M18 6 6 18" />);
export const ChevronIcon = icon(<path d="m9 6 6 6-6 6" />);
export const BackIcon = icon(<path d="m15 6-6 6 6 6" />);
export const OverviewMapIcon = icon(
  <path d="m2 5 7-3 6 3 7-3v17l-7 3-6-3-7 3V5Zm7-3v17m6-14v17" />,
);
export const LayersIcon = icon(
  <>
    <path d="m12 3 9 5-9 5-9-5 9-5Z" />
    <path d="m3 13 9 5 9-5" />
  </>,
);
export const PlusIcon = icon(<path d="M12 5v14M5 12h14" />);
export const MinusIcon = icon(<path d="M5 12h14" />);
export const LocationIcon = icon(<path d="M20 4 4 11l7 2 2 7 7-16Z" />);
export const CheckIcon = icon(<path d="m5 12.5 4.5 4.5L19 7.5" />);
export const ExclamationIcon = icon(
  <>
    <path d="M12 6v8" />
    <path d="M12 18h.01" strokeWidth={2.6} />
  </>,
);
export const InfoIcon = icon(
  <>
    <path d="M12 11v7" />
    <path d="M12 6.5h.01" strokeWidth={2.6} />
  </>,
);
export const PrintIcon = icon(
  <>
    <path d="M7 9V3.5h10V9" />
    <rect x="3.5" y="9" width="17" height="8" rx="2" />
    <path d="M7 14h10v6.5H7z" />
  </>,
);
export const MapPinIcon = icon(
  <>
    <path d="M12 21s-6.5-5.6-6.5-11a6.5 6.5 0 0 1 13 0c0 5.4-6.5 11-6.5 11Z" />
    <circle cx="12" cy="10" r="2.3" />
  </>,
);
export const DropIcon = icon(
  <path d="M12 3.5s6 6.6 6 11a6 6 0 0 1-12 0c0-4.4 6-11 6-11Z" />,
);
export const PersonIcon = icon(
  <>
    <circle cx="12" cy="8" r="3.5" />
    <path d="M5 20c.8-3.6 3.6-5.5 7-5.5s6.2 1.9 7 5.5" />
  </>,
);
export const RoadIcon = icon(
  <path d="M8 3 5 21M16 3l3 18M12 4v2.5M12 10.5v3M12 17.5V20" />,
);
export const TreeIcon = icon(
  <>
    <path d="M12 3 6.5 11h3L6 16h12l-3.5-5h3L12 3Z" />
    <path d="M12 16v5" />
  </>,
);
export const TrainIcon = icon(
  <>
    <rect x="6" y="3.5" width="12" height="13" rx="3" />
    <path d="M6 10.5h12M9 20l-1.5 1.5M15 20l1.5 1.5M9.5 13.5h.01M14.5 13.5h.01" />
  </>,
);
export const BuildingIcon = icon(
  <path d="M3.5 20.5h17M5 20.5v-10M19 20.5v-10M9.5 20.5v-10M14.5 20.5v-10M3.5 10.5 12 4l8.5 6.5Z" />,
);
export const LeafIcon = icon(
  <>
    <path d="M5 19c0-8 5-13 15-14-1 10-6 15-14 15" />
    <path d="M5 19 13 11" />
  </>,
);
export const WindIcon = icon(
  <path d="M3 9h11a3 3 0 1 0-3-3M3 15h15a3 3 0 1 1-3 3M3 12h7" />,
);
export const SunIcon = icon(
  <>
    <circle cx="12" cy="12" r="4" />
    <path d="M12 2.5v2M12 19.5v2M2.5 12h2M19.5 12h2M5.3 5.3l1.4 1.4M17.3 17.3l1.4 1.4M5.3 18.7l1.4-1.4M17.3 6.7l1.4-1.4" />
  </>,
);
export const WaveIcon = icon(
  <path d="M3 9c2.2 0 2.2-2 4.5-2S9.8 9 12 9s2.2-2 4.5-2S18.8 9 21 9M3 15c2.2 0 2.2-2 4.5-2s2.3 2 4.5 2 2.2-2 4.5-2 2.3 2 4.5 2" />,
);
export const MountainIcon = icon(<path d="m2.5 19.5 6-10 4 6 3-4 6 8Z" />);
export const RetryIcon = icon(
  <>
    <path d="M4.5 12a7.5 7.5 0 1 0 2.2-5.3" />
    <path d="M4.5 4.5v4h4" />
  </>,
);

import type { ReactNode } from "react";
import type { Partner, Risk, Tone } from "../api/types";
import {
  BuildingIcon,
  CheckIcon,
  DropIcon,
  ExclamationIcon,
  InfoIcon,
  MountainIcon,
  PersonIcon,
  RoadIcon,
  SunIcon,
  TrainIcon,
  TreeIcon,
  WaveIcon,
  WindIcon,
} from "../ui/icons";

export const partnerIcons: Record<Partner["kind"], ReactNode> = {
  neighbour: <PersonIcon />,
  road_manager: <RoadIcon />,
  forest: <TreeIcon />,
  railway: <TrainIcon />,
  water_authority: <WaveIcon />,
  kowr: <BuildingIcon />,
};

export const riskIcons: Record<Risk["kind"], ReactNode> = {
  erosion: <MountainIcon />,
  waterlogging: <DropIcon />,
  drying: <SunIcon />,
  wind: <WindIcon />,
  inflow: <WaveIcon />,
  drought: <SunIcon />,
};

export const toneIcons: Record<Tone, ReactNode> = {
  good: <CheckIcon size={16} strokeWidth={2.4} />,
  info: <InfoIcon size={16} strokeWidth={2.4} />,
  warning: <ExclamationIcon size={16} strokeWidth={2.4} />,
  alert: <ExclamationIcon size={16} strokeWidth={2.4} />,
};

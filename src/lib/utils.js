import { clsx } from "clsx";
import { twMerge } from "tailwind-merge";

/** shadcn/ui class-name helper: conditional classes + Tailwind conflict merge. */
export function cn(...inputs) {
  return twMerge(clsx(inputs));
}

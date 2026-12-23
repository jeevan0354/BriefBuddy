import * as React from "react";
import { cva } from "class-variance-authority";

import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex shrink-0 items-center rounded-full border px-2.5 py-[3px] text-[0.72rem] font-extrabold uppercase tracking-[0.08em] transition-colors focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2",
  {
    variants: {
      variant: {
        default: "border-transparent bg-primary text-primary-foreground",
        secondary: "border-transparent bg-secondary text-secondary-foreground",
        destructive:
          "border-transparent bg-destructive text-destructive-foreground",
        outline: "border-white/20 text-foreground",
        // BriefBuddy requirement states
        confirmed: "border-confirmed/45 text-confirmed",
        unclear: "border-unclear/45 text-unclear",
        missing: "border-missing/45 text-missing",
        assumed: "border-assumed/45 text-assumed",
        out_of_scope: "border-outofscope/45 text-outofscope",
        approved: "border-approved/45 text-approved",
        contradictory: "border-contradictory/50 text-contradictory",
        suggested: "border-suggested/50 text-suggested",
        rejected: "border-white/20 text-faint",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
);

function Badge({ className, variant, ...props }) {
  return (
    <span className={cn(badgeVariants({ variant }), className)} {...props} />
  );
}

export { Badge, badgeVariants };

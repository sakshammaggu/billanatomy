"use client";

import { useState } from "react";
import { Star } from "lucide-react";

import { cn } from "@/lib/utils";

interface StarRatingProps {
  value: number | null | undefined;
  onChange?: (rating: number | null) => void;
  size?: "sm" | "md";
  readonly?: boolean;
  className?: string;
}

export function StarRating({
  value,
  onChange,
  size = "sm",
  readonly = false,
  className,
}: StarRatingProps) {
  const [hovered, setHovered] = useState<number | null>(null);
  const effectiveValue = hovered ?? value ?? 0;
  const iconSize = size === "md" ? "h-5 w-5" : "h-3.5 w-3.5";

  if (readonly) {
    if (!value) {
      return null;
    }
    return (
      <div
        className={cn("inline-flex items-center gap-0.5", className)}
        aria-label={`Rated ${value} out of 5 stars`}
      >
        {[1, 2, 3, 4, 5].map((star) => (
          <Star
            key={star}
            className={cn(
              iconSize,
              star <= value
                ? "fill-amber-400 text-amber-400"
                : "fill-transparent text-muted-foreground/35"
            )}
          />
        ))}
      </div>
    );
  }

  return (
    <div
      className={cn("inline-flex items-center gap-1", className)}
      role="radiogroup"
      aria-label="Order rating"
      onMouseLeave={() => setHovered(null)}
    >
      {[1, 2, 3, 4, 5].map((star) => {
        const filled = star <= effectiveValue;
        const isSelected = value === star;
        return (
          <button
            key={star}
            type="button"
            role="radio"
            aria-checked={isSelected}
            aria-label={`Rate ${star} star${star > 1 ? "s" : ""}`}
            onMouseEnter={() => setHovered(star)}
            onClick={() => onChange?.(isSelected ? null : star)}
            className="rounded-sm p-0.5 transition-transform hover:scale-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <Star
              className={cn(
                iconSize,
                filled
                  ? "fill-amber-400 text-amber-400"
                  : "fill-transparent text-muted-foreground/45"
              )}
            />
          </button>
        );
      })}
    </div>
  );
}

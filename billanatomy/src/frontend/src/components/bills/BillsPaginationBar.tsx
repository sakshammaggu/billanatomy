"use client";

import { ChevronLeft, ChevronRight } from "lucide-react";

import { Button } from "@/components/ui/button";
import { formatINR } from "@/lib/utils";
import type { BillSummary } from "@/types";

const PAGE_SIZE_OPTIONS = [5, 10, 20] as const;

interface BillsPaginationBarProps {
  items: BillSummary[];
  total: number;
  page: number;
  pageSize: number;
  hasMore: boolean;
  onPageChange: (nextPage: number) => void;
  onPageSizeChange: (nextSize: number) => void;
}

export function BillsPaginationBar({
  items,
  total,
  page,
  pageSize,
  hasMore,
  onPageChange,
  onPageSizeChange,
}: BillsPaginationBarProps) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const startIdx = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const endIdx = Math.min(total, startIdx + items.length - 1);
  const pageTotalAmount = items.reduce((acc, b) => acc + b.total_paid, 0);

  return (
    <div className="flex flex-col gap-2.5 border-t border-border/70 pt-3 text-xs text-muted-foreground sm:flex-row sm:items-center sm:justify-between">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span>
          Showing {startIdx}–{endIdx} of {total} orders
        </span>
        <span className="text-muted-foreground/40">·</span>
        <span>
          Page total:{" "}
          <strong className="font-semibold tabular-nums text-foreground">
            {formatINR(pageTotalAmount, { showDecimals: true })}
          </strong>
        </span>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div className="flex items-center gap-1">
          <span className="mr-0.5 text-[11px]">Show</span>
          {PAGE_SIZE_OPTIONS.map((sizeOpt) => (
            <Button
              key={sizeOpt}
              type="button"
              size="xs"
              variant={pageSize === sizeOpt ? "secondary" : "ghost"}
              onClick={() => onPageSizeChange(sizeOpt)}
              className="h-6 px-2 text-[11px]"
            >
              {sizeOpt}
            </Button>
          ))}
        </div>

        <div className="flex items-center gap-1">
          <Button
            type="button"
            variant="outline"
            size="xs"
            disabled={page <= 1}
            onClick={() => onPageChange(Math.max(1, page - 1))}
            aria-label="Previous page"
            className="h-7 gap-1 px-2"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
            <span>Prev</span>
          </Button>
          <span className="px-1.5 text-[11px] font-medium tabular-nums text-foreground">
            Page {page} of {totalPages}
          </span>
          <Button
            type="button"
            variant="outline"
            size="xs"
            disabled={!hasMore && page >= totalPages}
            onClick={() => onPageChange(Math.min(totalPages, page + 1))}
            aria-label="Next page"
            className="h-7 gap-1 px-2"
          >
            <span>Next</span>
            <ChevronRight className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>
    </div>
  );
}

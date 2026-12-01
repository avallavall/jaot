"use client";

import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";

import { ariaSort, type RunSort, type RunSortBy } from "@/lib/run-list";
import { cn } from "@/lib/utils";

interface SortableHeaderProps {
  column: RunSortBy;
  label: string;
  sort: RunSort;
  onSort: (column: RunSortBy) => void;
  align?: "left" | "right";
  className?: string;
}

/**
 * A column header that sorts a list of runs by its column.
 *
 * The header says which way the list is sorted, in the icon and in `aria-sort`.
 */
export function SortableHeader({
  column,
  label,
  sort,
  onSort,
  align = "left",
  className,
}: SortableHeaderProps) {
  const direction = ariaSort(sort, column);
  const Icon = direction === "none" ? ArrowUpDown : direction === "ascending" ? ArrowUp : ArrowDown;

  return (
    <th aria-sort={direction} className={cn(align === "right" ? "text-right" : "text-left", className)}>
      <button
        type="button"
        onClick={() => onSort(column)}
        data-testid={`sort-${column}`}
        className={cn(
          "inline-flex items-center gap-1 hover:text-foreground",
          direction !== "none" && "text-foreground",
        )}
      >
        {label}
        <Icon
          className={cn("h-3.5 w-3.5", direction === "none" && "opacity-40")}
          aria-hidden="true"
        />
      </button>
    </th>
  );
}

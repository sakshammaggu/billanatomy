# BillAnatomy — Component Library

> Reusable UI component specifications.

---

## Base (Shadcn/ui)
`Button`, `Card`, `Badge`, `Dialog`, `Sheet`, `DropdownMenu`, `Separator`, `Skeleton`, `Tooltip`, `Input`, `Textarea`

---

## Custom Components

### KPICard
```
┌──────────────────────┐
│ Label (muted, 13px)  │
│ ₹41,820 (bold, 32px) │
│ ↑12% (optional trend)│
└──────────────────────┘
```
Props: `label`, `value`, `trend?`, `trendDirection?`, `icon?`, `onClick?`

### BillCard
```
┌───────────────────────────────────────────────┐
│ 🍕 Zomato · Biryani Blues          ₹696 Full │
│ Oct 28, 9:42 PM · 3 items       ★★★★☆        │
└───────────────────────────────────────────────┘
```

### OrderDetailDrawer (Sheet)
Slide-out from right. Sections: Items → Charges → Discounts → Total → Source → Review.

### SpendByVerticalBar
Horizontal stacked bar. Uses vertical colors from color system.

### InsightCard
Icon + title + value + "View N orders →" link.

### DetailLevelBadge
- `Full` — Green · `Totals only` — Amber · `Needs check` — Red

### SyncButton
Three states: idle → syncing → done with timestamp.

### FilterChip
`[✕ Zomato] [✕ Oct 2024]` — Removable tags.

### StarRating
Interactive 1-5 stars. Props: `value`, `onChange`, `size`, `readonly`

### EmptyState
Illustration + title + description + CTA button.

---

## Page Layout Pattern
```tsx
<div className="space-y-6 p-6">
  <PageHeader title="Food" subtitle="Zomato, Swiggy" />
  <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
    <KPICard /><KPICard /><KPICard /><KPICard />
  </div>
  <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
    <Card>Chart</Card><Card>Detail</Card>
  </div>
  <Card>Order List</Card>
</div>
```

## Data Fetching Pattern
```tsx
const { data, isLoading, error } = useSWR(`/api/bills/stats/food?${params}`, fetcher);
if (isLoading) return <PageSkeleton />;
if (error) return <ErrorState />;
if (!data?.bills?.length) return <EmptyState />;
return <FoodDashboard data={data} />;
```

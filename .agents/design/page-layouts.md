# BillAnatomy — Page Layouts

> Responsive layout specifications.

---

## App Shell
```
┌──────────┬────────────────────────────────────────────┐
│ Sidebar  │ Header (64px, sticky)                      │
│ 240px    ├────────────────────────────────────────────┤
│          │ Main Content (max 1280px, p-6, mx-auto)    │
│          │                                            │
└──────────┴────────────────────────────────────────────┘
```

## Responsive Breakpoints
| Breakpoint | Width | Sidebar | KPI Grid | Charts |
|------------|-------|---------|----------|--------|
| Desktop | ≥1280px | Full 240px | 4-col | 2-col |
| Large tablet | 1024-1279px | Full 240px | 4-col | 2-col |
| Tablet | 768-1023px | Collapsed 64px | 2-col | 1-col |
| Mobile | <768px | Hidden (hamburger) | 2-col | 1-col |

## Sidebar
- Full: Logo, nav items with icons+labels, dividers, live Gmail/sync status + System Status link (`/status`)
- Subsections (active multi-service verticals): Expandable sub-list under active vertical (`All`, `<Active Service>`, `<Upcoming Service> [Soon]` disabled) with subtle left border (`ml-5 pl-2.5 border-l`)
- Collapsed: Icons only, tooltips on hover (sub-items hidden to keep 64px rail clean; vertical page subsection bar provides full switching)
- Mobile: Overlay slide-in on hamburger

## Vertical Service Subsections (Primary Pattern)
Each multi-provider vertical renders an in-page **Service Subsection Bar** directly under the page header so every breakpoint (desktop, collapsed rail, tablet, mobile) has direct access:
```
Food:   [ All Food ]  [ ● Zomato ]  [ ● Swiggy  Soon ] (disabled)
Rides:  [ All Rides ] [ ● Uber ]    [ ● Rapido  Soon ] (disabled)
Events: [ All Events ][ ● District ][ ● BookMyShow Soon ] (disabled)
QC:     [ All QC ]    [ ● Blinkit ]
```
- Routes: `/<vertical>` (vertical aggregate) and `/<vertical>/<service>` (service-specific view).
- Upcoming (`coming_soon`) tabs match Sidebar disabled styling: `Soon` outline badge, `aria-disabled="true"`, `cursor-not-allowed`, muted text, tooltip explaining upcoming status.
- Direct navigation to an upcoming service URL renders a clean `ComingSoonServiceState` card with link back to the active service subsection.

## Header
`☰ Page Title [Date Range ▾] [🔍] [🔄 Sync]`
Height 64px, white bg, bottom border, sticky top

## Order Detail Drawer
Right slide, 480px desktop / full mobile, overlay backdrop

## Spacing
- Page padding: 24px (`p-6`)
- Card padding: 24px (`p-6`)
- Section gap: 24px (`space-y-6`)
- Sub-section gap: 16px (`space-y-4`)
- KPI gap: 16px (`gap-4`)
- Chart gap: 24px (`gap-6`)

## Content Width
Max `1280px` (`max-w-7xl`), centered (`mx-auto`)

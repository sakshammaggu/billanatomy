# BillAnatomy — Color System

> Modern, clean, professional. Not funky.

---

## Philosophy
Warm neutrals with strategic pops of color for data and accents. Clean, trustworthy — inspired by financial dashboards but warmer than typical fintech.

---

## Core Palette

### Neutrals (Base)
| Token | Hex | Usage |
|-------|-----|-------|
| `--bg-primary` | `#FAFAFA` | Page background |
| `--bg-secondary` | `#FFFFFF` | Card background |
| `--bg-tertiary` | `#F5F5F5` | Subtle section backgrounds |
| `--border` | `#E5E5E5` | Card borders, dividers |
| `--border-subtle` | `#F0F0F0` | Very subtle separators |
| `--text-primary` | `#171717` | Headings, primary text |
| `--text-secondary` | `#525252` | Body text, descriptions |
| `--text-tertiary` | `#A3A3A3` | Muted text, timestamps |

### Accent (Brand)
| Token | Hex | Usage |
|-------|-----|-------|
| `--accent` | `#2563EB` | Primary buttons, active nav, links |
| `--accent-hover` | `#1D4ED8` | Button hover |
| `--accent-light` | `#EFF6FF` | Accent backgrounds, selected states |
| `--accent-muted` | `#93C5FD` | Subtle accent indicators |

### Semantic
| Token | Hex | Usage |
|-------|-----|-------|
| `--success` | `#059669` | Connected, matched, full breakdown |
| `--success-light` | `#ECFDF5` | Success badges background |
| `--warning` | `#D97706` | Needs check, surge, fees highlight |
| `--warning-light` | `#FFFBEB` | Warning badges background |
| `--error` | `#DC2626` | Errors, disconnect, negative values |
| `--error-light` | `#FEF2F2` | Error badges background |

---

## Data Visualization Colors

### Vertical Colors (consistent everywhere)
| Vertical | Color | Hex |
|----------|-------|-----|
| Food | Teal | `#0D9488` |
| Quick Commerce | Blue | `#2563EB` |
| Rides | Amber/Brown | `#B45309` |
| Shopping | Orange | `#EA580C` |
| Events | Purple | `#7C3AED` |
| Travel | Indigo | `#4338CA` |
| Subscriptions | Pink | `#DB2777` |
| Other | Gray | `#A3A3A3` |

### Fee Type Colors (Hidden Costs)
| Fee Type | Color | Hex |
|----------|-------|-----|
| Delivery | Warm Brown | `#92400E` |
| Surge | Dark Orange | `#C2410C` |
| Platform | Amber | `#B45309` |
| Convenience | Terra | `#9A3412` |
| Handling | Sienna | `#78350F` |
| Shipping | Medium Brown | `#A16207` |

### Service Brand Colors
| Service | Hex |
|---------|-----|
| Zomato | `#E23744` |
| Swiggy | `#FC8019` |
| Blinkit | `#F7D94E` |
| Uber | `#171717` |
| Rapido | `#FFD700` |
| District | `#2563EB` |
| BookMyShow | `#C0392B` |

---

## Typography
- **Font:** Inter (clean, professional)
- Page title: 600 weight, 24px
- Section heading: 600, 18px
- Card label: 400, 13px (muted)
- KPI value: 700, 32px
- Body: 400, 14px
- Small: 400, 12px

## Shadows
- None (default cards — use border)
- Subtle: `0 1px 2px rgba(0,0,0,0.05)` — hover
- Medium: `0 4px 6px rgba(0,0,0,0.07)` — drawers
- High: `0 10px 25px rgba(0,0,0,0.1)` — modals

## Border Radius
Cards: 12px · Buttons: 8px · Badges: 6px · Pills: 9999px

---

## Tailwind Config
```js
{
  theme: {
    extend: {
      colors: {
        brand: { 50: '#EFF6FF', 500: '#2563EB', 600: '#1D4ED8', 700: '#1E40AF' },
        vertical: {
          food: '#0D9488', 'quick-commerce': '#2563EB', rides: '#B45309',
          shopping: '#EA580C', events: '#7C3AED', travel: '#4338CA',
          subscriptions: '#DB2777'
        },
        fee: {
          delivery: '#92400E', surge: '#C2410C', platform: '#B45309',
          convenience: '#9A3412', handling: '#78350F', shipping: '#A16207'
        }
      },
      fontFamily: { sans: ['Inter', 'system-ui', 'sans-serif'] }
    }
  }
}
```

## Design Principles
1. **Cards over borders** — White cards on light gray bg
2. **Generous spacing** — `p-6` cards, `gap-6` sections
3. **Subtle borders** — 1px gray-200, no heavy outlines
4. **Color sparingly** — Neutral UI, color for data/accents only
5. **Indian currency** — ₹ prefix, comma-separated (₹1,42,000)
6. **Consistency** — Same KPI pattern every page, same drawer every order

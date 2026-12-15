# LastMile Insights

An interactive delivery-operations dashboard for a courier network, built with Streamlit, pandas and Plotly.
It turns four raw tables (orders, order logs, delivery men, customers) into a monitoring tool that answers
the questions an operations team asks every day: *Are we delivering on time? Where are we losing parcels?
Which riders and cities need attention?*

> This repository contains **no real data**. A small **synthetic sample** is included in `demo_data/` so the dashboard
> runs out of the box, and every screenshot below uses it.

## Highlights

What sets this dashboard apart from a basic report:

| | Feature | What it does |
|---|---|---|
| 🔎 | **Smart search** | One search box on the homepage. Type a city, a delivery man, a customer, an order ID or a topic such as *SLA breaches* and everything about it appears right there, with buttons that jump to the detailed pages. |
| 🧩 | **Every KPI card is a button** | 33 cards across 6 pages. Click one and it opens its own **KPI details page**: related numbers, a trend, a ranking by city, the delivery men and the orders behind the number. **← Back** returns to the same page with your month or city still selected. |
| 🗺️ | **Interactive Bangladesh map** | Click a city to drill down into its delivery men, orders and routes. The map outline is bundled with the app, so no map service is needed. |
| 🚨 | **Alert banner and Key insights** | A red banner appears when the SLA breach rate goes above a level you choose and names the worst city. Short insights are written automatically from whatever filters are active. |
| ⏪ | **Compare with the previous period** | One switch shows how every KPI changed against an equally long period right before the selected dates, green for better and red for worse. |
| 👀 | **Rider watch-list** | Flags delivery men with a high return ratio after a minimum tenure and shows the reason for each. |
| ⚙️ | **Business rules you can change** | SLA hours, the watch-list rule and the alert level are settings. Every chart and number follows your choice. |
| 📤 | **Bring your own data** | Upload your own four files (Excel or CSV). They are checked first, and the app explains exactly what is wrong before loading anything. |
| 🔗 | **Drill down to a single order** | From a city, a customer or a search result, tick an order and open its full route and log timeline in Order lookup. |
| 📱 | **Works on a phone** | The layout adapts to small screens (see the last screenshot). |
| 🎨 | **Polished interface** | Colour-blind-checked chart palette, cards and charts that animate in, tooltips that explain how each KPI is calculated, CSV download for tables, and animations that switch off for people who prefer reduced motion. |

## Screenshots

*All screenshots use synthetic sample data.*

![Operations overview](docs/01-overview.jpg)
*Operations overview: Smart search, clickable KPI cards, trends and key insights.*

![Smart search](docs/02-smart-search.jpg)
*Smart search: type a city, rider, customer, order ID or topic and everything about it appears on the homepage.*

![KPI details page](docs/03-kpi-details.jpg)
*Click any KPI card and it opens its own details page.*

![City performance](docs/04-city-map.jpg)
*City performance: Bangladesh map, click a city to drill down.*

![Delivery men](docs/05-delivery-men.jpg)
*Delivery men: leaderboard and watch-list.*

![Monthly trends](docs/06-monthly-trends.jpg)
*Monthly trends: month-over-month change and a city-by-month heatmap.*

![Order lookup](docs/07-order-lookup.jpg)
*Order lookup: route, time against the SLA, hold and the full log timeline of one order.*

<img src="docs/08-mobile.jpg" alt="Dashboard on a phone" width="260">

*The same dashboard on a phone.*

## Pages

| Page | What it answers |
|---|---|
| **Operations overview** | A **Smart search** box at the top, then **clickable KPI cards** that each open their own page, daily and weekly trends, aging vs SLA, plus an auto-written **Key insights** box |
| **Monthly trends** | Month-over-month change in volume, success, returns and SLA, with a city-by-month heatmap and a "biggest movers" chart |
| **City performance** | An interactive **Bangladesh map** (bubble size = orders, colour = SLA breach, success or return rate). Click a city to **drill down** into its delivery men and orders, route matrix, pickup and delivery city scorecards |
| **Delivery men** | Rider leaderboard, top 3 per city, and a watch-list of riders who need attention |
| **Customers** | Repeat customers, city-mismatch orders (delivered outside the registered city) and their return rate, top customers, a follow-up list of customers with 2+ returns, and a one-customer view |
| **Holds & city changes** | How "customer unreachable" holds and mid-route city changes affect returns and SLA |
| **Order lookup** | Search one order and see its route, time against the SLA, hold, full log timeline, delivery man and customer |
| **Data & settings** | Change the SLA hours, the watch-list rule and the alert level, or upload your own data files |

## Smart search (homepage)

Type or pick anything in the search box at the top of the homepage and press **Enter**. The dashboard shows everything it
knows about it, right on the homepage:

| You search for | What appears |
|---|---|
| **A city** (e.g. Dhaka) | Orders delivered and picked up, success, SLA breach and aging against the network, where parcels come from, orders over time, the delivery men who worked there, the slowest orders |
| **A delivery man** | Profile (area, joining date, tenure), watch-list status with the reason, KPIs against the network, cities served, orders over time, the slowest orders |
| **A customer** | Name, address and registered city, outcomes, orders delivered to another city, the delivery men who handled the orders, all orders |
| **An order ID** | The full story: route, time against the SLA, hold, log timeline, delivery man and customer |
| **A topic** (SLA breaches, Returned orders, Lost orders, City changes, Customer unreachable holds, Watch-list riders) | How many orders and what share, the most affected city and delivery man, the trend over time, a by-city chart, the top delivery men, the orders themselves |

- Start typing and the list narrows down. Typing `city`, `rider`, `customer` or `topic` lists everything of that kind.
- Quick-start buttons under the box fill the search for you. **Clear search** brings the normal dashboard back.
- Search results use all data (choose *All data*, *Last 30 days* or *Last 7 days* inside the result). The filter bar belongs to the normal dashboard.
- Every result has buttons that jump to the detailed page (City performance, Delivery men, Customers, Order lookup),
  and a tick on any order row opens that order in Order lookup.
- The search stays selected while you visit other pages and come back.

## Clickable KPI cards (every page)

Every KPI card is a button. Click a card and a **new page, "KPI details"**, opens with everything about that one number
and nothing else. The **← Back** button at the top returns to the page you came from, with your month or city still
selected. The page follows the shared filters (closure date, delivery city, pickup city, final status), so its numbers
match the card.

| Page | Cards that open a details page |
|---|---|
| **Operations overview** | Total orders, Delivery success rate, SLA breach rate, Daily avg return ratio, Delivered, Returned, Lost, SLA breach count |
| **Monthly trends** | Orders, Success rate, Return rate, SLA breach rate, Average aging, for the month you selected. The page adds a month-by-month chart with your month highlighted |
| **City performance** | Delivery cities served, Busiest city, Best success rate, Highest SLA breach rate (each opens a ranking of all cities plus the full profile of that city), and the four cards of the city you drilled into (Orders, Success, SLA breach, Aging for that city) |
| **Delivery men** | Active delivery men, Most deliveries, Median success rate, Watch-list |
| **Customers** | Customers, Repeat customers, City mismatch orders, Return rate mismatch vs match |
| **Holds & city changes** | City change orders, City change return rate, Customer unreachable holds, Unreachable-hold return rate |

What a details page contains depends on the card. Most have a row of small related numbers, a trend, a ranking by city,
a breakdown by route type and hold, the delivery men behind the number, and the list of orders (tick a row to open it in
Order lookup, or download the CSV). Each page ends with buttons that jump to the matching detail pages.

Order lookup and Data & settings have no clickable cards, because their cards describe one order or the settings, not a
group of orders.

## Built for day-to-day use

- **Shared filters** (closure date, delivery city, pickup city, final status) that stay when you switch pages, with one-click
  quick ranges: last 7 days, last 30 days, latest month, all dates.
- **Key insights** written from the current filters, colour-coded by how much attention they need.
- **Alert banner:** a pulsing red banner appears on the overview when the SLA breach rate goes above a level you choose
  (default 30%), and it names the worst city.
- **Compare with the previous period:** one switch on the overview shows how every KPI changed against an equally long
  period right before the selected dates, coloured green (better) or red (worse).
- **Drill-down to the order:** from a city or a customer, tick an order row and jump straight into Order lookup.
- **Lively interface:** cards and charts fade in, bars grow, cards lift and buttons glow on hover, the navigation underlines the
  current page, inputs glow on focus. Everything switches off automatically for people who prefer reduced motion.
- **Adjustable business rules:** SLA hours (default 24 h same city, 48 h outside), the watch-list rule
  (default: tenure over 30 days and return ratio over 20%) and the alert level. Every chart and number follows your choice.
- **Bring your own data:** upload the four files (Excel or CSV) on the Data & settings page. The files are checked first and
  the app explains exactly what is wrong (missing column, unknown status, duplicate IDs, unreadable dates) before loading anything.
- **CSV downloads** for the filtered orders and for every scorecard and watch-list table.
- **Tooltips** on the KPI cards of every page explain how each number is calculated (hover a card).
- **Works offline:** the map outline is bundled in `bd_outline.py` (Natural Earth, public domain), so no map service is needed.

## Key definitions

- **SLA:** by default 24 hours when pickup city equals delivery city, 48 hours otherwise (adjustable). Aging runs from pickup to closure.
- **SLA breach:** aging above the SLA.
- **Delivery success rate:** delivered orders divided by all closed orders.
- **Return ratio:** returned orders divided by closed orders (daily, per rider, or per group).
- **Partial month:** a month the data or the current filter only partly covers; it is marked on the Monthly trends page.

## Run it locally

```bash
git clone https://github.com/BaborAli0/lastmile-insights.git
cd lastmile-insights
pip install -r requirements.txt
streamlit run app.py
```

The app opens at http://localhost:8501 and loads the synthetic sample in `demo_data/` automatically.

## Data

The dashboard reads four Excel files from the `data/` folder. When there is no `data/` folder, which is the case after a
fresh clone, it uses the synthetic sample files in `demo_data/` instead:

| File | Columns used |
|---|---|
| `orders.xlsx` | order_id, order_status, order_pickup_date, order_delivery_date, pickup_city, delivery_city, customer_id, delivery_man_id |
| `order_logs.xlsx` | order_id, description (City Change and Customer Unreachable events) |
| `delivery_men.xlsx` | id, name, joining_date, working_area |
| `customers.xlsx` | id, name, address |

To use your own data, either upload the four files on the **Data & settings** page (kept for your browser session only), or
put your files in a `data/` folder next to `app.py` (keep the column names) and restart the app.
The date range, tenure and all charts adapt to whatever the data contains.

## SQL analysis (optional)

`load_to_sqlite.py` loads the Excel files into a local SQLite database and `run_queries.py` runs the `.sql` files in a
`sql/` folder and saves each result to `results/`. The queries and results are not part of this repository, so create
`sql/` yourself if you want to use these two scripts. The dashboard does not need the database.

```bash
python load_to_sqlite.py
python run_queries.py
```

## Project structure

```
app.py            entry point and page navigation
core.py           data loading, metrics, filters, theme, animations, map and chart helpers
global_search.py  the homepage Smart search (search index and the city, rider, customer, order and topic results)
kpi_detail.py     the clickable KPI card widget and the details for KPIs made from a group of orders
kpi_views.py      the content of the KPI details page for the city, delivery man, customer and hold cards
bd_outline.py     simplified outline of Bangladesh for the map
views/            one file per page (8 pages, plus the hidden KPI details page)
data/             your own input Excel files (not in the repository, see Data)
demo_data/        synthetic sample data so the app runs out of the box
docs/             screenshots used in this README
.streamlit/       dark theme
```

## Tech stack

Python, pandas, Streamlit, Plotly, SQLite.

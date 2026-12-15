# QuantFlow terminal

Use Node 24. From this directory, run `npm ci`, `npm test`, then `npm run build`. FastAPI serves the production files from `frontend/dist`. During development `npm run dev` provides hot reload and proxies /api to 127.0.0.1 port 3000. Keep both services on loopback. Configure authenticated TLS access before any remote use.

The overview loads a synthetic replay. The pink strip shows peak-to-close drawdown. Hover over the chart for individual sessions. The first risk pause in view is marked. The small charts show equity, passive benchmark, negative drawdown and defined rolling Sharpe observations. A horizontal line can mean a pause left the strategy in cash. Passive SPY is also risk controlled. Use Research Lab to generate comparable runs, copy parameters or reopen a completed replay. Analytics compares matching periods and initial capital. For sensitivity, hold strategy, universe, latency and regime fixed. Multiple matching cells use the first available run. The correlation matrix uses matching session pairs and excludes missing days. The Plotly bundle loads on first access to Analytics.

USD values come from the selected report. Profitability uses a linked-rate scenario with FX fees at entry and on repatriated profit. The count of months clearing a target uses a fixed starting principal. Neither these counts nor any synthetic outcomes estimate future income.

The monitor displays offline replay events. The paper halt is a separate operator control. Its local authorization token is entered for one request and is never placed in browser storage or URLs. Independently verify cancellations and account reconciliation. No interface submits trading orders.

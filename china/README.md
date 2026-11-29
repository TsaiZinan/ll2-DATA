# China launch calendar

The experimental calendar reads `china/launch-calendar.json`. Each UTC date contains the number of successful, failed (including partially failed), and unknown-outcome launches. Days with zero launches are omitted. The document includes its source, coverage, last update and total. The website downloads this file from GitHub or its CDN, so page views make no Launch Library 2 API requests.

## Company and rocket filters

The original `days` totals remain readable by existing clients. `breakdown.version = 1` adds dictionaries of companies (`name`, `sector`) and vehicle variants (`name`, `family`) and sparse rows `[UTC day, company ID, variant ID, successes, failures, unknowns]`. Each launch contributes once, so summing the rows for a date recovers that day's three published totals. Combining the company and rocket filters selects intersecting rows.

### Daily launch details

The top-level `launches` array contains one record per attempt. Each record includes the source launch `id`, UTC `date`, `company` and `model` dictionary IDs, and `outcome` (`success`, `failure` or `unknown`). Three optional strings carry the mission or flight `name`, `site`, and UTC `time` (`HH:mm` or `HH:mm:ss`). The same records generate the daily and filter totals. A client filtering a day uses both dictionary IDs to select its matching records. Older snapshots can lack `launches`.

GCAT uses its Launch_Tag as the identifier and the Mission label with Flight as a fallback. It omits uncertain or missing clock times. LL2 uses its launch ID, mission name with the launch name as a fallback, and launch location with the pad name as a fallback. Only minute- or second-precision LL2 times are published. The scheduled job reads these fields from its existing historical launch pages. Upgrading an aggregate-only LL2 publication starts a full scan within the existing request budget. Afterward incremental updates replace corrected records by ID and date.

The first company level describes the launch organization. State-owned commercial operators belong to the state group. Privately controlled operators belong to the private group; newly encountered providers without a verified classification can appear separately. The rocket family includes all its variants. For example, the Long March 5 family includes both the standard vehicle and Long March 5B. Known upper-stage configurations of the same vehicle are folded into that variant. See `scripts/china_taxonomy.py` for source aliases and the [classification notes](classification.md) for grouping rules and sources.

`china/launch-calendar-filtered.json` is the attributed, filterable GCAT fallback. It is kept separately from the rolling LL2 publication. After a classification change the updater rebuilds historical groups without clearing the recorded API quota or retry time. The previous complete publication remains available during the rebuild.

## Scheduled refresh

`.github/workflows/update-china.yml` is on the default branch. It starts at minute 23 of even UTC hours, and can also be run from Actions. The SpaceX job is scheduled at minute 0 of odd hours. The schedules can be delayed by GitHub. The China job keeps its own rolling request budget across runs and honors the upstream retry time on HTTP 429. A successful paused run can mean it saved progress for the next window. The public snapshot is replaced only after a complete, validated sync. The job commits its cursor and rate-limit state to `china/sync-state.json` to support fresh runners.

Production data comes from The Space Devs Launch Library 2. The synchronizer discovers launch service providers assigned to China (CHN) and queries historical launches by provider ID. It includes orbital launches and the suborbital launches covered by LL2. Dates are in UTC up to the last completed UTC day. It does not count a foreign provider merely because it launched a Chinese payload. [LL2 data and anonymous quota](https://thespacedevs.com/llapi) · [API filters](https://ll.thespacedevs.com/2.3.0/swagger/)

## Initial snapshot attribution

When `source` is `GCAT`, the site is showing a historical bootstrap snapshot. It covers orbital and deep-space launch attempts attributed to a Chinese lead agency through 2026-10-27. We grouped records by UTC day and counted partial successes in the failure category. Credit: Jonathan McDowell (General Catalog of Artificial Space Objects), with data prepared by Tristan Hotham, under CC BY 4.0. Their attribution and links travel with the snapshot. The first completed LL2 sync replaces the entire bootstrap snapshot; the two sources have different coverage.

[GCAT](https://planet4589.org/space/gcat/) · [Pinned source data](https://github.com/Tristan-Hotham/rocket-launches/blob/bc8668c87b8742e323a9004bb3bdfa2f3685abfb/data/orbital_launches.csv) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

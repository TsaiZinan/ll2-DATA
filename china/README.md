# China launch calendar

The experimental calendar reads `china/launch-calendar.json`. Each UTC date contains the number of successful, failed (including partially failed), and unknown-outcome launches. Days with zero launches are omitted. The document includes its source, coverage, last update and total. The website downloads this file from GitHub or its CDN, so page views make no Launch Library 2 API requests.

## Scheduled refresh

`.github/workflows/update-china.yml` is on the default branch. It starts at minute 23 of even UTC hours, and can also be run from Actions. The SpaceX job is scheduled at minute 0 of odd hours. The schedules can be delayed by GitHub. The China job keeps its own rolling request budget across runs and honors the upstream retry time on HTTP 429. A successful paused run can mean it saved progress for the next window. The public snapshot is replaced only after a complete, validated sync. The job commits its cursor and rate-limit state to `china/sync-state.json` to support fresh runners.

Production data comes from The Space Devs Launch Library 2. The synchronizer discovers launch service providers assigned to China (CHN) and queries historical launches by provider ID. It includes orbital launches and the suborbital launches covered by LL2. Dates are in UTC up to the last completed UTC day. It does not count a foreign provider merely because it launched a Chinese payload. [LL2 data and anonymous quota](https://thespacedevs.com/llapi) · [API filters](https://ll.thespacedevs.com/2.3.0/swagger/)

## Initial snapshot attribution

When `source` is `GCAT`, the site is showing a historical bootstrap snapshot. It covers orbital and deep-space launch attempts attributed to a Chinese lead agency through 2026-10-27. We grouped records by UTC day and counted partial successes in the failure category. Credit: Jonathan McDowell (General Catalog of Artificial Space Objects), with data prepared by Tristan Hotham, under CC BY 4.0. Their attribution and links travel with the snapshot. The first completed LL2 sync replaces the entire bootstrap snapshot; the two sources have different coverage.

[GCAT](https://planet4589.org/space/gcat/) · [Pinned source data](https://github.com/Tristan-Hotham/rocket-launches/blob/bc8668c87b8742e323a9004bb3bdfa2f3685abfb/data/orbital_launches.csv) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

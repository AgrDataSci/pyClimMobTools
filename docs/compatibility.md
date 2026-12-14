# Compatibility with R ClimMobTools

pyClimMobTools is a native Python port. It needs no R at run time. R is used only to generate the reference values in `tests/fixtures/` with `tests/fixtures/make_fixtures.R`, which records the ClimMobTools commit in `meta`.

## Reference

| | Version | Source |
|---|---|---|
| ClimMobTools | 1.9.0 | AgrDataSci/ClimMobTools `master` at d134935 (CRAN submission of 4 Dec 2026) |
| PlackettLuce | 0.4.5 | CRAN, through pyPlackettLuce |
| sf | 1.1.3, GEOS 3.14.1 | conda-forge, for `rmGeoIdentity()` |
| R | 4.5.3 | conda-forge |

The fixtures run every function on the simulated maize project of ClimMob-analysis (`tests/fixtures/simulated-maize.json`, 121 packages, four data collection moments) and on a copy with edge cases (`simulated-maize-edge.json`): two packages that were never registered, a point at (0, 0), missing points, a tie, an item not observed, a missing answer, and comparisons with the local variety.

## Status of each R export

**Verified** means a test compares the Python result with R values in the fixtures, column names, types and values.

| R | Status | Notes |
|---|---|---|
| `as.data.frame()` of a `CM_list` | Verified, exact | wide and long formats, with and without `tidynames`; numbers in the long format are written as R writes them |
| `getDataCM()` | Verified offline | the R tests run against a stub of the API; the conversion is the verified `as_data_frame()` |
| `getProjectsCM()`, `getSurvey()` | Verified offline | R tests against a stub of the API |
| `getProjectProgress()` | Verified, exact | R tests against a stub, and the tables against R |
| `getTraitList()` | Verified, exact | |
| `rankTricot()` | Verified, exact | plain, validated, grouped with comparisons to the local item |
| `exportTricotRanks()`, `exportMeasuredTraits()` | Verified, exact | |
| `exportBlockData()` | Verified, exact with `seed` | the displaced points too, through `rmGeoIdentity()` |
| `exportVariablesDescription()` | Verified, exact | |
| `exportTrialMetadata()` | Verified, exact | except the changelog, which carries the date and the software |
| `randomise()`, `randomize()` | Verified, exact with `seed` | 14 designs, with availability, proportions, `polish`, `schedule = FALSE`, two and five items per package |
| `rmGeoIdentity()` | Verified, 1e-12 with `seed` | buffers with 1, 2 and 4 segments per quadrant |

## Random numbers

`randomise()` and `rmGeoIdentity()` draw from R's generator (`pyclimmobtools/_rrng.py`, Mersenne Twister with R's seeding and rejection sampling, from pygosset), so `set.seed(s)` followed by the R function gives the same result as the Python function with `seed=s`. `rmGeoIdentity()` also reproduces the sampling of `sf::st_sample()`: draws over the bounding box of the buffer that GEOS draws, until one falls inside. Without a seed, both functions draw from a fresh stream.

## Behaviours kept from R

These are bugs in ClimMobTools 1.9.0, filed as issues in the R repository. The port keeps them so that results agree with R, and will change only after the R package does.

| Function | Behaviour in R and in the port | Effect |
|---|---|---|
| `exportBlockData()` ([#26](https://github.com/AgrDataSci/ClimMobTools/issues/26)) | The points come from the registration data and the table from the packages, so a project with packages that were never registered stops with "replacement has 119 rows, data has 121" | No block data for projects with unregistered packages |
| internal `.get_trial_coordinates()` ([#27](https://github.com/AgrDataSci/ClimMobTools/issues/27)) | A point at (0, 0) gets its longitude set to NA, but the second test then sees NA and keeps the latitude at 0 | The bounding box of `exportTrialMetadata()` can take 0 as ymin or ymax. Displaced points are not affected, since a missing longitude drops the point |
| `getProjectProgress()` ([#28](https://github.com/AgrDataSci/ClimMobTools/issues/28)) | `interval_in_days` is 1 for the registration and 0 for every assessment, and the table is sorted by it | The registration comes last, and the intervals that ClimMob reports are not used |
| `getTraitList()` ([#29](https://github.com/AgrDataSci/ClimMobTools/issues/29)) | The suffix is removed with `gsub()` anywhere in the name, not only at the end | A trait such as `harvest_postharvest_pos` becomes `harvesttharvest` and the function stops with "undefined columns selected" |
| `exportTricotRanks()` ([#30](https://github.com/AgrDataSci/ClimMobTools/issues/30)) | A trait label without an underscore gets the moment from the label and `NA_` before the trait | Only with custom `trait_labels` |
| `rankTricot()` with `additional_rank` ([#31](https://github.com/AgrDataSci/ClimMobTools/issues/31)) | A missing comparison with the local item stops with "NAs are not allowed in subscripted assignments", since the check that should explain it does nothing | A cryptic error instead of a clear one |

## Other differences

- Results are pandas data frames: integer columns are `Int64`, double columns `float64`, character columns `object` with `None` for missing values, logical columns `boolean`.
- `exportTrialMetadata()` names pyClimMobTools and its version as the software.
- `getProjectsCM()` returns `creation_date` as a pandas datetime, `as.Date()` in R.
- `getDataCM()` returns an empty list (`list()` in R) for a project without data, and a `TryError` (`try-error` in R) after all tries with `options(on_timeout="try-error")`.
- Requests go through `requests`, with three tries and exponential backoff as `httr::RETRY()`, and the user agent `pyClimMobTools`.
- The class `CM_df` and its print method are not ported; tables are plain pandas data frames.

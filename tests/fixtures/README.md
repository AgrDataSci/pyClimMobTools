# Test fixtures

- `simulated-maize.json`: the simulated maize project of
  [ClimMob-analysis](https://github.com/AgrDataSci/ClimMob-analysis)
  (`tests/testdata/simulated-maize/data.json`, MIT), in the format of the
  ClimMob API. It holds no real participants.
- `simulated-maize-edge.json`: the same project with edge cases added by
  `make_fixtures.R`.
- `r_reference.json`: results of ClimMobTools in R on both projects, written
  by `make_fixtures.R`. Never edit it by hand.

Regenerate both from the root of the repository:

```bash
Rscript tests/fixtures/make_fixtures.R /path/to/ClimMobTools
```

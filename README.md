# pyClimMobTools

<!-- badges: start -->
[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25200219.svg)](https://doi.org/10.5281/zenodo.25200219)
[![tests](https://github.com/AgrDataSci/pyClimMobTools/actions/workflows/tests.yml/badge.svg)](https://github.com/AgrDataSci/pyClimMobTools/actions/workflows/tests.yml)
[![Project Status: WIP](https://www.repostatus.org/badges/latest/wip.svg)](https://www.repostatus.org/#wip)
[![Lifecycle: experimental](https://img.shields.io/badge/lifecycle-experimental-orange.svg)](https://lifecycle.r-lib.org/articles/stages.html#experimental)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
<!-- badges: end -->

API client for the [ClimMob](https://climmob.net/) platform in Python. pyClimMobTools downloads the data of ClimMob projects, exports tidy tables for analysis and data publication, designs tricot trials and protects the location of participants before data are shared.

## Use it

You need no installation and no code.

1. Copy the maniva link.
   ```text
   https://github.com/AgrDataSci/maniva
   ```
2. Paste it into Claude or ChatGPT, on the website or the phone app. These are the assistants we test maniva with. Gemini and Copilot give weaker answers for now, and others such as DeepSeek are untested. If you try one, [tell us how it went](https://forms.gle/iJqjqCWhWVify6mH6).
3. Ask your question in your own words, for example "Design the packages of a tricot trial with 8 bean varieties and 150 farmers."

The assistant answers from the published evidence, protocols, data and analysis in maniva, and shows the code it ran. The [glossary](https://github.com/AgrDataSci/maniva/blob/main/GLOSSARY.md) explains the words used across maniva.

**AI assistants.** Read [`AGENTS.md`](AGENTS.md). It says which function serves which task and how to handle API keys and personal data.

---

*The rest of this page is for people who work with the code directly.*

## A port of the R package ClimMobTools

pyClimMobTools mirrors the R package [ClimMobTools](https://github.com/AgrDataSci/ClimMobTools) version 1.9.0 (commit d134935). Functions, arguments, defaults and results follow the R package, so R code translates line by line. The tests are those of the R package, run offline against a stub of the API, plus every export checked against values computed in R on a simulated project. With the same seed, `randomise()` and `rmGeoIdentity()` give the same designs and points as R. [docs/compatibility.md](docs/compatibility.md) gives the status of each function.

ClimMobTools is the work of **Kauê de Sousa, Jacob van Etten and Brandon Madriz**. Please cite the ClimMob paper and the R package when you use this package.

> Quirós, C., de Sousa, K., Steinke, J., Madriz, B., Laporte, M.-A., Arnaud, E., Manners, R., Ortiz-Crespo, B., Müller, A. and van Etten, J. (2024). ClimMob: Software to support experimental citizen science in agriculture. *Computers and Electronics in Agriculture*, 217, 108539. <https://doi.org/10.1016/j.compag.2023.108539>

> de Sousa, K., van Etten, J. and Madriz, B. ClimMobTools: API Client for the 'ClimMob' Platform. <https://doi.org/10.5281/zenodo.6135962>

`rankTricot()` and `exportTricotRanks()` build rankings with [pyPlackettLuce](https://github.com/AgrDataSci/pyPlackettLuce), the port of PlackettLuce by Heather Turner, Ioannis Kosmidis, David Firth and Jacob van Etten. Rankings are analysed with [pygosset](https://github.com/AgrDataSci/pygosset).

pyClimMobTools is part of the analysis layer of [maniva](https://github.com/AgrDataSci/maniva), an open commons for agricultural research. It reads ClimMob data in Python, for people and AI agents that cannot run R.

Cite this port as

> de Sousa, K. (2026). pyClimMobTools. API client for the ClimMob platform in Python. Version 1.9.0.0. Zenodo. <https://doi.org/10.5281/zenodo.25200219>

## Install

```bash
pip install "pyclimmobtools[rankings] @ git+https://github.com/AgrDataSci/pyClimMobTools"
```

The `rankings` extra installs pyPlackettLuce, which `rankTricot()` and `exportTricotRanks()` need.

## Use

Keep your API key out of scripts. Store it in the environment variable `CLIMMOB_KEY` and read it with `os.environ["CLIMMOB_KEY"]`.

```python
import os
import pyclimmobtools as cm

key = os.environ["CLIMMOB_KEY"]
cm.getProjectsCM(key, server="climmob3")

# a project as a data frame, one row per package
df = cm.getDataCM(key, project="breadwheat", userowner="gosset")

# or the raw project, for the export functions
x = cm.getDataCM(key, project="breadwheat", userowner="gosset", as_data_frame=False)
ranks = cm.exportTricotRanks(x)
traits = cm.exportMeasuredTraits(x)
blocks = cm.exportBlockData(x)          # personal data removed, points displaced
meta = cm.exportTrialMetadata(x)

# design the packages of a new trial; a seed gives the design of R's set.seed()
design = cm.randomise(npackages=150, itemnames=[f"Bean {i}" for i in range(1, 9)], seed=1)
```

In a loop over many projects, return a `TryError` instead of stopping when ClimMob has not finished an export in time.

```python
cm.options(on_timeout="try-error")
out = {p: cm.getDataCM(key, p, "me") for p in projects}
late = [p for p, x in out.items() if isinstance(x, cm.TryError)]
```

[docs/r-to-python.md](docs/r-to-python.md) lists each R function with its Python counterpart.

## What is ported

| Area | Functions |
|---|---|
| Read from ClimMob | `getDataCM`, `getProjectsCM`, `getProjectProgress`, `getSurvey`, `as_data_frame` (and `CM_list.as_data_frame`) |
| Export for analysis and publication | `exportTricotRanks`, `exportMeasuredTraits`, `exportBlockData`, `exportTrialMetadata`, `exportVariablesDescription` |
| Rankings | `getTraitList`, `rankTricot` |
| Trial design | `randomise`, `randomize` |
| Privacy | `rmGeoIdentity` |
| Options | `options` (`options(ClimMobTools.*)` in R) |

All 14 exported functions of ClimMobTools 1.9.0 are ported, with the `as.data.frame()` method of `CM_list`. The print methods of `CM_list` and `CM_df` become the `repr` of `CM_list` and plain pandas data frames.

## How it differs from R

- Results are pandas data frames. R integer columns become `Int64`, double columns `float64`, character columns `object` with `None` for missing values, and logical columns `boolean`.
- `rmGeoIdentity()` and `randomise()` take a `seed`. With it, the draws are those of R after `set.seed(seed)`, so points and designs equal R's. Without it they come from a fresh stream.
- `exportTrialMetadata()` names pyClimMobTools and its version as the software in the changelog.
- `getProjectsCM()` returns `creation_date` as a pandas datetime.

The port keeps six behaviours of the R package that look like bugs, so that results agree with R. They are listed in [docs/compatibility.md](docs/compatibility.md) and change here only after they change in R.

## Validation

`tests/` holds a Python file for each file of `tests/testthat` in the R package, plus parity tests of every export. The expected values come from R (`tests/fixtures/make_fixtures.R`, run with the path to a clone of ClimMobTools) on the simulated maize project of [ClimMob-analysis](https://github.com/AgrDataSci/ClimMob-analysis), which holds no real participants, and on a copy of it with edge cases added.

```bash
pip install -e ".[test]"
pytest
```

## Licence

MIT, as the R package ClimMobTools. Copyright International Plant Genetic Resources Institute (IPGRI) and Kauê de Sousa.



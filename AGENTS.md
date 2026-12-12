# AGENTS.md

Guidance for AI agents working with this repository.

## What this is

pyClimMobTools is the Python port of the R package ClimMobTools by Kauê de
Sousa, Jacob van Etten and Brandon Madriz, the API client for ClimMob
(https://climmob.net), which runs tricot trials. It is part of the analysis
layer of maniva (https://github.com/AgrDataSci/maniva), so agents that
cannot run R can read ClimMob data, export tidy tables, design trials and
protect the location of participants in Python. Rankings come from
pyPlackettLuce and are analysed with pygosset.

People share this repository either to **work with their ClimMob data** or
to **change the package**. Find out which before you start.

## API keys and personal data

- **Never write an API key in a script, a test, an issue or a message.**
  Ask the user to store it in the environment variable `CLIMMOB_KEY` and
  read it with `os.environ["CLIMMOB_KEY"]`.
- ClimMob data hold names, phone numbers and locations of participants.
  Never put real data in examples, tests or issues. Use the simulated
  project in `tests/fixtures/`.
- Before sharing coordinates, displace them with `rmGeoIdentity()` or use
  `exportBlockData()`, and **do not set or publish the seed**. With the
  seed, anyone can recover the exact locations.

## Which function for which task

| Task | Function |
|---|---|
| List the projects a key can access | `getProjectsCM()` |
| Download the data of a project | `getDataCM()`, `pivot_wider=False` for the long format |
| Check how many submissions each data collection moment has | `getProjectProgress()` |
| Get the questionnaire in a language | `getSurvey()` |
| List the traits assessed in a project | `getTraitList()` |
| Export tidy tables for analysis and publication | `exportTricotRanks()`, `exportMeasuredTraits()`, `exportBlockData()`, `exportTrialMetadata()`, `exportVariablesDescription()` |
| Design the packages of a new trial | `randomise()` or `randomize()` |
| Build Plackett-Luce rankings from tricot data | prefer `pygosset.rank_tricot()`; `rankTricot()` here is kept for compatibility |
| Displace coordinates before sharing | `rmGeoIdentity()` |

The `server` argument selects the ClimMob instance (`"climmob3"`,
`"1000farms"`, `"avisa"`, `"rtb"`, `"testing"`, or a URL).
`docs/r-to-python.md` maps each R call to Python, and
`docs/compatibility.md` lists what differs from R.

## Rules for changing the package

- The R package is the reference implementation. Every function mirrors
  an R function, with dots in names turned into underscores. A Python port
  changes only after its R package does.
- A change in behaviour needs a matching value from R. Add it to
  `tests/fixtures/make_fixtures.R`, rerun it with the path to a clone of
  ClimMobTools, and test against `tests/fixtures/r_reference.json`. Never
  edit the JSON by hand.
- Tests mirror `tests/testthat` of the R package, one Python file per R
  file. Keep the test names close to the R ones. Tests that call the API
  are skipped without `CLIMMOB_KEY`; all others use a stub of the API.
- The code is MIT, as the R package. The copyright line names the
  International Plant Genetic Resources Institute (IPGRI) and Kauê de
  Sousa. Keep it in LICENSE and the README.
- Charts use colour-blind safe palettes: ColorBrewer Dark2 by role, test
  options teal, checks orange, the local variety purple; Okabe-Ito for
  four or more categories; RdBu for diverging and YlGnBu for sequential
  values.
- Write maniva and tricot in lowercase, always, also at the start of a
  sentence. tricot stands for triadic comparison of technology options.
- Maps use the Equal Earth projection (EPSG:8857).
- Work on the branch `claude-<github username>` and open a pull request.
  Do not merge it.

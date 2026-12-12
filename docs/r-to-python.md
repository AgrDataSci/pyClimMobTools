# From R to Python

Each exported function of ClimMobTools has a counterpart with the same
name. Dots in argument names become underscores (`as.data.frame` becomes
`as_data_frame`, `pivot.wider` becomes `pivot_wider`). Rankings come from
pyPlackettLuce.

| R | Python |
|---|---|
| `getDataCM(key, project, userowner, as.data.frame, as.text, server, ...)` | `getDataCM(key, project, userowner, as_data_frame=, as_text=, server=, **kwargs)` |
| `as.data.frame(x, tidynames, pivot.wider)` for a `CM_list` | `as_data_frame(x, tidynames=, pivot_wider=)` or `x.as_data_frame()` |
| `print(x)` for a `CM_list` | `print(x)`, the `repr` of `CM_list` |
| `getProjectsCM(key, server)` | `getProjectsCM(key, server=)` |
| `getProjectProgress(key, project, userowner, server)` | `getProjectProgress(...)`, a dict with `submissions` and `enumerators` |
| `getSurvey(key, project, userowner, language, server)` | `getSurvey(...)` |
| `getTraitList(data, pattern, trait.labels)` | `getTraitList(data, pattern, trait_labels=)`, a list of dicts |
| `rankTricot(data, items, input, group, validate.rankings, additional.rank)` | `rankTricot(data, items, input, group=, validate_rankings=, additional_rank=)` |
| `exportTricotRanks(x, pattern, items, nmin, ...)` | `exportTricotRanks(x, pattern=, items=, nmin=, trait_labels=)` |
| `exportMeasuredTraits(x)`, `exportTrialMetadata(x)` | the same; the metadata are a dict |
| `exportBlockData(x, ...)` | `exportBlockData(x, **kwargs)`, kwargs go to `rmGeoIdentity()` |
| `exportVariablesDescription(x, tricot_ranks, measured_traits, block_data)` | the same |
| `set.seed(1); randomise(npackages, itemnames, ...)` | `randomise(npackages, itemnames, ..., seed=1)` |
| `rmGeoIdentity(longlat, dist, nQuadSegs, seed)` | `rmGeoIdentity(longlat, dist=, nQuadSegs=, seed=)` |
| `options(ClimMobTools.tries = 5, ClimMobTools.wait = 10)` | `options(tries=5, wait=10)` |
| `options(ClimMobTools.cache = 600)` | `options(cache=600)` |
| `options(ClimMobTools.on_timeout = "try-error")` | `options(on_timeout="try-error")` |
| `inherits(x, "try-error")` | `isinstance(x, TryError)` |
| `attr(x, "condition")` | `x.condition` |
| `Sys.getenv("CLIMMOB_KEY")` | `os.environ["CLIMMOB_KEY"]` |

Messages (`message()` in R) go to standard error, warnings are Python
warnings, and errors raise `ClimMobError` for the API and the usual Python
errors otherwise.

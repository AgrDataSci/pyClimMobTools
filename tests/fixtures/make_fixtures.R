# Reference values for pyClimMobTools, computed with the R package
# ClimMobTools. Run from the root of pyClimMobTools with the path to a
# clone of ClimMobTools:
#
#   Rscript tests/fixtures/make_fixtures.R /path/to/ClimMobTools
#
# Needs jsonlite, httr, sf and PlackettLuce. Writes
# tests/fixtures/simulated-maize-edge.json (the simulated project with edge
# cases added) and tests/fixtures/r_reference.json. Never edit either by hand.

args = commandArgs(trailingOnly = TRUE)
if (length(args) < 1) stop("give the path to a clone of ClimMobTools")
src = normalizePath(args[1])
fixtures = file.path("tests", "fixtures")

lib = file.path(tempdir(), "lib")
dir.create(lib, showWarnings = FALSE)
install.packages(src, repos = NULL, type = "source", lib = lib, quiet = TRUE)
library("ClimMobTools", lib.loc = lib)
suppressPackageStartupMessages(library("sf"))
library("PlackettLuce")

commit = tryCatch(system2("git", c("-C", src, "rev-parse", "HEAD"), stdout = TRUE),
                  error = function(e) NA_character_)

# ---- edge-case copy of the simulated project ------------------------------
raw = jsonlite::fromJSON(file.path(fixtures, "simulated-maize.json"),
                         simplifyVector = FALSE)
rows = raw$data
pid = vapply(rows, function(r) r$REG_qst162, character(1))
# packages 120 and 121 were distributed but never registered
rows = rows[!pid %in% c("120", "121")]
# (0, 0) is not a location
rows[[2]]$ASSaaaa00000001_geotrial = "0 0 0 0"
# no trial location, the point of delivery is used
rows[[3]]["ASSaaaa00000001_geotrial"] = list(NULL)
# no location at all
rows[[4]]["ASSaaaa00000001_geotrial"] = list(NULL)
rows[[4]]["REG_pointofdelivery"] = list(NULL)
# a tie, an item not observed and a missing answer
rows[[5]]$ASSaaaa00000001_char_germination_pos = 98L
rows[[6]]$ASSaaaa00000001_char_germination_pos = 99L
rows[[7]]["ASSaaaa00000001_char_germination_neg"] = list(NULL)
# comparisons with the local variety
for (i in seq_along(rows)) {
  if (!is.null(rows[[i]]$ASScccc00000003__submitted_by)) {
    for (p in 1:3) {
      rows[[i]][[paste0("ASScccc00000003_perf_overallper_", p)]] = ((i + p) %% 2L) + 1L
    }
  }
}
raw$data = rows
edge_file = file.path(fixtures, "simulated-maize-edge.json")
writeLines(jsonlite::toJSON(raw, auto_unbox = TRUE, null = "null", na = "null",
                            digits = NA), edge_file, useBytes = TRUE)

# ---- helpers --------------------------------------------------------------
col_json = function(x) {
  cls = class(x)[1]
  if (inherits(x, "Date")) x = as.character(x)
  if (is.factor(x)) x = as.character(x)
  list(class = cls, values = x)
}

df_json = function(df) {
  df = as.data.frame(df, stringsAsFactors = FALSE)
  list(names = names(df), nrow = nrow(df),
       columns = lapply(unname(as.list(df)), col_json))
}

read_cm = function(file) {
  x = jsonlite::fromJSON(file)
  class(x) = union("CM_list", class(x))
  x
}

project_outputs = function(file) {
  x = read_cm(file)
  wide = as.data.frame(x)
  long = as.data.frame(x, pivot.wider = FALSE)
  untidy = as.data.frame(x, tidynames = FALSE)
  # exportBlockData() stops when some packages have no registration data,
  # because the coordinates come from the data and the table from the packages
  blocks = tryCatch(exportBlockData(x, seed = 123),
                    error = function(e) conditionMessage(e))
  traits = exportMeasuredTraits(x)
  ranks = suppressWarnings(exportTricotRanks(x))
  vars = if (is.character(blocks)) {
    blocks
  } else {
    df_json(exportVariablesDescription(x, tricot_ranks = ranks,
                                       measured_traits = traits,
                                       block_data = blocks))
  }
  meta = exportTrialMetadata(x)
  meta$changelog = NULL
  meta$publication_year = NULL
  progress = ClimMobTools:::.project_progress(x)
  tl = getTraitList(wide, c("_pos", "_neg"))
  bbox = ClimMobTools:::.get_trial_coordinates(x, return = "bbox")
  list(wide = df_json(wide),
       long = df_json(long),
       untidy = df_json(untidy),
       block_data = if (is.character(blocks)) list(error = blocks) else df_json(blocks),
       measured_traits = df_json(traits),
       tricot_ranks = df_json(ranks),
       variables = if (is.character(vars)) list(error = vars) else vars,
       metadata = meta,
       bbox = bbox,
       progress = list(submissions = df_json(progress$submissions),
                       enumerators = df_json(progress$enumerators)),
       trait_list = lapply(tl, function(t) {
         list(keep = unname(t$keep), string = t$string, trait = t$trait,
              trait_label = t$trait_label)
       }))
}

ref = list()
ref$meta = list(ClimMobTools = as.character(packageVersion("ClimMobTools", lib.loc = lib)),
                commit = commit,
                PlackettLuce = as.character(packageVersion("PlackettLuce")),
                sf = as.character(packageVersion("sf")),
                GEOS = unname(sf::sf_extSoftVersion()["GEOS"]),
                R = R.version.string)

ref$simulated = project_outputs(file.path(fixtures, "simulated-maize.json"))
ref$edge = project_outputs(edge_file)

# ---- rankTricot -----------------------------------------------------------
x = read_cm(edge_file)
wide = as.data.frame(x)
items = c("package_item_A", "package_item_B", "package_item_C")
R1 = suppressWarnings(rankTricot(wide, items, c("vegetative_germination_pos",
                                                "vegetative_germination_neg")))
R2 = suppressWarnings(rankTricot(wide, items, c("vegetative_germination_pos",
                                                "vegetative_germination_neg"),
                                 validate.rankings = TRUE))
keep = !is.na(wide$agronomicperformance_overall_pos) &
  !is.na(wide$agronomicperformance_item_A_vs_local)
wl = wide[keep, ]
G = rankTricot(wl, items, c("agronomicperformance_overall_pos",
                            "agronomicperformance_overall_neg"),
               group = TRUE,
               additional.rank = wl[c("agronomicperformance_item_A_vs_local",
                                      "agronomicperformance_item_B_vs_local",
                                      "agronomicperformance_item_C_vs_local")])
Gr = unclass(as.rankings(G))
ref$rankTricot = list(
  plain = list(items = colnames(unclass(R1)), matrix = unname(unclass(R1))),
  validated = list(items = colnames(unclass(R2)), matrix = unname(unclass(R2))),
  grouped = list(items = colnames(Gr), matrix = unname(Gr),
                 index = as.integer(attr(G, "index")),
                 n = nrow(wl))
)

# ---- randomise ------------------------------------------------------------
designs = list(
  list(seed = 1, npackages = 30, itemnames = paste0("Var", 1:6), ncomp = 3),
  list(seed = 2, npackages = 10, itemnames = paste0("Var", 1:4), ncomp = 3),
  list(seed = 3, npackages = 60, itemnames = paste0("Var", 1:6), ncomp = 3),
  list(seed = 4, npackages = 40, itemnames = paste0("Var", 1:10), ncomp = 3),
  list(seed = 5, npackages = 20, itemnames = paste0("Var", 1:10), ncomp = 5),
  list(seed = 6, npackages = 20, itemnames = c("a", "b", "c", "d", "e"), ncomp = 3,
       availability = c(5, 8, 50, 50, 50)),
  list(seed = 7, npackages = 15, itemnames = paste0("Var", 1:5), ncomp = 3),
  list(seed = 8, npackages = 60, itemnames = paste0("V", 1:12), ncomp = 3),
  list(seed = 9, npackages = 30, itemnames = c("a", "b", "c", "d", "e"), ncomp = 3,
       props = c(2, 1, 1, 1, 1)),
  list(seed = 10, npackages = 12, itemnames = paste0("V", 1:4), ncomp = 2),
  list(seed = 11, npackages = 25, itemnames = paste0("V", 1:7), ncomp = 3, polish = TRUE),
  list(seed = 12, npackages = 18, itemnames = paste0("V", 1:6), ncomp = 3, schedule = FALSE),
  list(seed = 13, npackages = 10, itemnames = c("a", "b", "c", "d"), ncomp = 3,
       availability = c(2, 10, 10, 10)),
  list(seed = 14, npackages = 100, itemnames = paste0("G", 1:20), ncomp = 3)
)
ref$randomise = lapply(designs, function(d) {
  seed = d$seed
  d$seed = NULL
  set.seed(seed)
  w = NULL
  out = withCallingHandlers(do.call(randomise, d),
                            warning = function(m) {
                              w <<- conditionMessage(m)
                              invokeRestart("muffleWarning")
                            })
  list(args = c(list(seed = seed), d), design = df_json(out),
       warning = if (is.null(w)) NA else w)
})
ref$smart_round = list(
  list(x = c(2.5, 2.5, 3.2, 1.8), y = ClimMobTools:::.smart.round(c(2.5, 2.5, 3.2, 1.8))),
  list(x = c(10, 10, 10) / 3, y = ClimMobTools:::.smart.round(c(10, 10, 10) / 3)),
  list(x = c(0.4, 0.4, 0.4, 0.4, 0.4), y = ClimMobTools:::.smart.round(rep(0.4, 5)))
)

# ---- rmGeoIdentity --------------------------------------------------------
xy = matrix(c(11.097799, 60.801090,
              NA, NA,
              11.161298, 60.804199,
              11.254428, 60.822457,
              11.254428, NA,
              -1.5, 7.2),
            ncol = 2, byrow = TRUE)
geo = list(
  list(seed = 99, dist = 0.015, nQuadSegs = 2L),
  list(seed = 1, dist = 0.015, nQuadSegs = 2L),
  list(seed = 7, dist = 0.05, nQuadSegs = 4L),
  list(seed = 3, dist = 0.01, nQuadSegs = 1L)
)
ref$rmGeoIdentity = list(
  xy = xy,
  runs = lapply(geo, function(g) {
    r = rmGeoIdentity(xy, dist = g$dist, nQuadSegs = g$nQuadSegs, seed = g$seed)
    list(args = g, long = r$long, lat = r$lat)
  }),
  buffer = lapply(c(1L, 2L, 4L), function(q) {
    b = st_buffer(st_sfc(st_point(c(11.097799, 60.801090))), dist = 0.015, nQuadSegs = q)
    cc = st_coordinates(b)
    list(nQuadSegs = q, x = unname(cc[, "X"]), y = unname(cc[, "Y"]))
  })
)

# ---- small helpers --------------------------------------------------------
ref$helpers = list(
  title_case = ClimMobTools:::.title_case(c("prefer not to respond", "éclair à ñu b",
                                            "two  spaces", "x")),
  set_url = c(ClimMobTools:::.set_url("climmob3", "readProjects?Apikey="),
              ClimMobTools:::.set_url("AVISA", "v1"),
              ClimMobTools:::.set_url("1000farms", "v1"),
              ClimMobTools:::.set_url("http://localhost:8000", "v1")),
  format = c(format(0.6904), format(35.5217), format(1500), format(24), format(1e5),
             format(123456), format(0.0001), format(1/3), format(-2.5), format(100000L),
             format(1e-20), format(123456789.123)),
  as_character = c(as.character(0.6904), as.character(1e5), as.character(1/3),
                   as.character(24), as.character(0.0001), as.character(123456789.123),
                   as.character(1e15), as.character(-0.5))
)

writeLines(jsonlite::toJSON(ref, auto_unbox = TRUE, null = "null", na = "null",
                            digits = NA, pretty = FALSE),
           file.path(fixtures, "r_reference.json"), useBytes = TRUE)
message("wrote ", file.path(fixtures, "r_reference.json"))

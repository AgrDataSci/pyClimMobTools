"""pyClimMobTools: API client for the ClimMob platform in Python.

A port of the R package ClimMobTools by Kauê de Sousa, Jacob van Etten and
Brandon Madriz. It downloads ClimMob project data, exports tidy tables for
analysis and data publication, designs tricot trials and protects the
location of participants.
"""
from ._api import ClimMobError, TryError, options
from .cmlist import CM_list, as_data_frame
from .design import randomise, randomize
from .export import (exportBlockData, exportMeasuredTraits, exportTricotRanks,
                     exportTrialMetadata, exportVariablesDescription)
from .geo import rmGeoIdentity
from .get import getDataCM, getProjectProgress, getProjectsCM, getSurvey
from .rankings import getTraitList, rankTricot

__version__ = "1.9.0.0"

__all__ = [
    "getDataCM", "getProjectsCM", "getProjectProgress", "getSurvey", "getTraitList",
    "as_data_frame", "CM_list", "exportBlockData", "exportMeasuredTraits",
    "exportTricotRanks", "exportTrialMetadata", "exportVariablesDescription",
    "randomize", "randomise", "rankTricot", "rmGeoIdentity", "options", "TryError",
    "ClimMobError",
]

"""Buttons that link to the feature of another part (owner rule: a feature lives in one part
only; the others link to it): the button shows the owner's inputs and runs the owner's
function, so there is one implementation."""

from __future__ import annotations

import pytest

from saengine import features

# The duplicates of built features found by the shallow-features scan (batch 0), each wired to
# the one implementation.
EXPECTED = {
    "architectureEnvironment.thermalComfort": "studiesEnvironment.thermalComfort",
    "architectureEnvironment.windExposure": "settingsHazard.windExposure",
    "bimAdditionsConnections.edgeDistance": "femDesignConnections.edgeDistance",
    "bimAdditionsConnections.embedPlate": "femDesignConnections.embedPlate",
    "bimFabrication.couplers": "objRebar.couplers",
    "bimQa.hardClashCheck": "planPlanCoordination.hardClash",
    "bimQa.softClashCheck": "planPlanCoordination.softClash",
    "bimQuantities.materialTakeoff": "documentsSchedules.materialTakeoff",
    "bimQuantities.rebarWeight": "femDetailing.rebarWeight",
    "bimSummaryCarbonCost.costTotals": "memberData.costTotals",
    "bimSummaryCompliance.daylightFactor": "architectureEnvironment.daylightFactor",
    "bimSummaryCompliance.fireCompartment": "architectureChecks.fireCompartment",
    "femDesignConnections.anchorBolt": "foundationsSpecial.anchorBolts",
    "femDesignConnections.momentConnection": "bimAdditionsConnections.momentConnection",
    "femDesignConnections.shearKey": "objWalls.shearKey",
    "femDesignConnections.spliceConnection": "bimAdditionsConnections.spliceConnection",
    "femDesignOptimisation.slendernessLimit": "planMembersBracing.slendernessLimit",
    "femDesignSeismicDetailing.couplingBeam": "objWalls.couplingBeams",
    "femModelDiaphragms.partialFixity": "planMembersReleases.partialFixity",
    "mepBrowser.pressureDrops": "mepPlumbing.pressureDropCalc",
    "mepClash.clashReport": "bim3dInterference.clashReport",
    "mepCoordinationPenetrations.conflictCheck": "bimAdditionsOpenings.conflictCheck",
    "mepCoordinationSequencing.crewAllocation": "boqSchedule.crewAllocation",
    "mepFire.fireCompartments": "architectureChecks.fireCompartment",
    "mepLighting.daylightFactor": "architectureEnvironment.daylightFactor",
    "mepPlumbingQuality.boosterSet": "mepPlumbingDesign.boosterSet",
    "mepSmoke.egressWidthCheck": "architectureChecks.egressWidth",
    "mepSystemsBalancing.pressureDrop": "mepPlumbing.pressureDropCalc",
    "mepSystemsZoning.areaSchedule": "architectureChecks.areaSchedule",
    "settingsCodeLibraries.weldTypes": "objectsBoltsWelds.weldType",
    "settingsCodeValuesAnchorage.hookExtension": "objRebar.hookExtension",
    "settingsCodeValuesAnchorage.lapLength": "objRebar.lapLengths",
    "settingsFoundationPiles.drivenPile": "foundationsPiles.drivenPile",
    "settingsFoundationPiles.pileSpacing": "foundationsPiles.pileSpacing",
    "settingsLoadsLiveTables.equipmentLoad": "planLoads.equipmentLoad",
    "studiesSite.slopeMap": "soilSite.slopeMap",
    "studiesVerification.meshConvergence": "femMesh.meshConvergence",
}


def test_the_duplicates_link_to_their_owner() -> None:
    features.load_all()
    for button, owner in EXPECTED.items():
        assert features.LINKS.get(button) == owner, button
        linked, real = features.REGISTRY[button], features.REGISTRY[owner]
        # One set of inputs, the owner's; the button keeps its own part and title.
        assert linked.fields == real.fields, button
        assert linked.requires_project == real.requires_project, button
        assert linked.id == button and linked.part
    # A link never points at another link.
    assert not set(features.LINKS.values()) & set(features.LINKS)


@pytest.mark.parametrize("button", sorted(EXPECTED))
def test_a_link_runs_the_owner(button: str) -> None:
    mine = features.run(button, None, {})
    theirs = features.run(EXPECTED[button], None, {})
    assert mine["summary"] == theirs["summary"]
    assert mine["problems"] == theirs["problems"]
    if not mine["problems"]:
        assert mine["notes"][-1].startswith("Linked button: this runs ")


def test_the_index_loads_a_link_from_its_own_module() -> None:
    index = features.module_index()
    assert index["mepClash.clashReport"] == "saengine.features.mep_clash"
    assert index["bimQa.hardClashCheck"] == "saengine.features.bim_qa"


def test_a_link_to_itself_is_refused() -> None:
    with pytest.raises(ValueError):
        features.link("test.selfLink", "Self", part="bim", to="test.selfLink")

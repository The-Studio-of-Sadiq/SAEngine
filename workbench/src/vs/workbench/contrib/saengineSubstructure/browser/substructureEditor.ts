/*---------------------------------------------------------------------------------------------
 *  Copyright (c) SAEngine contributors. All rights reserved.
 *  Licensed under the AGPL-3.0-only license. See LICENSE in the repository root for license information.
 *--------------------------------------------------------------------------------------------*/

import '../../saengineLibrary/browser/media/modelEditors.css';
import './media/substructureEditor.css';
import { $, addDisposableListener, append, clearNode, Dimension, EventType, getWindow, isHTMLInputElement } from '../../../../base/browser/dom.js';
import { Button } from '../../../../base/browser/ui/button/button.js';
import { Action, IAction, Separator, toAction } from '../../../../base/common/actions.js';
import { RunOnceScheduler } from '../../../../base/common/async.js';
import { VSBuffer } from '../../../../base/common/buffer.js';
import { CancellationToken } from '../../../../base/common/cancellation.js';
import { Codicon } from '../../../../base/common/codicons.js';
import { DisposableStore } from '../../../../base/common/lifecycle.js';
import { dirname, joinPath } from '../../../../base/common/resources.js';
import { ThemeIcon } from '../../../../base/common/themables.js';
import { URI } from '../../../../base/common/uri.js';
import { ITextModel } from '../../../../editor/common/model.js';
import { ITextModelService } from '../../../../editor/common/services/resolverService.js';
import { localize } from '../../../../nls.js';
import { CommandsRegistry, ICommandService } from '../../../../platform/commands/common/commands.js';
import { IConfigurationService } from '../../../../platform/configuration/common/configuration.js';
import { IEditorOptions } from '../../../../platform/editor/common/editor.js';
import { IFileService } from '../../../../platform/files/common/files.js';
import { IInstantiationService } from '../../../../platform/instantiation/common/instantiation.js';
import { IDialogService } from '../../../../platform/dialogs/common/dialogs.js';
import { INotificationService, Severity } from '../../../../platform/notification/common/notification.js';
import { IStorageService } from '../../../../platform/storage/common/storage.js';
import { ITelemetryService } from '../../../../platform/telemetry/common/telemetry.js';
import { defaultButtonStyles } from '../../../../platform/theme/browser/defaultStyles.js';
import { IThemeService } from '../../../../platform/theme/common/themeService.js';
import { EditorPane } from '../../../browser/parts/editor/editorPane.js';
import { DEFAULT_EDITOR_ASSOCIATION, IEditorOpenContext } from '../../../common/editor.js';
import { IEditorGroup } from '../../../services/editor/common/editorGroupsService.js';
import { IEditorService } from '../../../services/editor/common/editorService.js';
import { DEVELOPER_MODE_SETTING } from '../../../services/saengineProject/common/developerMode.js';
import { partById } from '../../../services/saengineProject/common/saengineProject.js';
import { confirmDelete } from '../../../services/saengineProject/common/confirmDelete.js';
import { appendPropertyHeading, appendPropertyNote, appendPropertyRow, EditorFrame, IEditorFrameStatus } from '../../saengineProject/browser/editorFrame.js';
import { RibbonSegmentedModel } from '../../saengineRibbon/browser/ribbonControls.js';
import { convertTableCells, convertTextNodes } from '../../saengineProject/browser/displayUnitsTable.js';
import { displayUnit } from '../../../services/saengineProject/common/displayUnits.js';
import { fieldPlaceholder, fieldUnitLabel, formatField, formatNumber, IFieldSpec, parseField } from '../../saengineSoil/browser/soilDocument.js';
import {
	addPiles, applyPileLayout, applyProposal, capPileType, connectGradeBeams, DEFAULT_SPACING_FACTOR, deletePiles, formatSpacings, foundationOf, gridLines, IPile, intersectionsInBox, makePileCap, MIN_SPACING_FACTOR, movePiles, newPileGrid, parseSpacings, PILE_GROUPS, pileAt, pileCaps, pilesInBox, placePileGroup, refitCap, setCapPileType, snapPoint, tied, formatPileBars, formatPileTies, minimumMesh, parsePileBars, parsePileTies, carriedAlready, checkStateText, otherChecks, otherChecksText, otherResults, checkSubstructure, documentSignatures, defaultFoundingLevel, EMPTY_CONTEXT, formatMesh, formatUtilisation, foundationCenter, foundationOutlines, foundationSize, foundationTypeLabel, FOUNDATION_TYPES, FoundationType, governingCheck, IColumnBase, IFoundation, IFoundationResult, IPileType, ISiteContext, ISiteTexts,
	ISizingProposal, ISubstructure, ISubstructureCheck, ISubstructureMigration, ISubstructureProblem, ISubstructureReport, ISubstructureRequest, IRetainingWall, ITieBeam, importFoundations, maxPressure, MESH_KEYS, MeshKey, newFooting, newPileCap, newPileType, newRaft, newRetainingWall, newTieBeam, parseIdList, parseMesh, parseSubstructure, PILE_FACTOR_OF_SAFETY, pileFactorsUsed, PILE_KINDS, PILE_LAYOUTS,
	EXCAVATION_SUPPORTS, ExcavationSupport, excavationSupportLabel, IAdjoiningStructure, IExcavation, IExcavationLoad, IFormwork, newExcavation, newFormwork,
	EMBEDDED_WALL_TYPES, EmbeddedWallType, embeddedWallTypeLabel, IExcavationStage, IWallSupport,
	formatSectionPoints, ISlope, ISlopeNail, ISlopeResult, ISlopeSoil, ISlopeStratum, ISlopeSurcharge, newSlope, parseSectionPoints, SLOPE_METHODS, SlopeMethod, slopeMethodLabel,
	IMachineFoundation, MACHINE_KINDS, MACHINE_SPRINGS, MachineKind, machineKindLabel, MachineSpring, machineSpringLabel, newMachineFoundation,
	errorSummary, formatTestCurve, IPileLoadTest, newLoadTest, parseTestCurve, pilePlacementLabel, PILE_PLACEMENTS, PILE_TEST_KINDS, PILE_TEST_STAGES, pileTestKindLabel, pileTestStageLabel, pileFixityLabel, PILE_FIXITIES, pileShapeLabel, PILE_SHAPES, FOOTING_SECTIONS, FootingSection, footingSectionLabel, ISubstructureDesign, newGroundSlab, pileKindLabel, Point, proposalFor, RAFT_MESH_SIZE, readSiteContext, readSizingProposal, readSubstructureReport, serializeSubstructure, SUBSTRUCTURE_ENSURE_COMMAND, SUBSTRUCTURE_MIGRATE_COMMAND, SUBSTRUCTURE_REPORT_COMMAND, SUBSTRUCTURE_REPORT_FILE, SUBSTRUCTURE_SIZE_COMMAND, SUBSTRUCTURE_SUMMARY_FILE, substructureCheckState, substructureSummary, substructureSummaryFile, foundationSignature, ISubstructureCheckState, tieBeamSignature, uncoveredBases, uncoveredColumns, utilisationBand,
} from './substructureDocument.js';
import { SubstructureEditorInput } from './substructureEditorInput.js';
import { svg } from '../../saengineSoil/browser/soilLog.js';
import { HEAT_STEPS, IPlanDrawing, renderPlan, renderRaftHeatMap } from './substructurePlan.js';
import { defaultCodeName } from '../../../services/saengineProject/common/activeCodePack.js';

type View = 'plan' | 'data' | 'results';

/** What a click on the plan does: select (and drag piles), place piles, or draw grade beams. */
type Tool = 'select' | 'pile' | 'beam';

/** The snap reach on the plan [px]. */
const SNAP_PX = 14;
/** How far the pointer moves before a press is a drag [px]. */
const DRAG_PX = 4;

const VIEWS: readonly { readonly view: View; readonly label: string; readonly icon: ThemeIcon }[] = [
	{ view: 'plan', label: localize('sub.viewPlan', "Plan"), icon: Codicon.symbolStructure },
	{ view: 'data', label: localize('sub.viewData', "Data"), icon: Codicon.table },
	{ view: 'results', label: localize('sub.viewResults', "Results"), icon: Codicon.graphLine },
];

/** The backend's check of footings overlapping in plan (report.mark_overlaps). */
const CLEARANCE_CHECK = 'Clear of the other footings';

/** Notes as sentences: each starts with a capital and ends with a full stop (N-U12). */
function sentences(notes: readonly string[]): string {
	return notes.map(n => n.trim()).filter(Boolean).map(n => {
		const text = n.charAt(0).toUpperCase() + n.slice(1);
		return /[.!?)]$/.test(text) ? text : `${text}.`;
	}).join(' ');
}

/** Restart Engine (saengineFem's runAll): stops the Python backend; the next request starts a new one. */
const RESTART_ENGINE_COMMAND = 'saengine.restartEngine';

/** The state of the design report: not asked yet, being computed, computed, or no backend / failed. */
type ReportState = 'idle' | 'computing' | 'ok' | 'missing' | 'error';

/** The parts the plan is drawn against, by the key of {@link ISiteTexts}. */
const SITE_PARTS: readonly (readonly [keyof ISiteTexts, string])[] = [
	['bim', 'bim'], ['objects', 'objects'], ['floorPlan', 'floorPlan'], ['settings', 'settings'], ['soil', 'soil'], ['materials', 'materials'],
];

const MM = localize('sub.unit.mm', "mm");
const M = localize('sub.unit.m', "m");

const F = {
	id: { key: 'id', label: localize('sub.f.id', "ID"), kind: 'text', required: true, width: 64 },
	x: { key: 'x', label: 'X', unit: M, kind: 'length', title: localize('sub.f.xTitle', "Plan position of the centre; the columns' centroid when empty") },
	y: { key: 'y', label: 'Y', unit: M, kind: 'length', title: localize('sub.f.yTitle', "Plan position of the centre; the columns' centroid when empty") },
	rotation: { key: 'rotation', label: localize('sub.f.rotation', "Rotation"), unit: '°', kind: 'number' },
	length: { key: 'length', label: localize('sub.f.length', "Length"), unit: MM, kind: 'number', min: 1, title: localize('sub.f.lengthTitle', "Plan dimension along the local x axis"), width: 72 },
	width: { key: 'width', label: localize('sub.f.width', "Width"), unit: MM, kind: 'number', min: 1, title: localize('sub.f.widthTitle', "Plan dimension along the local y axis"), width: 72 },
	thickness: { key: 'thickness', label: localize('sub.f.thickness', "Thickness"), unit: MM, kind: 'number', min: 1, width: 72 },
	foundingLevel: { key: 'foundingLevel', label: localize('sub.f.foundingLevel', "Founding level"), unit: M, kind: 'length', title: localize('sub.f.foundingTitle', "Underside of the foundation on the project datum; ground level − 2.0 m when empty"), width: 84 },
	cover: { key: 'cover', label: localize('sub.f.cover', "Cover"), unit: MM, kind: 'number', min: 20, max: 200 },
	note: { key: 'note', label: localize('sub.f.note', "Note"), kind: 'text' },
	diameter: { key: 'diameter', label: localize('sub.f.diameter', "Diameter"), unit: MM, kind: 'number', min: 1, required: true, width: 80, title: localize('sub.f.diameterTitle', "The diameter; square driven precast piles: the side of the square") },
	pileLength: { key: 'length', label: localize('sub.f.pileLength', "Length"), unit: M, kind: 'length', min: 0.001, required: true, width: 72 },
	fixityDepth: { key: 'fixityDepth', label: localize('sub.f.fixityDepth', "Depth to fixity"), unit: M, kind: 'length', min: 0.001, title: localize('sub.f.fixityDepthTitle', "Below the pile head, where the pile acts as fixed against the lateral load, from the geotechnical report. Empty: 1.4 R of the Winkler springs at the nearest borehole (without a soil report: axial force only)."), width: 80 },
	tipDiameter: { key: 'tipDiameter', label: localize('sub.f.tipDiameter', "Tip Ø"), unit: MM, kind: 'number', min: 1, title: localize('sub.f.tipDiameterTitle', "Driven cast-in-place piles tapered to the tip: the tip's diameter. Empty: uniform."), width: 72 },
	reinforcedLength: { key: 'reinforcedLength', label: localize('sub.f.reinforcedLength', "Cage length"), unit: M, kind: 'length', min: 0.001, title: localize('sub.f.reinforcedLengthTitle', "Length of the longitudinal bars below the cut-off. Empty: the full length of the pile."), width: 80 },
	casingDepth: { key: 'casingDepth', label: localize('sub.f.casingDepth', "Temporary casing"), unit: M, kind: 'length', min: 0.001, title: localize('sub.f.casingDepthTitle', "Bored piles: depth of the temporary casing below the cut-off; the cage runs past it by the code pack's length."), width: 80 },
	unbracedLength: { key: 'unbracedLength', label: localize('sub.f.unbracedLength', "Unbraced length"), unit: M, kind: 'length', min: 0.001, title: localize('sub.f.unbracedLengthTitle', "Length below the cap standing in air or water, in scour, or in soil that cannot support it: designed as a column. Weak soil below the code pack's cu limit is found from the soil report."), width: 80 },
	lateralDeflection: { key: 'lateralDeflection', label: localize('sub.f.lateralDeflection', "Head deflection"), unit: MM, kind: 'number', min: 0.1, title: localize('sub.f.lateralDeflectionTitle', "The allowable lateral movement of the pile head (the structure's performance requirement). Empty: the code pack's."), width: 80 },
	testId: { key: 'id', label: localize('sub.f.testId', "Test"), kind: 'text', required: true, width: 64 },
	testCurve: { key: 'points', label: localize('sub.f.testCurve', "Curve (load kN, movement mm; ...)"), kind: 'text', title: localize('sub.f.testCurveTitle', "The load and the head movement at each stage of loading, e.g. 0 0; 500 2.1; 1000 4.8"), width: 320 },
	breakLoad: { key: 'breakLoad', label: localize('sub.f.breakLoad', "Clear break"), unit: localize('sub.unit.kn', "kN"), kind: 'number', min: 0.001, title: localize('sub.f.breakLoadTitle', "Uplift tests: the load at which the curve shows a clear break. Empty: none seen."), width: 80 },
	bulbDiameter: { key: 'bulbDiameter', label: localize('sub.f.bulbDiameter', "Bulb Ø"), unit: MM, kind: 'number', min: 1, title: localize('sub.f.bulbDiameterTitle', "Under-reamed piles: the bulb's diameter (its share of the settlement criterion)."), width: 72 },
	downdragDepth: { key: 'downdragDepth', label: localize('sub.f.downdragDepth', "Settling soil to"), unit: M, kind: 'length', min: 0.001, title: localize('sub.f.downdragDepthTitle', "Depth below the ground down to which the soil settles round the piles. Empty: the fill, organic and soft layers of the soil report from the top.") },
	swellingDepth: { key: 'swellingDepth', label: localize('sub.f.swellingDepth', "Swelling zone to"), unit: M, kind: 'length', min: 0.001, title: localize('sub.f.swellingDepthTitle', "Depth below the ground of the zone of seasonal moisture change in expansive soil. Empty: the layers whose samples the soil report finds expansive.") },
	level: { key: 'level', label: localize('sub.f.level', "Level"), unit: M, kind: 'length', title: localize('sub.f.levelTitle', "Top of the tie beam; the foundations' top when empty"), width: 72 },
	pileCompression: { key: 'pileCompression', label: localize('sub.f.fsCompression', "FS pile compression"), kind: 'number', min: 1, max: 10, title: localize('sub.f.fsCompressionTitle', "{0} Part 6 Table 6.3.10a: 2.5 for a permanent structure under normal control. Sec 3.10.1.18 (bored piles: Sec 3.10.4.10) asks at least 3.0 unless the design rests on a load test at the site (then 2.0): the design raises a smaller value.", defaultCodeName()) },
	pileUplift: { key: 'pileUplift', label: localize('sub.f.fsUplift', "FS pile uplift"), kind: 'number', min: 1, max: 10, title: localize('sub.f.fsTitle', "{0} Part 6 Table 6.3.10a: 2.5 for a permanent structure under normal control", defaultCodeName()) },
	bearing: { key: 'bearing', label: localize('sub.f.fsBearing', "FS bearing"), kind: 'number', min: 1, max: 10, title: localize('sub.f.fsBearingTitle', "Factor of safety on the bearing capacity of footings and rafts; the soil report's when empty") },
	raftMeshSize: { key: 'raftMeshSize', label: localize('sub.f.raftMesh', "Raft mesh size"), unit: MM, kind: 'number', min: 100, max: 5000 },
	slopeDistance: { key: 'slopeDistance', label: localize('sub.f.slopeDistance', "Distance to a slope face"), unit: MM, kind: 'number', min: 1, title: localize('sub.f.slopeDistanceTitle', "A footing on or near a slope: horizontal distance from its centre to the sloping surface at its base level, checked against the code pack's least multiple of its width. Empty: level ground.") },
	wallLengthHeight: { key: 'wallLengthHeight', label: localize('sub.f.wallLengthHeight', "Load bearing walls L/H"), kind: 'number', min: 0.1, title: localize('sub.f.wallLengthHeightTitle', "Length of the deflected part of the wall over its height, for the settlement limits of load bearing walls (interpolated); 2 when empty") },
	edgeThickness: { key: 'edgeThickness', label: localize('sub.f.edgeThickness', "Edge thickness"), unit: MM, kind: 'number', min: 1, title: localize('sub.f.edgeThicknessTitle', "Sloped: the thickness at the edges; stepped: the lower step's thickness") },
	topLength: { key: 'topLength', label: localize('sub.f.topLength', "Top length"), unit: MM, kind: 'number', min: 1, title: localize('sub.f.topLengthTitle', "Along the local x: the flat top round the column (sloped) or the upper step (stepped)") },
	topWidth: { key: 'topWidth', label: localize('sub.f.topWidth', "Top width"), unit: MM, kind: 'number', min: 1, title: localize('sub.f.topWidthTitle', "Along the local y: the flat top or the upper step") },
	slabThickness: { key: 'thickness', label: localize('sub.f.slabThickness', "Thickness"), unit: MM, kind: 'number', min: 50, required: true, width: 72 },
	uniformLoad: { key: 'uniformLoad', label: localize('sub.f.uniformLoad', "Floor load"), unit: localize('sub.unit.kpa', "kPa"), kind: 'number', min: 0, width: 72 },
	pointLoad: { key: 'pointLoad', label: localize('sub.f.pointLoad', "Post load"), unit: localize('sub.unit.kn', "kN"), kind: 'number', min: 0, title: localize('sub.f.pointLoadTitle', "The largest post, rack-leg or wheel load (service)"), width: 72 },
	contactSide: { key: 'contactSide', label: localize('sub.f.contactSide', "Contact side"), unit: MM, kind: 'number', min: 10, title: localize('sub.f.contactSideTitle', "Side of the square base plate or tyre print"), width: 72 },
	subgradeModulus: { key: 'subgradeModulus', label: localize('sub.f.subgradeK', "k"), unit: localize('sub.unit.knm3', "kN/m³"), kind: 'number', min: 1, title: localize('sub.f.subgradeKTitle', "Modulus of subgrade reaction of the compacted sub-base; the design's subgrade modulus when empty"), width: 80 },
	springs: { key: 'springs', label: localize('sub.f.springs', "Subgrade modulus ks"), unit: localize('sub.unit.knm3', "kN/m³"), kind: 'number', min: 0.001, title: localize('sub.f.springsTitle', "The raft's springs; the soil report's ks when empty") },
	pileX: { key: 'x', label: 'X', unit: M, kind: 'length', required: true, title: localize('sub.f.pileXTitle', "Plan position of the pile's centre") },
	pileY: { key: 'y', label: 'Y', unit: M, kind: 'length', required: true, title: localize('sub.f.pileYTitle', "Plan position of the pile's centre") },
	originX: { key: 'originX', label: localize('sub.f.originX', "Origin X"), unit: M, kind: 'length', title: localize('sub.f.originTitle', "Plan position of the pile grid's origin (its first lines' crossing)") },
	originY: { key: 'originY', label: localize('sub.f.originY', "Origin Y"), unit: M, kind: 'length', title: localize('sub.f.originTitle', "Plan position of the pile grid's origin (its first lines' crossing)") },
	spacingFactor: { key: 'spacingFactor', label: localize('sub.f.spacingFactor', "Spacing k"), unit: '× D', kind: 'number', min: MIN_SPACING_FACTOR, max: 10, title: localize('sub.f.spacingFactorTitle', "Pile group spacing s = k · D centre to centre; {0} Part 6 Secs 3.10.1.19 and 3.10.1.30: at least 2.5 D and 750 mm, 3 D for friction piles", defaultCodeName()) },
} satisfies { [key: string]: IFieldSpec };

/**
 * The substructure (`09 Substructure/substructure.json`) on the shared editor frame. The Plan
 * view draws the base level of the building (grid, column bases, boreholes) with the
 * foundations to scale, their piles and the tie beams; columns and foundations are picked there
 * and edited in the properties panel. The Data view lists the foundations, pile types and tie
 * beams as tables, and the Results view shows the backend's design report: the governing check
 * and utilisation of each foundation, the pile capacities and loads, and a raft's contact
 * pressure and settlement. The JSON text model stays the document: every edit is one undoable
 * text edit, so save, dirty state and undo come from the text file.
 */
export class SubstructureEditor extends EditorPane {

	static readonly ID = SubstructureEditorInput.EDITOR_ID;

	private frame!: EditorFrame;
	private viewElement!: HTMLElement;
	private viewControl!: RibbonSegmentedModel;

	private model: ITextModel | undefined;
	private document: ISubstructure | undefined;
	private parseError: string | undefined;
	private problems: ISubstructureProblem[] = [];
	private context: ISiteContext = EMPTY_CONTEXT;
	private applying = false;
	private view: View = 'plan';

	private selectedFoundations: number[] = [];
	private selectedColumns = new Set<string>();
	private selectedTieBeam: number | undefined;
	private selectedPiles = new Set<string>();
	/** The pile grid is shown in the properties. */
	private gridSelected = false;

	private tool: Tool = 'select';
	/** The pile type the pile tools place (the first one when not chosen). */
	private placeType: string | undefined;
	private groupCount = 4;
	private spacingFactor = DEFAULT_SPACING_FACTOR;
	/** The first end of a grade beam being drawn: a foundation id. */
	private beamStart: string | undefined;
	private drawing: IPlanDrawing | undefined;
	private overlay: SVGGElement | undefined;
	private press: { readonly x: number; readonly y: number; readonly mode: 'move' | 'box' | 'place' | 'click'; readonly pile?: string; moved: boolean; readonly add: boolean; readonly target: Element | null } | undefined;

	private report: ISubstructureReport | undefined;
	private reportState: ReportState = 'idle';
	private reportError: string | undefined;
	private reportVersion = 0;
	/**
	 * The signatures of the foundations and tie beams of the saved file the report was checked
	 * for (see documentSignatures): a result whose foundation has changed since is stale, never
	 * shown as the new one's checks.
	 */
	private checkedFor: Map<string, string> | undefined;
	/** Counts the changes of the other parts and the analysis results; the report records the one it read. */
	private siteVersion = 0;
	private checkedSiteVersion = 0;
	private proposal: ISizingProposal | undefined;
	private raftQuantity: 'pressure' | 'settlement' = 'pressure';
	private readonly groupIntState = {
		capId: '',
		borehole: '',
		nx: 3,
		ny: 3,
		spacingMm: 1800,
		diameterMm: 600,
		lengthM: 18,
		totalLoadKn: 4500,
		mxKnm: 0,
		myKnm: 0,
		soilModulusMpa: 30,
		capStiffness: 'rigid' as 'rigid' | 'flexible',
		pileModulusMpa: 25000,
	};
	private groupIntResult: Record<string, unknown> | undefined;
	private groupIntBusy = false;
	private groupIntError: string | undefined;
	private groupIntSection: HTMLElement | undefined;

	private readonly piledRaftState = {
		raftId: '',
		borehole: '',
		raftBM: 12,
		raftLM: 15,
		raftThicknessMm: 800,
		foundingDepthM: 2.0,
		totalLoadKn: 18000,
		nx: 4,
		ny: 4,
		spacingMm: 3000,
		diameterMm: 600,
		lengthM: 18,
		soilModulusMpa: 30,
		concreteFcMpa: 30,
		springModel: 'loadTransfer' as 'loadTransfer' | 'elastic',
		targetPileSharePct: 60,
	};
	private piledRaftResult: Record<string, unknown> | undefined;
	private piledRaftBusy = false;
	private piledRaftError: string | undefined;
	private piledRaftSection: HTMLElement | undefined;

	private readonly busy = new Set<string>();
	private actionsKey: string | undefined;
	private lastSize = '';

	private readonly inputs = new Map<string, HTMLElement>();
	/** The rows of the foundations in the view's tables, by foundation index. */
	private readonly foundationRows = new Map<HTMLElement, number>();
	private readonly propertyInputs = new Map<string, HTMLElement>();
	private propertiesFor: { document: ISubstructure | undefined; selection: string } | undefined;
	private renderingProperties = false;

	private readonly inputDisposables = this._register(new DisposableStore());
	private readonly siteDisposables = this._register(new DisposableStore());
	private readonly viewDisposables = this._register(new DisposableStore());
	private readonly propertiesDisposables = this._register(new DisposableStore());
	private readonly siteModels = new Map<keyof ISiteTexts, ITextModel>();
	private readonly commitScheduler = this._register(new RunOnceScheduler(() => this.commit(), 300));
	private readonly reportScheduler = this._register(new RunOnceScheduler(() => void this.computeReport(), 1200));
	private readonly siteScheduler = this._register(new RunOnceScheduler(() => this.readSite(), 300));
	private readonly layoutScheduler = this._register(new RunOnceScheduler(() => this.onMainResized(), 50));

	private readonly addFootingAction = this._register(new Action('saengine.substructure.addFooting', localize('sub.addFooting', "Add Footing under the Selected Columns"), ThemeIcon.asClassName(Codicon.add), true, async () => this.addFootings()));
	private readonly addPileCapAction = this._register(new Action('saengine.substructure.addPileCap', localize('sub.addPileCap', "Add Pile Cap under the Selected Columns"), ThemeIcon.asClassName(Codicon.circleLargeOutline), true, async () => this.addPileCaps()));
	private readonly addRaftAction = this._register(new Action('saengine.substructure.addRaft', localize('sub.addRaft', "Add Raft under the Selected Columns"), ThemeIcon.asClassName(Codicon.primitiveSquare), true, async () => this.addRaft()));
	private readonly addTieAction = this._register(new Action('saengine.substructure.addTieBeam', localize('sub.addTie', "Add Tie Beam between the Two Selected Foundations"), ThemeIcon.asClassName(Codicon.dash), true, async () => this.addTieBeam()));
	private readonly sizeAction = this._register(new Action('saengine.substructure.sizeAll', localize('sub.size', "Size Footings"), ThemeIcon.asClassName(Codicon.wand), true, () => this.sizeAll()));
	private readonly migrateAction = this._register(new Action('saengine.substructure.importFootings', localize('sub.migrate', "Import Footings from the Building Model"), ThemeIcon.asClassName(Codicon.cloudDownload), true, () => this.migrate()));
	private readonly deleteAction = this._register(new Action('saengine.substructure.delete', localize('sub.delete', "Delete"), ThemeIcon.asClassName(Codicon.trash), false, async () => this.deleteSelection()));
	private readonly addStripAction = this._register(new Action('saengine.substructure.addStrip', localize('sub.addStrip', "Add Strip Footing along the Selected Columns"), undefined, true, async () => this.addStrip()));
	private readonly addPileTypeAction = this._register(new Action('saengine.substructure.addPileType', localize('sub.addPileType', "Add Pile Type"), undefined, true, async () => this.addPileType()));
	private readonly selectAllAction = this._register(new Action('saengine.substructure.selectUncovered', localize('sub.selectColumns', "Select Columns without a Foundation"), undefined, true, async () => this.selectUncovered()));
	private readonly recomputeAction = this._register(new Action('saengine.substructure.recompute', localize('sub.recompute', "Check the Foundations Again"), undefined, true, () => this.computeReport()));
	private readonly saveAndCheckAction = this._register(new Action('saengine.substructure.saveAndCheck', localize('sub.saveAndCheck', "Save and Check"), ThemeIcon.asClassName(Codicon.checkAll), true, () => this.saveAndCheck()));
	private readonly openTextAction = this._register(new Action('saengine.substructure.editor.openText', localize('sub.openText', "Open as Text"), undefined, true, () => this.openAsText()));
	private readonly pileGridAction = this._register(new Action('saengine.substructure.pileGrid', localize('sub.pileGrid', "Pile Grid"), ThemeIcon.asClassName(Codicon.symbolNumeric), true, async () => this.editPileGrid()));
	private readonly placePilesAction = this._register(new Action('saengine.substructure.placePiles', localize('sub.placePiles', "Place Piles (click a grid crossing or a point, drag a box over crossings)"), ThemeIcon.asClassName(Codicon.circleFilled), true, async () => this.setTool(this.tool === 'pile' ? 'select' : 'pile')));
	private readonly pileGroupAction = this._register(new Action('saengine.substructure.pileGroup', localize('sub.pileGroup', "Place a Pile Group under the Selected Columns"), ThemeIcon.asClassName(Codicon.location), true, async () => this.placeGroups()));
	private readonly makeCapAction = this._register(new Action('saengine.substructure.makeCap', localize('sub.makeCap', "Make Pile Cap from the Selected Piles"), ThemeIcon.asClassName(Codicon.package), false, async () => this.makeCap()));
	private readonly gradeBeamAction = this._register(new Action('saengine.substructure.gradeBeam', localize('sub.gradeBeamTool', "Draw Grade Beams (click two caps or columns)"), ThemeIcon.asClassName(Codicon.arrowBoth), true, async () => this.setTool(this.tool === 'beam' ? 'select' : 'beam')));
	private readonly connectAction = this._register(new Action('saengine.substructure.connectBeams', localize('sub.connectBeams', "Connect Grade Beams along the Grid Lines"), undefined, true, async () => this.connectBeams()));

	constructor(
		group: IEditorGroup,
		@ITelemetryService telemetryService: ITelemetryService,
		@IThemeService themeService: IThemeService,
		@IStorageService storageService: IStorageService,
		@ITextModelService private readonly textModelService: ITextModelService,
		@ICommandService private readonly commandService: ICommandService,
		@INotificationService private readonly notificationService: INotificationService,
		@IInstantiationService private readonly instantiationService: IInstantiationService,
		@IConfigurationService private readonly configurationService: IConfigurationService,
		@IEditorService private readonly editorService: IEditorService,
		@IFileService private readonly fileService: IFileService,
		@IDialogService private readonly dialogService: IDialogService,
	) {
		super(SubstructureEditor.ID, group, telemetryService, themeService, storageService);
		this._register(this.configurationService.onDidChangeConfiguration(e => {
			if (e.affectsConfiguration(DEVELOPER_MODE_SETTING)) {
				this.renderActions();
			}
		}));
		this._register(CommandsRegistry.onDidRegisterCommand(id => {
			// The backend registers its commands when it starts: check as soon as it can.
			if (id === SUBSTRUCTURE_REPORT_COMMAND && this.reportState === 'missing') {
				this.reportScheduler.schedule(0);
			}
		}));
	}

	protected createEditor(parent: HTMLElement): void {
		const frame = this.frame = this._register(this.instantiationService.createInstance(EditorFrame, parent, {
			id: SubstructureEditor.ID,
			ariaLabel: localize('sub.toolbar', "Substructure"),
			properties: { title: localize('sub.properties', "Properties"), defaultWidth: 300 },
		}));
		frame.element.classList.add('saengine-substructure-editor');
		frame.setTitle(localize('sub.title', "Substructure"));
		frame.setHelp(localize('sub.help', "The foundations of the building: isolated, combined and strip footings, pile caps on piles, and rafts, with the tie beams between them. Pick columns in the plan and add a foundation under them, or let SAEngine size all of them from the analysis reactions and the soil report. The Results view checks them: bearing pressure, punching and one-way shear, flexure, pile loads against the pile capacity, and a raft's contact pressure and settlement."));

		this.viewControl = this._register(new RibbonSegmentedModel({
			id: 'saengine.substructure.views',
			ariaLabel: localize('sub.viewsAria', "Substructure view"),
			items: VIEWS.map(({ view, label, icon }) => ({ id: view, label, icon })),
			selectedId: this.view,
		}));
		this._register(this.viewControl.onDidSelect(id => this.showView(id as View)));
		this._register(frame.addViewControl(this.viewControl));
		this.viewElement = append(frame.main, $('.sub-view', { tabIndex: 0 }));
		this._register(addDisposableListener(this.viewElement, EventType.KEY_DOWN, e => this.onKey(e)));
		this._register(frame.onDidLayoutMain(() => this.layoutScheduler.schedule()));
		this.updateViewButtons();
	}

	override async setInput(input: SubstructureEditorInput, options: IEditorOptions | undefined, context: IEditorOpenContext, token: CancellationToken): Promise<void> {
		await super.setInput(input, options, context, token);
		this.inputDisposables.clear();
		this.siteDisposables.clear();
		this.siteModels.clear();
		this.model = undefined;
		this.report = undefined;
		this.checkedFor = undefined;
		this.reportState = 'idle';
		this.proposal = undefined;
		this.clearSelection();
		await this.ensureMigrated(input);
		if (token.isCancellationRequested || this.input !== input) {
			return;
		}
		const reference = await input.resolve();
		if (token.isCancellationRequested || this.input !== input) {
			return;
		}
		this.model = reference.object.textEditorModel;
		this.inputDisposables.add(this.model.onDidChangeContent(() => {
			if (!this.applying) {
				this.load(); // undo/redo, revert, external edits
			}
		}));
		// New analysis results (a run, Run All) change every foundation's loads: check again.
		const results = joinPath(dirname(dirname(input.resource)), '08 FEM', 'model.results');
		this.inputDisposables.add(this.fileService.onDidFilesChange(e => {
			if (e.affects(results) && this.document?.foundations.length) {
				this.siteVersion++;
				this.renderReportDependent();
				this.reportScheduler.schedule();
			}
		}));
		this.inputDisposables.add(input.onDidChangeDirty(() => {
			// The backend checks the saved file: check again once the edits are saved.
			if (!input.isDirty() && this.document?.foundations.length) {
				this.reportScheduler.schedule(0);
			}
			this.renderStatus();
		}));
		await this.openSite(input);
		if (this.input !== input) {
			return;
		}
		await this.restoreReport(input);
		if (this.input !== input) {
			return;
		}
		this.load();
	}

	/**
	 * The last checks of the saved file ({@link SUBSTRUCTURE_REPORT_FILE}), shown at once while
	 * they are computed again: the plan is coloured as soon as it opens (N-U8). Not when the
	 * analysis ran since (its results are newer); a foundation edited since shows as changed.
	 */
	private async restoreReport(input: SubstructureEditorInput): Promise<void> {
		const folder = dirname(input.resource);
		try {
			const file = joinPath(folder, SUBSTRUCTURE_REPORT_FILE);
			const [stat, content] = await Promise.all([this.fileService.stat(file), this.fileService.readFile(file)]);
			const manifest = joinPath(dirname(folder), '08 FEM', 'model.results', 'manifest.json');
			const results = await this.fileService.stat(manifest).catch(() => undefined);
			if (!results || results.mtime > stat.mtime || this.input !== input || this.report) {
				return;
			}
			const value: unknown = JSON.parse(content.value.toString());
			const raw = typeof value === 'object' && value !== null ? value as { report?: unknown; checkedFor?: unknown } : {};
			const report = readSubstructureReport(raw.report);
			if (!report || typeof raw.checkedFor !== 'object' || raw.checkedFor === null) {
				return;
			}
			this.report = report;
			this.checkedFor = new Map(Object.entries(raw.checkedFor).filter((e): e is [string, string] => typeof e[1] === 'string'));
			this.checkedSiteVersion = this.siteVersion;
			this.reportState = 'ok';
		} catch {
			// None yet, or unreadable: the plan waits for the checks.
		}
	}

	override clearInput(): void {
		this.flush();
		this.inputDisposables.clear();
		this.siteDisposables.clear();
		this.siteModels.clear();
		this.reportScheduler.cancel();
		this.model = undefined;
		this.document = undefined;
		super.clearInput();
	}

	override layout(dimension: Dimension): void {
		this.frame.layout(dimension.width, dimension.height);
	}

	override focus(): void {
		super.focus();
		this.viewElement?.focus();
	}

	override dispose(): void {
		this.flush();
		super.dispose();
	}

	/** The substructure's file. */
	get resource(): URI | undefined {
		return (this.input as SubstructureEditorInput | undefined)?.resource;
	}

	private get projectRoot(): URI | undefined {
		const resource = this.resource;
		return resource ? dirname(dirname(resource)) : undefined;
	}

	private get developerMode(): boolean {
		return this.configurationService.getValue<boolean>(DEVELOPER_MODE_SETTING) === true;
	}

	private setBusy(holder: string, busy: boolean): void {
		const was = this.busy.size > 0;
		if (busy) {
			this.busy.add(holder);
		} else {
			this.busy.delete(holder);
		}
		if (this.busy.size > 0 && !was) {
			this.frame.showProgress();
		} else if (!this.busy.size && was) {
			this.frame.hideProgress();
		}
	}

	// ───────────────────────────── the project around it ─────────────────────────────

	/**
	 * A project from before Part 9: the first time its substructure is opened (still the
	 * placeholder), the footings drawn in the building model are written into it, so nothing
	 * designed in Part 8 is lost. Nothing happens once the file has foundations of its own.
	 */
	private async ensureMigrated(input: SubstructureEditorInput): Promise<void> {
		if (input.isDirty() || !CommandsRegistry.getCommand(SUBSTRUCTURE_ENSURE_COMMAND)) {
			return;
		}
		const request: ISubstructureRequest = { projectRoot: dirname(dirname(input.resource)).fsPath };
		try {
			const result = await this.commandService.executeCommand<ISubstructureMigration>(SUBSTRUCTURE_ENSURE_COMMAND, request);
			if (result?.problems?.length) {
				this.notificationService.warn(result.problems.join(' '));
			} else if (result?.migrated && result.count) {
				this.notificationService.info(result.count === 1
					? localize('sub.movedOne', "The footing drawn in the building model is now in the substructure, where foundations are placed and designed.")
					: localize('sub.moved', "The {0} footings drawn in the building model are now in the substructure, where foundations are placed and designed.", result.count));
			}
		} catch {
			// The backend is not available: the editor opens the file as it is.
		}
	}

	/** Opens the parts the plan is drawn against and follows their edits. */
	private async openSite(input: SubstructureEditorInput): Promise<void> {
		const root = dirname(dirname(input.resource));
		await Promise.all(SITE_PARTS.map(async ([key, partId]) => {
			const part = partById(partId);
			if (!part?.mainFile) {
				return;
			}
			try {
				const reference = await this.textModelService.createModelReference(joinPath(root, part.folder, part.mainFile));
				if (this.input !== input) {
					reference.dispose();
					return;
				}
				this.siteDisposables.add(reference);
				const model = reference.object.textEditorModel;
				this.siteModels.set(key, model);
				this.siteDisposables.add(model.onDidChangeContent(() => this.siteScheduler.schedule()));
			} catch {
				// A missing part: the plan goes without it.
			}
		}));
		this.readSite(false);
	}

	private readSite(render = true): void {
		const texts: { -readonly [K in keyof ISiteTexts]?: string } = {};
		for (const [key, model] of this.siteModels) {
			if (!model.isDisposed()) {
				texts[key] = model.getValue();
			}
		}
		this.context = readSiteContext(texts);
		if (render) {
			this.siteVersion++;
		}
		if (render && this.document) {
			this.problems = checkSubstructure(this.document, this.context);
			this.render();
			this.reportScheduler.schedule();
		}
	}

	// ───────────────────────────── document ─────────────────────────────

	private load(): void {
		if (!this.model) {
			return;
		}
		const parsed = parseSubstructure(this.model.getValue(), this.context.columns);
		if (parsed.kind === 'error') {
			this.document = undefined;
			this.parseError = parsed.message;
		} else {
			this.document = parsed.document;
			this.parseError = undefined;
			const count = this.document.foundations.length;
			this.selectedFoundations = this.selectedFoundations.filter(i => i < count);
			const piles = new Set(this.document.piles.map(p => p.id));
			this.selectedPiles = new Set([...this.selectedPiles].filter(id => piles.has(id)));
			if (this.selectedTieBeam !== undefined && this.selectedTieBeam >= this.document.tieBeams.length) {
				this.selectedTieBeam = undefined;
			}
		}
		this.problems = this.document ? checkSubstructure(this.document, this.context) : [];
		this.render();
		this.reportScheduler.schedule(this.reportState === 'idle' ? 0 : undefined);
	}

	/** Writes the document to the text model as one undoable edit. */
	private commit(): void {
		this.commitScheduler.cancel();
		const model = this.model;
		if (!model || !this.document || model.isDisposed()) {
			return;
		}
		const text = serializeSubstructure(this.document);
		if (text === model.getValue()) {
			return;
		}
		this.applying = true;
		try {
			model.pushStackElement();
			model.pushEditOperations([], [{ range: model.getFullModelRange(), text }], () => null);
			model.pushStackElement();
		} finally {
			this.applying = false;
		}
		this.reportScheduler.schedule();
	}

	private flush(): void {
		if (this.commitScheduler.isScheduled()) {
			this.commit();
		}
	}

	/** After an edit in place: structural edits save and re-render at once, typing is batched. */
	private changed(structural: boolean): void {
		if (!this.document) {
			return;
		}
		this.problems = checkSubstructure(this.document, this.context);
		if (structural) {
			this.commit();
			this.render();
		} else {
			this.commitScheduler.schedule();
			if (this.view === 'plan') {
				this.renderView();
			} else {
				this.renderProblems();
			}
			this.renderStatus();
		}
	}

	// ───────────────────────────── selection ─────────────────────────────

	private clearSelection(): void {
		this.selectedFoundations = [];
		this.selectedColumns = new Set();
		this.selectedTieBeam = undefined;
		this.selectedPiles = new Set();
		this.gridSelected = false;
	}

	private get selectionKey(): string {
		return `${this.selectedFoundations.join()}|${[...this.selectedColumns].join()}|${this.selectedTieBeam ?? ''}|${[...this.selectedPiles].join()}|${this.gridSelected}|${this.tool}`;
	}

	private get foundation(): IFoundation | undefined {
		return this.selectedFoundations.length === 1 ? this.document?.foundations[this.selectedFoundations[0]] : undefined;
	}

	/** The columns picked, in the order of the building model. */
	private get pickedColumns(): IColumnBase[] {
		return this.context.columns.filter(c => this.selectedColumns.has(c.id));
	}

	private selectFoundation(index: number, add: boolean): void {
		this.flush();
		if (add) {
			const at = this.selectedFoundations.indexOf(index);
			if (at >= 0) {
				this.selectedFoundations.splice(at, 1);
			} else {
				this.selectedFoundations.push(index);
			}
		} else {
			this.selectedFoundations = [index];
		}
		this.selectedColumns = new Set();
		this.selectedTieBeam = undefined;
		this.selectedPiles = new Set();
		this.gridSelected = false;
		this.renderSelection();
	}

	private selectColumn(id: string, add: boolean): void {
		this.flush();
		if (add) {
			if (!this.selectedColumns.delete(id)) {
				this.selectedColumns.add(id);
			}
		} else {
			this.selectedColumns = new Set([id]);
			this.selectedPiles = new Set();
		}
		this.selectedFoundations = [];
		this.selectedTieBeam = undefined;
		this.gridSelected = false;
		this.renderSelection();
	}

	/** Selects a pile; `add` toggles it in the selection (the columns picked stay, for Make Pile Cap). */
	private selectPile(id: string, add: boolean): void {
		this.flush();
		if (add) {
			if (!this.selectedPiles.delete(id)) {
				this.selectedPiles.add(id);
			}
		} else {
			this.selectedPiles = new Set([id]);
			this.selectedColumns = new Set();
		}
		this.selectedFoundations = [];
		this.selectedTieBeam = undefined;
		this.gridSelected = false;
		this.renderSelection();
	}

	private selectTieBeam(index: number): void {
		this.flush();
		this.clearSelection();
		this.selectedTieBeam = index;
		this.renderSelection();
	}

	selectUncovered(): void {
		if (!this.document) {
			return;
		}
		this.clearSelection();
		this.selectedColumns = new Set(uncoveredColumns(this.document, this.context).map(c => c.id));
		this.view = 'plan';
		this.render();
	}

	private renderSelection(): void {
		this.renderActions();
		if (this.view !== 'data') {
			this.renderView();
		} else {
			this.markSelectedRows();
		}
		this.renderProperties();
	}

	/** The plan point [mm] under a pointer event. */
	private planPoint(e: MouseEvent): Point | undefined {
		const drawing = this.drawing;
		if (!drawing) {
			return undefined;
		}
		const box = drawing.svg.getBoundingClientRect();
		return drawing.toPlan(e.clientX - box.left, e.clientY - box.top);
	}

	private onPlanDown(e: PointerEvent): void {
		if (e.button !== 0 || !this.drawing) {
			return;
		}
		// A press in the drawing selects; the view takes the keys (Delete, Escape, arrows) from then on.
		this.viewElement.focus({ preventScroll: true });
		const target = e.target as Element | null;
		const add = e.shiftKey || e.ctrlKey || e.metaKey;
		const pile = target?.closest('[data-pile]')?.getAttribute('data-pile') ?? undefined;
		const empty = !target?.closest('[data-pile], [data-column], [data-foundation], [data-tie]');
		let mode: 'move' | 'box' | 'place' | 'click' = 'click';
		if (this.tool === 'pile') {
			mode = 'place';
		} else if (this.tool === 'select' && pile) {
			mode = 'move';
			if (!this.selectedPiles.has(pile) || add) {
				this.selectPile(pile, add);
			}
		} else if (this.tool === 'select' && empty) {
			mode = 'box';
		}
		// The element pressed: with the pointer captured, the release's target is the canvas.
		this.press = { x: e.clientX, y: e.clientY, mode, pile, moved: false, add, target };
		(e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId);
		e.preventDefault();
	}

	private onPlanMove(e: PointerEvent): void {
		const press = this.press;
		const drawing = this.drawing;
		const point = this.planPoint(e);
		if (!drawing || !point || !this.document) {
			return;
		}
		const overlay = this.planOverlay();
		overlay.replaceChildren();
		if (press && !press.moved && Math.hypot(e.clientX - press.x, e.clientY - press.y) > DRAG_PX) {
			press.moved = true;
		}
		const box = drawing.svg.getBoundingClientRect();
		if (press?.moved && (press.mode === 'box' || press.mode === 'place')) {
			const [x0, y0] = [press.x - box.left, press.y - box.top];
			const [x1, y1] = [e.clientX - box.left, e.clientY - box.top];
			svg(overlay, 'rect', { x: Math.min(x0, x1), y: Math.min(y0, y1), width: Math.abs(x1 - x0), height: Math.abs(y1 - y0), class: 'sub-box' });
			if (press.mode === 'place') {
				const start = drawing.toPlan(x0, y0);
				for (const p of intersectionsInBox(this.document.pileGrid, start, point)) {
					const [sx, sy] = drawing.toScreen(p);
					svg(overlay, 'circle', { cx: sx, cy: sy, r: 5, class: 'sub-snap' });
				}
			}
			return;
		}
		if (press?.moved && press.mode === 'move' && press.pile) {
			const delta = this.moveDelta(press, e);
			if (delta) {
				// Where the selected piles go: outlines in the overlay, at the snapped move.
				for (const pile of this.document.piles.filter(p => this.selectedPiles.has(p.id))) {
					const [sx, sy] = drawing.toScreen([pile.position[0] + delta[0], pile.position[1] + delta[1]]);
					const diameter = this.document.pileTypes.find(t => t.id === pile.type)?.diameter ?? 500;
					svg(overlay, 'circle', { cx: sx, cy: sy, r: Math.max(3, diameter / 2 / drawing.mmPerPx), class: 'sub-snap' });
				}
			}
			return;
		}
		if (this.tool === 'pile' && !press) {
			const snap = snapPoint(point, this.document, this.context, SNAP_PX * drawing.mmPerPx, false);
			const [sx, sy] = drawing.toScreen(snap.point);
			svg(overlay, 'circle', { cx: sx, cy: sy, r: 7, class: 'sub-snap' });
			svg(overlay, 'text', { x: sx + 10, y: sy - 8, class: 'sub-snap-label' }, snap.label ?? `${formatNumber(snap.point[0] / 1000, 2)}, ${formatNumber(snap.point[1] / 1000, 2)}`);
		}
	}

	/** The move [mm] of the pile dragged: its new position snapped (a grid crossing, a column, 50 mm), less its old. */
	private moveDelta(press: { readonly x: number; readonly y: number; readonly pile?: string }, e: MouseEvent): Point | undefined {
		const drawing = this.drawing;
		const pile = this.document?.piles.find(p => p.id === press.pile);
		if (!drawing || !pile || !this.document) {
			return undefined;
		}
		const raw: Point = [pile.position[0] + (e.clientX - press.x) * drawing.mmPerPx, pile.position[1] - (e.clientY - press.y) * drawing.mmPerPx];
		const snap = snapPoint(raw, this.document, this.context, SNAP_PX * drawing.mmPerPx, false);
		return [snap.point[0] - pile.position[0], snap.point[1] - pile.position[1]];
	}

	private onPlanUp(e: PointerEvent): void {
		const press = this.press;
		this.press = undefined;
		const document = this.document;
		const drawing = this.drawing;
		const point = this.planPoint(e);
		if (!press || !document || !drawing || !point) {
			return;
		}
		if (press.mode === 'move') {
			const delta = press.moved ? this.moveDelta(press, e) : undefined;
			if (delta && (delta[0] || delta[1])) {
				this.moveSelectedPiles(delta[0], delta[1]);
			} else if (press.moved) {
				this.renderView();
			} else if (!press.add && press.pile && this.selectedPiles.size > 1) {
				// A click (no drag) on one of several selected piles selects it alone.
				this.selectPile(press.pile, false);
			}
			return;
		}
		const box = drawing.svg.getBoundingClientRect();
		const start = drawing.toPlan(press.x - box.left, press.y - box.top);
		if (press.mode === 'box' && press.moved) {
			// Piles, columns and foundations (by their centre) inside the box; Shift adds to the selection.
			this.flush();
			const inside = (x: number, y: number) => x >= Math.min(start[0], point[0]) && x <= Math.max(start[0], point[0]) && y >= Math.min(start[1], point[1]) && y <= Math.max(start[1], point[1]);
			const piles = pilesInBox(document, start, point).map(p => p.id);
			const columns = this.context.columns.filter(c => inside(c.x, c.y)).map(c => c.id);
			const foundations = document.foundations.map((f, i) => {
				const center = foundationCenter(f, this.context);
				return center && inside(center[0], center[1]) ? i : -1;
			}).filter(i => i >= 0);
			this.selectedFoundations = [...new Set([...(press.add ? this.selectedFoundations : []), ...foundations])];
			this.selectedTieBeam = undefined;
			this.gridSelected = false;
			this.selectedPiles = new Set([...(press.add ? this.selectedPiles : []), ...piles]);
			this.selectedColumns = new Set([...(press.add ? this.selectedColumns : []), ...columns]);
			this.renderSelection();
			return;
		}
		if (press.mode === 'place') {
			this.placePilesAt(press.moved ? intersectionsInBox(document.pileGrid, start, point) : [snapPoint(point, document, this.context, SNAP_PX * drawing.mmPerPx, false).point]);
			return;
		}
		this.onPlanClick(press.target, press.add);
	}

	private onPlanClick(target: Element | null, add: boolean): void {
		const column = target?.closest('[data-column]')?.getAttribute('data-column');
		const foundation = target?.closest('[data-foundation]')?.getAttribute('data-foundation');
		const tie = target?.closest('[data-tie]')?.getAttribute('data-tie');
		if (this.tool === 'beam') {
			this.pickBeamEnd(column ? foundationOf(this.document!, column)?.id : foundation ? this.document?.foundations[Number(foundation)]?.id : undefined, column ?? undefined);
			return;
		}
		if (column) {
			this.selectColumn(column, add);
		} else if (tie) {
			this.selectTieBeam(Number(tie));
		} else if (foundation) {
			this.selectFoundation(Number(foundation), add);
		} else if (!add) {
			this.flush();
			this.clearSelection();
			this.renderSelection();
		}
	}

	private onKey(e: KeyboardEvent): void {
		const target = e.target as HTMLElement;
		if (isHTMLInputElement(target) || target.tagName === 'SELECT') {
			return;
		}
		const arrows: Record<string, Point> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] };
		if (e.key === 'Delete' && this.deleteAction.enabled) {
			e.preventDefault();
			void this.deleteSelection();
		} else if (arrows[e.key] && this.selectedPiles.size && this.view === 'plan') {
			// Nudge the selected piles 50 mm (Shift: 500 mm).
			e.preventDefault();
			const step = e.shiftKey ? 500 : 50;
			this.moveSelectedPiles(arrows[e.key][0] * step, arrows[e.key][1] * step);
		} else if (e.key === 'Escape') {
			if (this.tool !== 'select') {
				this.setTool('select');
			} else if (this.proposal) {
				this.discardProposal();
			} else {
				this.clearSelection();
				this.renderSelection();
			}
		}
	}

	// ───────────────────────────── actions ─────────────────────────────

	/** Selects `added` foundations after a structural edit and shows them in the plan. */
	private added(foundations: readonly IFoundation[]): void {
		if (!this.document) {
			return;
		}
		this.clearSelection();
		this.selectedFoundations = foundations.map(f => this.document!.foundations.indexOf(f)).filter(i => i >= 0);
		this.view = this.view === 'results' ? 'plan' : this.view;
		this.changed(true);
	}

	/** Whether none of `ids` stands on a foundation yet; says which do when some do. */
	private free(document: ISubstructure, ids: readonly string[]): boolean {
		const carried = carriedAlready(document, ids);
		if (carried.length) {
			this.notificationService.info(localize('sub.alreadyOn', "{0} already stands on a foundation ({1}). A column or wall stands on one foundation only: delete that one first, or change its columns.", carried.map(c => c.id).join(', '), [...new Set(carried.map(c => c.foundation))].join(', ')));
			return false;
		}
		return true;
	}

	/**
	 * Footings under the selected columns: one isolated footing under a single column, a combined
	 * footing under several; with none selected, an isolated footing under every column without one.
	 */
	addFootings(): void {
		const document = this.document;
		if (!document) {
			return;
		}
		const picked = this.pickedColumns;
		if (picked.length && !this.free(document, picked.map(c => c.id))) {
			return;
		}
		const columns = picked.length ? [picked] : uncoveredColumns(document, this.context).map(c => [c]);
		if (!columns.length) {
			this.notificationService.info(localize('sub.allCovered', "Every column already stands on a foundation. Select columns in the plan to add another."));
			return;
		}
		const added: IFoundation[] = [];
		for (const group of columns) {
			const footing = newFooting(document, this.context, group);
			document.foundations.push(footing);
			added.push(footing);
		}
		this.added(added);
	}

	addPileCaps(): void {
		const document = this.document;
		if (!document) {
			return;
		}
		const picked = this.pickedColumns;
		if (picked.length && !this.free(document, picked.map(c => c.id))) {
			return;
		}
		const columns = picked.length ? [picked] : uncoveredColumns(document, this.context).map(c => [c]);
		if (!columns.length) {
			this.notificationService.info(localize('sub.allCovered', "Every column already stands on a foundation. Select columns in the plan to add another."));
			return;
		}
		let pile = document.pileTypes[0];
		if (!pile) {
			pile = newPileType(document, this.context);
			document.pileTypes.push(pile);
		}
		const added: IFoundation[] = [];
		for (const group of columns) {
			const cap = newPileCap(document, this.context, group, pile, group.length > 1 ? 6 : this.groupCount, this.spacingFactor);
			document.foundations.push(cap);
			added.push(cap);
		}
		this.added(added);
	}

	async addRaft(): Promise<void> {
		const document = this.document;
		if (!document) {
			return;
		}
		this.flush();
		const picked = this.pickedColumns;
		const wanted = new Set((picked.length ? picked : this.context.columns).map(c => c.id));
		// The foundations under those columns (all of them for a raft under the whole building):
		// replaced by the raft once the engineer agrees (N-U6).
		const replaced = document.foundations.filter(f => picked.length ? (f.columns ?? []).some(c => wanted.has(c)) : (f.columns?.length || f.type === 'raft'));
		// Made before the others go: it takes their concrete and bars.
		const raft = newRaft(document, this.context, picked.length ? picked : this.context.columns);
		if (!raft) {
			this.notificationService.info(localize('sub.noColumns', "The building model has no columns on its base level yet."));
			return;
		}
		if (replaced.length) {
			const ids = replaced.map(f => f.id);
			const ties = document.tieBeams.filter(t => ids.includes(t.from) || ids.includes(t.to));
			const { confirmed } = await this.dialogService.confirm({
				type: 'warning',
				message: replaced.length === 1
					? localize('sub.raftReplaceOne', "Replace {0} with a raft?", ids[0])
					: localize('sub.raftReplaceMany', "Replace {0} foundations with a raft?", replaced.length),
				detail: (replaced.length > 1 ? localize('sub.raftReplaceList', "{0}.", ids.join(', ')) + ' ' : '')
					+ (ties.length ? localize('sub.raftReplaceTies', "Their tie beams are deleted with them: {0}. ", ties.map(t => t.id).join(', ')) : '')
					+ localize('sub.raftReplaceUndo', "The raft carries their columns. Undo (Ctrl+Z) brings them back."),
				primaryButton: localize({ key: 'sub.raftReplaceButton', comment: ['&& denotes a mnemonic'] }, "&&Replace with a Raft"),
			});
			if (!confirmed || this.document !== document) {
				return;
			}
			const gone = new Set(ids);
			document.foundations = document.foundations.filter(f => !gone.has(f.id));
			document.tieBeams = document.tieBeams.filter(t => !gone.has(t.from) && !gone.has(t.to));
			// A pile cap's piles go with it.
			const capPiles = new Set(replaced.flatMap(f => f.type === 'pileCap' ? f.piles ?? [] : []));
			if (capPiles.size) {
				deletePiles(document, capPiles);
			}
		}
		if (!picked.length) {
			// A raft under the whole building carries every column inside its outline.
			delete raft.columns;
		}
		document.foundations.push(raft);
		this.added([raft]);
	}

	addStrip(): void {
		const document = this.document;
		if (!document) {
			return;
		}
		const picked = this.pickedColumns;
		if (picked.length && !this.free(document, picked.map(c => c.id))) {
			return;
		}
		let path: Point[] | undefined;
		let width = 1200;
		let carried: string[] = picked.map(c => c.id);
		if (picked.length >= 2) {
			// Along the line from the first to the farthest column, ordered by their projection on it.
			const first = picked[0];
			const far = picked.reduce((f, c) => Math.hypot(c.x - first.x, c.y - first.y) > Math.hypot(f.x - first.x, f.y - first.y) ? c : f, first);
			const dx = far.x - first.x;
			const dy = far.y - first.y;
			path = [...picked].sort((a, b) => (a.x - first.x) * dx + (a.y - first.y) * dy - ((b.x - first.x) * dx + (b.y - first.y) * dy)).map(c => [c.x, c.y] as Point);
		} else if (!picked.length && this.context.walls.length) {
			// Under the first wall of the base level no foundation carries yet.
			const wall = this.context.walls.find(w => !carriedAlready(document, [w.id]).length);
			if (!wall) {
				this.notificationService.info(localize('sub.wallsCovered', "Every wall of the base level already stands on a foundation. Select two or more columns for a strip footing along them."));
				return;
			}
			path = [[...wall.start], [...wall.end]] as Point[];
			width = Math.max(900, wall.thickness * 4);
			carried = [wall.id];
		}
		if (!path) {
			this.notificationService.info(localize('sub.stripNeeds', "Select two or more columns in the plan for a strip footing along them."));
			return;
		}
		const strip = newFooting(document, this.context, picked);
		strip.columns = carried;
		strip.type = 'strip';
		strip.path = path;
		strip.width = width;
		strip.thickness = 450;
		delete strip.length;
		delete strip.center;
		delete strip.rotation;
		document.foundations.push(strip);
		this.added([strip]);
	}

	addTieBeam(): void {
		const document = this.document;
		if (!document) {
			return;
		}
		if (this.selectedFoundations.length !== 2) {
			this.notificationService.info(localize('sub.tieNeeds', "Select two foundations in the plan (Shift+click the second) to tie them."));
			return;
		}
		const [from, to] = this.selectedFoundations.map(i => document.foundations[i].id);
		document.tieBeams.push(newTieBeam(document, this.context, from, to));
		this.clearSelection();
		this.selectedTieBeam = document.tieBeams.length - 1;
		this.changed(true);
	}

	addPileType(): void {
		const document = this.document;
		if (!document) {
			return;
		}
		document.pileTypes.push(newPileType(document, this.context));
		this.view = 'data';
		this.changed(true);
	}

	async deleteSelection(): Promise<void> {
		const document = this.document;
		if (!document) {
			return;
		}
		if (this.selectedTieBeam !== undefined) {
			document.tieBeams.splice(this.selectedTieBeam, 1);
		} else if (this.selectedPiles.size) {
			const emptied = deletePiles(document, this.selectedPiles);
			for (const id of emptied) {
				this.notificationService.info(localize('sub.capEmptied', "{0} stands on no piles now: place piles under it, or delete it.", id));
			}
			for (const cap of document.foundations.filter(f => f.type === 'pileCap' && f.piles?.length)) {
				refitCap(document, cap);
			}
		} else if (this.selectedFoundations.length) {
			const removed = new Set(this.selectedFoundations.map(i => document.foundations[i]?.id));
			const ties = document.tieBeams.filter(t => removed.has(t.from) || removed.has(t.to));
			// U2: foundations are important data: deleting any asks first (N-U6 asked for several),
			// and a tie beam, which needs both its foundations, goes with them.
			const ids = [...removed];
			const confirmed = await confirmDelete(this.dialogService, {
				message: ids.length === 1
					? (ties.length ? localize('sub.deleteTiesOne', "Delete {0} and its tie beams?", ids[0]) : localize('sub.deleteOne', "Delete foundation {0}?", ids[0]))
					: (ties.length ? localize('sub.deleteTiesMany', "Delete {0} foundations and their tie beams?", ids.length) : localize('sub.deleteMany', "Delete {0} foundations?", ids.length)),
				items: ids.length > 1 ? ids : undefined,
				consequences: ties.length
					? localize('sub.deleteTiesDetail', "These tie beams join a deleted foundation and are deleted with it: {0}.", ties.map(t => `${t.id} (${t.from} – ${t.to})`).join(', '))
					: undefined,
				recovery: 'undo',
			});
			if (!confirmed || this.document !== document) {
				return;
			}
			document.foundations = document.foundations.filter((_, i) => !this.selectedFoundations.includes(i));
			document.tieBeams = document.tieBeams.filter(t => !removed.has(t.from) && !removed.has(t.to));
		} else {
			return;
		}
		this.clearSelection();
		this.changed(true);
	}

	// ───────────────────────────── piles, caps and grade beams ─────────────────────────────

	private setTool(tool: Tool): void {
		this.tool = tool;
		this.beamStart = undefined;
		this.press = undefined;
		if (tool !== 'select') {
			this.view = 'plan';
		}
		if (tool === 'pile') {
			this.pileType();
		}
		this.render();
	}

	/** The pile type the pile tools place; a 500 mm bored pile type is added when there is none. */
	private pileType(): IPileType | undefined {
		const document = this.document;
		if (!document) {
			return undefined;
		}
		let pile = document.pileTypes.find(p => p.id === this.placeType) ?? document.pileTypes[0];
		if (!pile) {
			pile = newPileType(document, this.context);
			document.pileTypes.push(pile);
			this.changed(true);
		}
		this.placeType = pile.id;
		return pile;
	}

	/** Places piles of the tools' pile type at `points` (none where a pile stands already). */
	private placePilesAt(points: readonly Point[]): void {
		const document = this.document;
		const pile = this.pileType();
		if (!document || !pile) {
			return;
		}
		const free = points.filter(p => !pileAt(document, p));
		if (!free.length) {
			this.notificationService.info(points.length ? localize('sub.pileThere', "A pile stands there already.") : localize('sub.noCrossings', "No pile grid crossing inside the box. Add a pile grid (Pile Grid), or click single points."));
			return;
		}
		const added = addPiles(document, pile.id, free);
		this.selectedPiles = new Set(added.map(p => p.id));
		this.selectedFoundations = [];
		this.selectedTieBeam = undefined;
		this.changed(true);
	}

	/** A standard pile group under each selected column (the tools' pile type, count and spacing). */
	placeGroups(): void {
		const document = this.document;
		const columns = this.pickedColumns;
		if (!document) {
			return;
		}
		if (!columns.length) {
			this.notificationService.info(localize('sub.groupNeeds', "Select the columns in the plan to place a pile group under each."));
			return;
		}
		const pile = this.pileType();
		if (!pile) {
			return;
		}
		// Each group with its cap, carrying its column (walkthrough 3, SM-6: 16 columns left 64
		// piles and 64 problems, each group to be box-selected and made a cap by hand). A column
		// already on a foundation gets the piles only, as before.
		const added: IPile[] = [];
		const caps: IFoundation[] = [];
		for (const column of columns) {
			const piles = placePileGroup(document, [column], pile, this.groupCount, this.spacingFactor);
			added.push(...piles);
			if (piles.length && !carriedAlready(document, [column.id]).length) {
				const { cap } = makePileCap(document, this.context, piles.map(p => p.id), [column]);
				if (cap) {
					document.foundations.push(cap);
					caps.push(cap);
				}
			}
		}
		if (caps.length) {
			this.added(caps);
			return;
		}
		this.selectedPiles = new Set(added.map(p => p.id));
		this.changed(true);
		this.renderSelection();
	}

	/** Make Pile Cap: one cap over the selected piles, carrying the selected columns (or the free ones inside it). */
	makeCap(): void {
		const document = this.document;
		if (!document) {
			return;
		}
		const columns = this.pickedColumns;
		if (columns.length && !this.free(document, columns.map(c => c.id))) {
			return;
		}
		const { cap, error } = makePileCap(document, this.context, [...this.selectedPiles], columns.length ? columns : undefined);
		if (!cap) {
			this.notificationService.info(error ?? '');
			return;
		}
		document.foundations.push(cap);
		if (!cap.columns?.length) {
			this.notificationService.info(localize('sub.capNoColumns', "{0} carries no column: no free column base stands inside it. Give its columns in Properties.", cap.id));
		}
		this.added([cap]);
	}

	/** The grade beam tool: the first click picks an end, the second ties the two foundations. */
	private pickBeamEnd(foundation: string | undefined, column: string | undefined): void {
		const document = this.document;
		if (!document) {
			return;
		}
		if (!foundation) {
			if (column) {
				this.notificationService.info(localize('sub.beamNoFoundation', "{0} stands on no foundation yet: a grade beam joins two foundations.", column));
			}
			this.beamStart = undefined;
			this.renderView();
			return;
		}
		if (!this.beamStart || this.beamStart === foundation) {
			this.beamStart = foundation;
			this.renderView();
			return;
		}
		const from = this.beamStart;
		this.beamStart = foundation;
		if (tied(document, from, foundation)) {
			this.notificationService.info(localize('sub.beamThere', "{0} and {1} are tied already.", from, foundation));
			this.renderView();
			return;
		}
		document.tieBeams.push(newTieBeam(document, this.context, from, foundation));
		this.changed(true);
	}

	connectBeams(): void {
		const document = this.document;
		if (!document) {
			return;
		}
		const added = connectGradeBeams(document, this.context);
		if (!added.length) {
			this.notificationService.info(localize('sub.connectNone', "No grade beam to add: the foundations along each grid line are tied already, or their columns stand on one foundation."));
			return;
		}
		this.notificationService.info(localize('sub.connected', "{0} grade beams added along the grid lines ({1}).", added.length, added.map(t => t.id).join(', ')));
		this.changed(true);
	}

	/** Moves the selected piles, fitting their caps round them again. */
	private moveSelectedPiles(dx: number, dy: number): void {
		const document = this.document;
		if (!document || !this.selectedPiles.size) {
			return;
		}
		movePiles(document, this.selectedPiles, dx, dy);
		const caps = pileCaps(document);
		const moved = new Set([...this.selectedPiles].map(id => caps.get(id)).filter((id): id is string => !!id));
		for (const cap of document.foundations.filter(f => moved.has(f.id))) {
			refitCap(document, cap);
		}
		this.changed(true);
	}

	/** Shows the pile grid in the properties, adding one over the columns when there is none. */
	editPileGrid(): void {
		const document = this.document;
		if (!document) {
			return;
		}
		if (!document.pileGrid) {
			document.pileGrid = newPileGrid(document, this.context);
			this.changed(true);
		}
		this.clearSelection();
		this.gridSelected = true;
		this.view = 'plan';
		this.frame.setPropertiesVisible(true);
		this.render();
	}

	private planOverlay(): SVGGElement {
		if (!this.overlay?.isConnected && this.drawing) {
			this.overlay = svg(this.drawing.svg, 'g', { class: 'sub-overlay' }) as SVGGElement;
		}
		return this.overlay!;
	}

	private request(): ISubstructureRequest | undefined {
		const root = this.projectRoot;
		const model = this.model;
		if (!root || !model) {
			return undefined;
		}
		return { projectRoot: root.fsPath, substructureText: model.getValue() };
	}

	/**
	 * The columns the sizing assistant is asked about: those of the selected foundations and the
	 * selected columns, each with all the columns of the foundation it stands on (a foundation is
	 * resized as a whole); with nothing selected, the columns without a foundation.
	 */
	private sizingColumns(document: ISubstructure): string[] {
		const picked = [
			...this.selectedFoundations.flatMap(i => document.foundations[i]?.columns ?? []),
			...this.pickedColumns.map(c => c.id),
		];
		if (!picked.length) {
			return uncoveredColumns(document, this.context).map(c => c.id);
		}
		const ids = new Set(picked);
		for (const f of document.foundations) {
			if (f.columns?.some(c => ids.has(c))) {
				f.columns.forEach(c => ids.add(c));
			}
		}
		return [...ids];
	}

	/**
	 * The sizing assistant: footings sized for the selected foundations and columns, or for every
	 * column without a foundation, shown in the plan until accepted or discarded.
	 */
	async sizeAll(): Promise<void> {
		this.flush();
		const base = this.request();
		const document = this.document;
		if (!base || !document) {
			return;
		}
		const columns = this.sizingColumns(document);
		if (!columns.length) {
			// R3: the walls are not sized here, but one without a foundation is still said.
			const walls = this.context.walls.filter(w => !carriedAlready(document, [w.id]).length).map(w => w.id);
			this.notificationService.info(walls.length
				? localize('sub.sizeNoneWalls', "Every column already stands on a foundation, but no foundation is under the wall(s) {0}: Size Footings sizes footings under columns; add a strip footing (or a raft) under the walls. Select the foundations or columns to size again.", walls.join(', '))
				: localize('sub.sizeNone', "Every column already stands on a foundation. Select the foundations or columns to size again."));
			return;
		}
		const request: ISubstructureRequest = { ...base, columns };
		if (!CommandsRegistry.getCommand(SUBSTRUCTURE_SIZE_COMMAND)) {
			this.notificationService.info(localize('sub.sizeNoBackend', "Sizing the foundations needs the SAEngine backend, which is not available in this window."));
			return;
		}
		if (this.busy.has('size')) {
			this.notificationService.info(localize('sub.sizeRunning', "The footings are being sized already; the proposal appears in the plan when it is ready."));
			return;
		}
		this.setBusy('size', true);
		this.sizeAction.enabled = false;
		// Sizing runs every trial through the checks: it takes a while, so say what is going on,
		// how long it has run, and let the engineer stop waiting for it (N-U4).
		const message = (seconds: number) => {
			const what = columns.length === 1
				? localize('sub.sizingOne', "Sizing the footing under {0} from the reactions and the soil report…", columns[0])
				: localize('sub.sizingMany', "Sizing footings under {0} columns from the reactions and the soil report…", columns.length);
			return seconds ? `${what} ${localize('sub.sizingElapsed', "{0} s", seconds)}` : what;
		};
		let cancelled = false;
		const progress = this.notificationService.notify({
			severity: Severity.Info,
			message: message(0),
			progress: { infinite: true },
			actions: {
				primary: [toAction({
					id: 'saengine.substructure.sizeCancel', label: localize('sub.sizeCancel', "Cancel"), run: () => {
						cancelled = true;
						progress.close();
					},
				})],
			},
		});
		const started = Date.now();
		const targetWindow = getWindow(this.viewElement);
		const ticker = targetWindow.setInterval(() => progress.updateMessage(message(Math.round((Date.now() - started) / 1000))), 1000);
		let proposal: ISizingProposal | undefined;
		try {
			const answer = readSizingProposal(await this.commandService.executeCommand<unknown>(SUBSTRUCTURE_SIZE_COMMAND, request));
			proposal = answer && proposalFor(answer, columns);
		} catch (error) {
			if (!cancelled) {
				this.notificationService.error(localize('sub.sizeFailed', "The foundations could not be sized: {0}", errorSummary(error instanceof Error ? error.message : String(error)).summary));
			}
			return;
		} finally {
			targetWindow.clearInterval(ticker);
			progress.close();
			this.sizeAction.enabled = true;
			this.setBusy('size', false);
		}
		if (cancelled || this.document !== document) {
			return;
		}
		if (!proposal?.foundations.length) {
			this.notificationService.info(proposal?.notes.length ? sentences(proposal.notes) : localize('sub.sizeNothing', "The sizing assistant proposed no foundations. Run the analysis first: it sizes from the support reactions."));
			return;
		}
		this.proposal = proposal;
		this.view = 'plan';
		this.render();
	}

	private acceptProposal(): void {
		const document = this.document;
		const proposal = this.proposal;
		if (!document || !proposal) {
			return;
		}
		this.proposal = undefined;
		const ids = new Set(applyProposal(document, proposal));
		this.clearSelection();
		this.selectedFoundations = document.foundations.map((f, i) => ids.has(f.id) ? i : -1).filter(i => i >= 0);
		this.changed(true);
		// The backend checks the saved file: Accept saves and checks at once, not on the next Ctrl+S (N-U7).
		void this.saveAndCheck();
	}

	private discardProposal(): void {
		this.proposal = undefined;
		this.render();
	}

	/** Brings the footings drawn in the floor plan (Part 8's footing design) in as foundations. */
	async migrate(): Promise<void> {
		this.flush();
		const request = this.request();
		const document = this.document;
		if (!request || !document) {
			return;
		}
		if (!CommandsRegistry.getCommand(SUBSTRUCTURE_MIGRATE_COMMAND)) {
			this.notificationService.info(localize('sub.migrateNoBackend', "Importing the footings needs the SAEngine backend, which is not available in this window."));
			return;
		}
		this.setBusy('migrate', true);
		let imported: ISizingProposal | undefined;
		let savedIds = new Set<string>();
		try {
			imported = readSizingProposal(await this.commandService.executeCommand<unknown>(SUBSTRUCTURE_MIGRATE_COMMAND, request));
			savedIds = await this.savedFoundationIds();
		} catch (error) {
			this.notificationService.error(localize('sub.migrateFailed', "The footings could not be imported: {0}", error instanceof Error ? error.message : String(error)));
			return;
		} finally {
			this.setBusy('migrate', false);
		}
		if (!imported?.foundations.length || this.document !== document) {
			this.notificationService.info(imported?.notes.length ? sentences(imported.notes) : localize('sub.migrateNothing', "The building model has no footings to import."));
			return;
		}
		const { added, skipped } = importFoundations(document, imported, savedIds);
		const ids = new Set(added);
		if (!ids.size) {
			this.notificationService.info(skipped.length
				? localize('sub.migrateCarried', "The footings of the building model stand under columns that already have a foundation here ({0}); nothing was imported.", skipped.length)
				: localize('sub.migrateNone', "Every footing of the building model is already in the substructure."));
			return;
		}
		this.clearSelection();
		this.selectedFoundations = document.foundations.map((f, i) => ids.has(f.id) ? i : -1).filter(i => i >= 0);
		this.view = 'plan';
		this.changed(true);
		this.notificationService.info(ids.size === 1 ? localize('sub.migratedOne', "Imported 1 footing from the building model.") : localize('sub.migrated', "Imported {0} footings from the building model.", ids.size));
	}

	/**
	 * The ids of the foundations in the saved file: the import returns the saved file with the
	 * imported footings added, so these are the ones that were not imported.
	 */
	private async savedFoundationIds(): Promise<Set<string>> {
		const resource = this.resource;
		if (!resource) {
			return new Set();
		}
		try {
			const parsed = parseSubstructure((await this.fileService.readFile(resource)).value.toString());
			return new Set(parsed.kind === 'error' ? [] : parsed.document.foundations.map(f => f.id));
		} catch {
			return new Set(); // no file yet
		}
	}

	private async openAsText(): Promise<void> {
		const resource = this.resource;
		if (resource) {
			this.flush();
			await this.editorService.openEditor({ resource, options: { override: DEFAULT_EDITOR_ASSOCIATION.id, pinned: true } }, this.group);
		}
	}

	showView(view: View): void {
		this.flush();
		this.view = view;
		this.render();
	}

	togglePileTool(): void {
		this.setTool(this.tool === 'pile' ? 'select' : 'pile');
	}

	toggleBeamTool(): void {
		this.setTool(this.tool === 'beam' ? 'select' : 'beam');
	}

	/** Saves the edits (the backend checks the saved file) and checks the foundations at once. */
	async saveAndCheck(): Promise<void> {
		this.flush();
		const input = this.input;
		if (input?.isDirty()) {
			await input.save(this.group.id);
			// Saving schedules the check (onDidChangeDirty); run it now instead of after the pause.
		}
		this.reportScheduler.cancel();
		await this.computeReport();
	}

	/** Asks the backend for the design report (debounced after every edit). */
	async computeReport(): Promise<void> {
		const document = this.document;
		const version = ++this.reportVersion;
		const request = this.request();
		if (!document || !request || !(document.foundations.length || document.slopes?.length)) {
			this.setBusy('report', false);
			this.report = undefined;
			this.reportState = 'idle';
			this.renderReportDependent();
			return;
		}
		if (!CommandsRegistry.getCommand(SUBSTRUCTURE_REPORT_COMMAND)) {
			this.setBusy('report', false);
			this.report = undefined;
			this.reportState = 'missing';
			this.renderReportDependent();
			return;
		}
		this.flush();
		this.reportState = this.report ? 'ok' : 'computing';
		this.setBusy('report', true);
		this.renderReportDependent();
		const siteVersion = this.siteVersion;
		// The backend checks the saved file: what it checks is what is on disk now (read again
		// after, in case a save came in between).
		const before = await this.savedText();
		let report: ISubstructureReport | undefined;
		let raw: unknown;
		let error: string | undefined;
		try {
			raw = await this.commandService.executeCommand<unknown>(SUBSTRUCTURE_REPORT_COMMAND, request);
			report = readSubstructureReport(raw);
			if (!report) {
				error = localize('sub.reportEmpty', "The backend gave no design report.");
			}
		} catch (e) {
			error = e instanceof Error ? e.message : String(e);
		}
		const after = await this.savedText();
		if (version !== this.reportVersion) {
			return;
		}
		this.setBusy('report', false);
		const saved = before !== undefined && before === after ? parseSubstructure(before) : undefined;
		this.report = report;
		// A save while the backend ran: it may have read either file, so no result is trusted.
		this.checkedFor = saved && saved.kind !== 'error' ? documentSignatures(saved.document) : new Map();
		this.checkedSiteVersion = siteVersion;
		this.reportState = report ? 'ok' : 'error';
		this.reportError = error;
		this.renderReportDependent();
		if (before !== after || siteVersion !== this.siteVersion) {
			this.reportScheduler.schedule(0);
			return;
		}
		// The backend checks the saved file: the part list's summary is written only when the
		// editor holds no unsaved edits, so it describes the file it sits next to.
		if (report && this.resource && !this.input?.isDirty()) {
			const content = JSON.stringify(substructureSummaryFile(document, report, new Date()), undefined, '\t') + '\n';
			this.fileService.writeFile(joinPath(dirname(this.resource), SUBSTRUCTURE_SUMMARY_FILE), VSBuffer.fromString(content)).catch(() => { /* the part list then shows the count only */ });
			const kept = JSON.stringify({ checkedFor: Object.fromEntries(this.checkedFor ?? []), report: raw }) + '\n';
			this.fileService.writeFile(joinPath(dirname(this.resource), SUBSTRUCTURE_REPORT_FILE), VSBuffer.fromString(kept)).catch(() => { /* the next open checks first */ });
		}
	}

	/** The text of the saved file, undefined when it cannot be read. */
	private async savedText(): Promise<string | undefined> {
		const resource = this.resource;
		if (!resource) {
			return undefined;
		}
		try {
			return (await this.fileService.readFile(resource)).value.toString();
		} catch {
			return undefined;
		}
	}

	/** Whether the report's results describe the parts as they are now (no edit of BIM, soil, analysis since). */
	private get siteCurrent(): boolean {
		return this.checkedSiteVersion === this.siteVersion;
	}

	/** The checks of `foundation` as it is now; undefined when it has none or changed since they were computed. */
	private resultOf(foundation: IFoundation): IFoundationResult | undefined {
		const result = this.report?.foundations.find(f => f.id === foundation.id);
		return result && this.document && this.siteCurrent && this.checkedFor?.get(`f:${foundation.id}`) === foundationSignature(this.document, foundation) ? result : undefined;
	}

	/** The checks of a tie beam as it is now (see {@link resultOf}). */
	private tieResultOf(tie: ITieBeam): IFoundationResult | undefined {
		const result = this.report?.tieBeams.find(t => t.id === tie.id);
		return result && this.document && this.siteCurrent && this.checkedFor?.get(`t:${tie.id}`) === tieBeamSignature(this.document, tie) ? result : undefined;
	}

	/** Whether `foundation` (or tie beam) has checks, but of what it was before an edit. */
	private isStale(item: IFoundation | ITieBeam, tie = false): boolean {
		if (tie) {
			return !!this.report?.tieBeams.some(r => r.id === item.id) && !this.tieResultOf(item as ITieBeam);
		}
		return !!this.report?.foundations.some(r => r.id === item.id) && !this.resultOf(item as IFoundation);
	}

	/** How far the checks cover the document as it is now (the one "all pass" verdict). */
	private get checkState(): ISubstructureCheckState | undefined {
		const document = this.document;
		if (!document || this.reportState !== 'ok' || !this.report) {
			return undefined;
		}
		const checkedFor = this.siteCurrent ? this.checkedFor : new Map<string, string>();
		return substructureCheckState(document, this.report, checkedFor, uncoveredBases(document, this.context));
	}

	/** "checking again…" while the backend runs, else what brings the checks up to date. */
	private get staleText(): string {
		return this.busy.has('report') ? localize('sub.recheckingRow', "changed: checking again…")
			: this.input?.isDirty() ? localize('sub.staleUnsaved', "changed: save to check") : localize('sub.staleRow', "changed: not checked yet");
	}

	// ───────────────────────────── rendering ─────────────────────────────

	private render(): void {
		if (!this.frame) {
			return;
		}
		this.updateViewButtons();
		this.renderActions();
		this.renderEmpty();
		this.renderView();
		this.renderProperties();
		this.renderStatus();
	}

	private renderReportDependent(): void {
		if (this.view !== 'data') {
			this.renderView();
		}
		this.renderProperties();
		this.renderStatus();
	}

	private onMainResized(): void {
		const size = `${this.viewElement.clientWidth}x${this.viewElement.clientHeight}`;
		if (size !== this.lastSize && this.view !== 'data') {
			this.renderView();
		}
	}

	private updateViewButtons(): void {
		const usable = !!this.document;
		this.viewControl.disabled = !usable;
		this.viewControl.selectedId = this.view;
	}

	private renderActions(): void {
		const frame = this.frame;
		if (!frame) {
			return;
		}
		const usable = !!this.document;
		const picked = this.selectedColumns.size;
		this.addFootingAction.label = picked > 1 ? localize('sub.addCombined', "Add Combined Footing under the {0} Selected Columns", picked)
			: picked === 1 ? localize('sub.addFooting', "Add Footing under the Selected Columns")
				: localize('sub.addFootingsAll', "Add Footings under the Columns without a Foundation");
		this.addTieAction.enabled = this.selectedFoundations.length === 2;
		this.makeCapAction.enabled = this.selectedPiles.size > 0;
		this.makeCapAction.label = this.selectedPiles.size ? localize('sub.makeCapCount', "Make Pile Cap from the {0} Selected Piles", this.selectedPiles.size) : localize('sub.makeCap', "Make Pile Cap from the Selected Piles");
		this.pileGroupAction.enabled = this.selectedColumns.size > 0;
		this.placePilesAction.checked = this.tool === 'pile';
		this.gradeBeamAction.checked = this.tool === 'beam';
		this.deleteAction.enabled = this.selectedFoundations.length > 0 || this.selectedTieBeam !== undefined || this.selectedPiles.size > 0;
		this.deleteAction.label = this.selectedPiles.size ? localize('sub.deletePiles', "Delete {0} Piles", this.selectedPiles.size) : this.selectedTieBeam !== undefined
			? localize('sub.deleteNamed', "Delete {0}", this.document?.tieBeams[this.selectedTieBeam]?.id ?? '')
			: this.selectedFoundations.length === 1 ? localize('sub.deleteNamed', "Delete {0}", this.document?.foundations[this.selectedFoundations[0]]?.id ?? '')
				: localize('sub.delete', "Delete");
		const checkable = !!(this.document?.foundations.length || this.document?.slopes?.length);
		this.recomputeAction.enabled = checkable;
		this.saveAndCheckAction.enabled = checkable;
		this.saveAndCheckAction.tooltip = this.input?.isDirty()
			? localize('sub.saveAndCheckDirty', "Save the edits and check the foundations (the checks read the saved file)")
			: localize('sub.saveAndCheckClean', "Check the foundations again");
		const primary: IAction[] = usable ? [
			this.addFootingAction, this.addPileCapAction, this.addRaftAction,
			this.pileGridAction, this.placePilesAction, this.pileGroupAction, this.makeCapAction, this.gradeBeamAction,
			this.sizeAction, this.saveAndCheckAction, this.deleteAction, frame.togglePropertiesAction,
		] : [frame.togglePropertiesAction];
		const secondary: IAction[] = usable ? [
			this.addTieAction, this.connectAction, this.addStripAction, this.addPileTypeAction, this.selectAllAction, this.migrateAction, new Separator(), this.recomputeAction,
		] : [];
		if (this.developerMode || this.parseError) {
			if (secondary.length) {
				secondary.push(new Separator());
			}
			secondary.push(this.openTextAction);
		}
		const key = `${primary.map(a => a.id).join()}|${secondary.map(a => a.id).join()}`;
		if (key !== this.actionsKey) {
			this.actionsKey = key;
			frame.setActions(primary, secondary);
		}
	}

	private renderEmpty(): void {
		if (this.parseError) {
			this.frame.setEmpty({
				icon: Codicon.warning,
				title: localize('sub.cannotShow', "The substructure cannot be shown"),
				text: this.parseError,
				actions: [{ label: localize('sub.openText', "Open as Text"), primary: true, run: () => void this.openAsText() }],
			});
		} else if (this.document && !this.document.foundations.length && !this.document.piles.length && !this.document.pileGrid && !this.proposal && !this.document.slopes?.length && !this.context.columns.length) {
			this.frame.setEmpty({
				icon: Codicon.symbolStructure,
				title: localize('sub.emptyNoColumns', "No columns to found yet"),
				text: localize('sub.emptyNoColumnsText', "The foundations stand under the columns of the building model. Build the building model (6 BIM) first; its columns on the base level then appear here."),
				// Alpha 9 L8: a slope of the site can be checked before the building.
				link: { label: localize('sub.emptySlope', "Check a Slope of the Site"), run: () => this.addSlope() },
			});
		} else if (this.document && !this.document.foundations.length && !this.document.piles.length && !this.document.pileGrid && !this.proposal && !this.document.slopes?.length) {
			this.frame.setEmpty({
				icon: Codicon.symbolStructure,
				title: localize('sub.emptyTitle', "No foundations yet"),
				text: localize('sub.emptyText', "{0} columns stand on the base level. Let SAEngine size a footing under each from the analysis reactions and the soil report, bring in the footings drawn in the floor plan, or start with a footing under every column and size them yourself. For bored piles, lay them out on a pile grid of their own and form the caps over them.", this.context.columns.length),
				actions: [
					{ label: localize('sub.size', "Size Footings"), icon: Codicon.wand, primary: true, run: () => void this.sizeAll() },
					{ label: localize('sub.emptyFootings', "Add Footings under All Columns"), icon: Codicon.add, run: () => this.addFootings() },
					{ label: localize('sub.emptyPiles', "Lay Out Piles on a Pile Grid"), icon: Codicon.symbolNumeric, run: () => this.editPileGrid() },
				],
				link: { label: localize('sub.migrate', "Import Footings from the Building Model"), run: () => void this.migrate() },
			});
		} else {
			this.frame.setEmpty(undefined);
		}
	}

	private renderView(): void {
		this.viewDisposables.clear();
		this.inputs.clear();
		this.foundationRows.clear();
		const scroll = this.viewElement.scrollTop;
		clearNode(this.viewElement);
		// C13b: the quantities of the texts drawn below in the display units
		convertTextNodes(this.viewElement);
		this.viewElement.className = `sub-view ${this.view}`;
		this.lastSize = `${this.viewElement.clientWidth}x${this.viewElement.clientHeight}`;
		const document = this.document;
		if (!document) {
			return;
		}
		switch (this.view) {
			case 'plan': this.renderPlanView(document); break;
			case 'data': this.renderDataView(document); break;
			case 'results': this.renderResultsView(document); break;
		}
		this.viewElement.scrollTop = scroll;
		this.renderProblems();
	}

	// ───────────────────────────── plan view ─────────────────────────────

	private renderPlanView(document: ISubstructure): void {
		const view = this.viewElement;
		const header = append(view, $('.sub-view-header'));
		append(header, $('span.sub-view-title', undefined, localize('sub.planTitle', "Base level")));
		// A tool's hint takes the subtitle's place, so the plan does not move when a tool is picked.
		const subtitle = append(header, $(`span.sub-view-subtitle${this.tool === 'select' ? '' : '.sub-tool-hint'}`, { role: this.tool === 'select' ? undefined : 'status' }, this.tool === 'pile'
			? localize('sub.pileToolHint', "Placing {0} piles: click a pile grid crossing, a column or a point (snaps to 50 mm); drag a box to place one at every crossing inside. Escape ends.", this.placeType ?? '')
			: this.tool === 'beam'
				? this.beamStart
					? localize('sub.beamToolNext', "Grade beam from {0}: click the cap or column it runs to. Escape ends.", this.beamStart)
					: localize('sub.beamToolHint', "Grade beams: click a pile cap (or a column on a foundation), then the one it runs to. Escape ends.")
				: localize('sub.planSubtitle', "ground {0} m · founding level {1} m unless set · click a column or foundation, Shift+click to add to the selection",
					formatNumber(this.context.groundLevel / 1000, 2), formatNumber(defaultFoundingLevel(this.context) / 1000, 2))));
		subtitle.title = subtitle.textContent ?? '';

		const drawn = this.context.bimFootings ?? [];
		if (drawn.length && document.foundations.length) {
			// One source of truth: the substructure's foundations; the building model's are left over.
			append(view, $('p.sub-note.warning', undefined, localize('sub.bimFootings', "6 BIM still has footings drawn ({0}). They are not designed or measured: the foundations here are. Delete them from the floor plan so that the 3D view shows these.", drawn.join(', '))));
		}

		if (this.proposal) {
			const banner = append(view, $('.sub-banner.sub-proposal-banner', { role: 'status' }));
			append(banner, $(`span.sub-banner-icon${ThemeIcon.asCSSSelector(Codicon.wand)}`));
			const text = append(banner, $('.sub-banner-text'));
			const count = this.proposal.foundations.length;
			append(text, $('span.sub-banner-title', undefined, count === 1
				? localize('sub.proposalOne', "Proposed size for 1 foundation (dashed)")
				: localize('sub.proposal', "Proposed sizes for {0} foundations (dashed)", count)));
			const [first, ...more] = this.proposal.notes;
			if (first) {
				// The first note says what is proposed and why; the others (each footing's sizing, the
				// footings a raft replaces) fold away so the plan stays in view (N-U12).
				append(text, $('span.sub-banner-detail', undefined, sentences([first])));
				if (more.length) {
					const details = append(text, $<HTMLDetailsElement>('details.sub-banner-more'));
					append(details, $('summary', undefined, more.length === 1 ? localize('sub.proposalMoreOne', "1 more note") : localize('sub.proposalMore', "{0} more notes", more.length)));
					for (const note of more) {
						append(details, $('div.sub-banner-detail', undefined, sentences([note])));
					}
				}
			}
			this.renderProposalTable(text, document, this.proposal);
			const accept = this.viewDisposables.add(new Button(banner, { ...defaultButtonStyles }));
			accept.label = localize('sub.accept', "Accept");
			this.viewDisposables.add(accept.onDidClick(() => this.acceptProposal()));
			const discard = this.viewDisposables.add(new Button(banner, { ...defaultButtonStyles, secondary: true }));
			discard.label = localize('sub.discard', "Discard");
			this.viewDisposables.add(discard.onDidClick(() => this.discardProposal()));
		}

		const legend = append(view, $('.sub-legend'));
		const item = (cls: string, label: string) => {
			const element = append(legend, $('span.sub-legend-item'));
			append(element, $(`span.sub-swatch.${cls}`));
			append(element, $('span', undefined, label));
		};
		item('footing', localize('sub.legendFooting', "Footing"));
		item('cap', localize('sub.legendCap', "Pile cap and piles"));
		item('raft', localize('sub.legendRaft', "Raft"));
		item('tie', localize('sub.legendTie', "Tie beam"));
		if (document.pileGrid) {
			item('pile-grid', localize('sub.legendPileGrid', "Pile grid"));
		}
		item('column', localize('sub.legendColumn', "Column"));
		if (this.context.boreholes.length) {
			item('borehole', localize('sub.legendBorehole', "Borehole"));
		}
		if (this.report) {
			item('band-ok', localize('sub.legendOk', "below 0.9"));
			item('band-warn', localize('sub.legendWarn', "0.9 to 1.0"));
			item('band-fail', localize('sub.legendFail', "above 1.0"));
		}

		const canvas = append(view, $(`.sub-canvas.tool-${this.tool}`));
		const width = Math.max(240, view.clientWidth - 32);
		// What is left below the header, legend and banner (the banner's table grows with the proposal).
		const used = canvas.getBoundingClientRect().top - view.getBoundingClientRect().top + view.scrollTop;
		const height = Math.max(240, view.clientHeight - used - 16);
		// A footing passing all but its bearing check (no qa) is amber, not green (N-U3).
		const band = (r: IFoundationResult | undefined) => r?.ok && r.notChecked?.length ? 'warn' : utilisationBand(r?.utilisation);
		const bands = this.report ? new Map(document.foundations.map(f => [f.id, band(this.resultOf(f))])) : undefined;
		this.drawing = renderPlan(canvas, document, this.context, {
			width, height,
			selectedFoundations: new Set(this.selectedFoundations),
			selectedColumns: this.selectedColumns,
			selectedTieBeam: this.selectedTieBeam,
			selectedPiles: this.selectedPiles,
			beamStart: this.beamStart,
			proposals: this.proposal?.foundations,
			bands,
			utilisations: new Map(document.foundations.flatMap(f => {
				const u = this.resultOf(f)?.utilisation;
				return typeof u === 'number' ? [[f.id, u] as const] : [];
			})),
		});
		this.overlay = undefined;
		this.viewDisposables.add(addDisposableListener(canvas, EventType.POINTER_DOWN, e => this.onPlanDown(e)));
		this.viewDisposables.add(addDisposableListener(canvas, EventType.POINTER_MOVE, e => this.onPlanMove(e)));
		this.viewDisposables.add(addDisposableListener(canvas, EventType.POINTER_UP, e => this.onPlanUp(e)));
		this.viewDisposables.add(addDisposableListener(canvas, EventType.POINTER_LEAVE, () => {
			if (!this.press && this.overlay) {
				this.overlay.replaceChildren();
			}
		}));
	}

	/** What Accept changes: each proposed foundation against the one it replaces (or "new"). */
	private renderProposalTable(parent: HTMLElement, document: ISubstructure, proposal: ISizingProposal): void {
		const table = append(parent, $('table.sub-table.sub-proposal-table'));
		this.tableHead(table, [
			{ label: localize('sub.f.columns', "Columns"), width: 110 }, { label: localize('sub.proposalNow', "Now"), width: 190 },
			{ label: localize('sub.proposalAfter', "After Accept"), width: 190 }, { label: localize('sub.proposalBars', "Bottom bars"), width: 110 },
		]);
		const body = append(table, $('tbody'));
		for (const proposed of proposal.foundations) {
			const columns = new Set(proposed.columns ?? []);
			const replaced = document.foundations.filter(f => (f.columns ?? []).some(c => columns.has(c)));
			const row = append(body, $('tr'));
			append(row, $('td', undefined, (proposed.columns ?? []).join(', ')));
			append(row, $('td', undefined, replaced.length ? replaced.map(f => `${f.id} ${foundationSize(f)}`).join('; ') : localize('sub.proposalNew', "none (new)")));
			append(row, $('td', undefined, `${foundationTypeLabel(proposed.type)} ${foundationSize(proposed)}`));
			const before = replaced[0]?.reinforcement?.bottomX;
			const after = proposed.reinforcement?.bottomX;
			append(row, $('td', undefined, after ? before && formatMesh(before) !== formatMesh(after) ? `${formatMesh(before)} → ${formatMesh(after)}` : formatMesh(after) : '—'));
		}
	}

	// ───────────────────────────── data view ─────────────────────────────

	private renderDataView(document: ISubstructure): void {
		const header = append(this.viewElement, $('.sub-view-header'));
		append(header, $('span.sub-view-title', undefined, localize('sub.dataTitle', "Foundations, piles and tie beams")));
		append(header, $('span.sub-view-subtitle', undefined, localize('sub.dataSubtitle', "Sizes in mm, levels and positions in m; click a row to edit the rest in Properties.")));
		this.renderFoundationTable(document);
		this.renderPileTypeTable(document);
		this.renderPileGroupInteractionSection(document);
		this.renderPiledRaftSection(document);
		this.renderPileDetailTable(document);
		this.renderLoadTestTable(document);
		this.renderPileTable(document);
		this.renderTieBeamTable(document);
		this.renderGroundSlabTable(document);
		this.renderRetainingWallTable(document);
		this.renderExcavationSupport(document);
		this.renderMachineFoundations(document);
		this.renderSlopes(document);
	}

	/** Alpha 9 L8: adds a drawn slope and shows it in the data view. */
	addSlope(): void {
		const document = this.document;
		if (!document) {
			return;
		}
		document.slopes = [...(document.slopes ?? []), newSlope(document, this.context)];
		this.view = 'data';
		this.changed(true);
	}

	/** Adds a retaining wall and shows it in the data view. */
	addRetainingWall(): void {
		const document = this.document;
		if (!document) {
			return;
		}
		document.retainingWalls = [...(document.retainingWalls ?? []), newRetainingWall(document, this.context)];
		this.view = 'data';
		this.changed(true);
	}

	/** Adds an excavation entry and shows it in the data view. */
	addExcavation(): void {
		const document = this.document;
		if (!document) {
			return;
		}
		document.excavations = [...(document.excavations ?? []), newExcavation(document, this.context)];
		this.view = 'data';
		this.changed(true);
	}

	/** Adds a ground-bearing slab and shows it in the data view. */
	addGroundSlab(): void {
		const document = this.document;
		if (!document) {
			return;
		}
		document.groundSlabs.push(newGroundSlab(document, this.context));
		this.view = 'data';
		this.changed(true);
	}

	/** Adds a machine block foundation and shows it in the data view. */
	addMachineFoundation(): void {
		const document = this.document;
		if (!document) {
			return;
		}
		document.machineFoundations = [...(document.machineFoundations ?? []), newMachineFoundation(document, this.context)];
		this.view = 'data';
		this.changed(true);
	}

	private renderRetainingWallTable(document: ISubstructure): void {
		const walls = document.retainingWalls ?? [];
		const section = this.section(localize('sub.retainingWalls', "Retaining walls"), walls.length, {
			label: localize('sub.addRetainingWall', "Add Retaining Wall"),
			run: () => {
				document.retainingWalls = [...walls, newRetainingWall(document, this.context)];
				this.changed(true);
			},
		});
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const lengthField = (key: string, label: string): IFieldSpec => ({ key, label, unit: MM, kind: 'number', min: 0 });
		const levelField = (key: string, label: string): IFieldSpec => ({ key, label, unit: M, kind: 'length' });
		const sizes = [
			lengthField('stemTop', localize('sub.f.stemTop', "Stem top")),
			lengthField('stemBottom', localize('sub.f.stemBottom', "Stem base")),
			lengthField('baseThickness', localize('sub.f.baseThickness', "Base")),
			lengthField('toe', localize('sub.f.toe', "Toe")),
			lengthField('heel', localize('sub.f.heel', "Heel")),
		];
		const top = levelField('topLevel', localize('sub.f.topLevel', "Top"));
		const founding = levelField('foundingLevel', F.foundingLevel.label);
		const pathField: IFieldSpec = { key: 'path', label: localize('sub.f.path', "Path (x, y; ...)"), kind: 'text' };
		const floorsField: IFieldSpec = { key: 'supports', label: localize('sub.f.floors', "Floors (levels; ...)"), kind: 'text' };
		const columns = [
			{ label: F.id.label, width: 64 }, { label: localize('sub.f.wallKind', "Kind"), width: 110 }, { label: pathField.label, unit: M, width: 150 },
			{ label: top.label, unit: M, numeric: true }, { label: founding.label, unit: M, numeric: true, width: 84 },
			...sizes.map(f => ({ label: f.label, unit: MM, numeric: true, width: 64 })),
			{ label: floorsField.label, unit: M, width: 110 }, { label: localize('sub.f.buildingWall', "Building wall"), width: 90 },
			{ label: localize('sub.f.utilisation', "Utilisation"), numeric: true, width: 72 }, { label: '', width: 28 },
		];
		this.tableHead(table, columns);
		const body = append(table, $('tbody'));
		const kinds = [
			{ value: 'cantilever', label: localize('sub.rw.cantilever', "Cantilever") },
			{ value: 'basement', label: localize('sub.rw.basement', "Basement (propped)") },
		];
		const wallOptions = this.context.walls.map(w => ({ value: w.id, label: w.id }));
		const metres = (values: readonly number[]) => values.map(v => formatNumber(v / 1000, 3)).join('; ');
		const parseList = (text: string): number[] | undefined => {
			const values = text.split(';').map(t => t.trim()).filter(t => t).map(Number);
			return values.every(v => Number.isFinite(v)) ? values.map(v => Math.round(v * 1000)) : undefined;
		};
		walls.forEach((wall: IRetainingWall, index) => {
			const row = append(body, $('tr'));
			const path = (field: string) => `retainingWalls.${index}.${field}`;
			append(append(row, $('td')), this.textInput(F.id, wall.id, value => {
				wall.id = String(value ?? '');
				this.changed(false);
			}, path('id')));
			append(append(row, $('td')), this.selectInput(kinds, wall.kind ?? 'cantilever', value => {
				wall.kind = value === 'basement' ? 'basement' : 'cantilever';
				this.changed(true);
			}, path('kind'), localize('sub.f.wallKind', "Kind")));
			const points = wall.path.map(p => `${formatNumber(p[0] / 1000, 3)}, ${formatNumber(p[1] / 1000, 3)}`).join('; ');
			append(append(row, $('td')), this.textInput(pathField, points, value => {
				const parsed = String(value ?? '').split(';').map(t => t.split(',').map(v => Number(v.trim())));
				if (parsed.length >= 2 && parsed.every(p => p.length === 2 && p.every(v => Number.isFinite(v)))) {
					wall.path = parsed.map(p => [Math.round(p[0] * 1000), Math.round(p[1] * 1000)] as [number, number]);
					this.changed(false);
				}
			}, path('path')));
			for (const field of [top, founding]) {
				append(append(row, $('td')), this.textInput(field, wall[field.key], value => {
					if (typeof value === 'number') {
						wall[field.key] = value;
						this.changed(true);
					}
				}, path(field.key)));
			}
			for (const field of sizes) {
				append(append(row, $('td')), this.textInput(field, wall[field.key], value => {
					if (typeof value === 'number') {
						wall[field.key] = value;
					} else {
						delete wall[field.key];
					}
					this.changed(true);
				}, path(field.key)));
			}
			append(append(row, $('td')), this.textInput(floorsField, metres(wall.supports ?? []), value => {
				const levels = parseList(String(value ?? ''));
				if (levels) {
					wall.supports = levels;
					// Not structural: drawn again on each keystroke, "-3; 0" lost its "; 0" (SM-4).
					this.changed(false);
				}
			}, path('supports')));
			append(append(row, $('td')), this.selectInput(wallOptions, wall.wall ?? '', value => {
				if (value) {
					wall.wall = value;
				} else {
					delete wall.wall;
				}
				this.changed(true);
			}, path('wall'), localize('sub.f.buildingWall', "Building wall"), true));
			const result = this.report?.retainingWalls?.find(r => r.id === wall.id);
			const utilisation = result?.utilisation;
			append(row, $(`td.number${result && !result.ok ? '.sub-rw-fail' : ''}`, undefined, typeof utilisation === 'number' ? formatNumber(utilisation, 2) : ''));
			this.removeButton(row, () => {
				document.retainingWalls = walls.filter((_, i) => i !== index);
				this.changed(true);
			});
		});
		if (!walls.length) {
			append(append(body, $('tr')), $('td.sub-muted', { colspan: String(columns.length) }, localize('sub.noRetainingWalls', "None yet. Add a cantilever retaining wall, or a basement wall propped by the floors; the soil comes from 1 Soil Report.")));
		}
	}

	private section(title: string, count: number, add?: { label: string; run: () => void }): HTMLElement {
		const section = append(this.viewElement, $('.sub-section'));
		const heading = append(section, $('.sub-section-heading'));
		append(heading, $('span.sub-section-title', undefined, title));
		append(heading, $('span.sub-section-count', undefined, String(count)));
		if (add) {
			const button = append(heading, $<HTMLButtonElement>('button.sub-add', { type: 'button' }));
			append(button, $(ThemeIcon.asCSSSelector(Codicon.add)));
			append(button, $('span', undefined, add.label));
			this.viewDisposables.add(addDisposableListener(button, EventType.CLICK, () => add.run()));
		}
		return section;
	}

	private tableHead(table: HTMLElement, columns: readonly { label: string; unit?: string; numeric?: boolean; width?: number; title?: string }[]): void {
		const colgroup = append(table, $('colgroup'));
		const head = append(append(table, $('thead')), $('tr'));
		// W4B-17: the columns keep their widths (the table scrolls sideways) rather than the
		// inputs being squeezed at 1366 px ("E:", "Slop").
		table.style.minWidth = `${columns.reduce((sum, column) => sum + (column.width ?? 72), 0)}px`;
		for (const column of columns) {
			append(colgroup, $('col', { style: `width: ${column.width ?? 72}px` }));
			const th = append(head, $(column.numeric ? 'th.number' : 'th'));
			if (column.title) {
				th.title = column.title;
			}
			append(th, $('span', undefined, column.label));
			if (column.unit) {
				append(th, $('span.sub-unit', undefined, displayUnit(column.unit)));
			}
		}
		// C13b: the plain numbers of the columns with a unit in the display units once the rows are in
		// (the inputs show them so themselves: formatField); nothing changes in SI
		convertTableCells(table, columns.map(c => c.unit));
	}

	private removeButton(row: HTMLElement, run: () => void): void {
		const label = localize('sub.removeRow', "Remove");
		const button = append(append(row, $('td.sub-row-actions')), $<HTMLButtonElement>('button.sub-remove', { type: 'button', title: label, 'aria-label': label }));
		append(button, $(ThemeIcon.asCSSSelector(Codicon.trash)));
		this.viewDisposables.add(addDisposableListener(button, EventType.CLICK, e => {
			e.stopPropagation();
			run();
		}));
	}

	private renderFoundationTable(document: ISubstructure): void {
		const section = this.section(localize('sub.foundationsHeading', "Foundations"), document.foundations.length, { label: localize('sub.addFootingShort', "Add Footing"), run: () => this.addFootings() });
		const scroller = append(section, $('.sub-table-scroll'));
		const table = append(scroller, $('table.sub-table.sub-foundations'));
		const columns = [
			{ label: F.id.label, width: 88 }, { label: localize('sub.f.type', "Type"), width: 156 }, { label: localize('sub.f.columns', "Columns"), width: 150 },
			{ label: F.length.label, unit: MM, numeric: true }, { label: F.width.label, unit: MM, numeric: true }, { label: F.thickness.label, unit: MM, numeric: true },
			{ label: F.foundingLevel.label, unit: M, numeric: true, width: 84 }, { label: localize('sub.f.pileType', "Pile type"), width: 84 }, { label: localize('sub.f.piles', "Piles"), numeric: true, width: 48 },
			{ label: localize('sub.f.utilisation', "Utilisation"), numeric: true, width: 84 }, { label: '', width: 28 },
		];
		this.tableHead(table, columns);
		const body = append(table, $('tbody'));
		document.foundations.forEach((f, index) => {
			const row = append(body, $('tr.sub-row', { 'data-index': String(index) }));
			this.foundationRows.set(row, index);
			const path = (field: string) => `foundations.${index}.${field}`;
			append(append(row, $('td')), this.textInput(F.id, f.id, value => this.renameFoundation(f, String(value ?? '')), path('id')));
			append(append(row, $('td')), this.selectInput(FOUNDATION_TYPES.map(t => ({ value: t, label: foundationTypeLabel(t) })), f.type, value => this.setType(f, value as FoundationType), path('type'), localize('sub.f.type', "Type")));
			append(append(row, $('td')), this.columnsInput(f, path('columns')));
			for (const field of [F.length, F.width, F.thickness]) {
				const usable = !(f.type === 'raft' && field !== F.thickness) && !(f.type === 'strip' && field === F.length);
				const td = append(row, $('td'));
				if (usable) {
					append(td, this.textInput(field, f[field.key], value => this.setField(f, field.key, value), path(field.key)));
				} else {
					td.classList.add('sub-muted');
					td.textContent = '—';
				}
			}
			append(append(row, $('td')), this.textInput(F.foundingLevel, f.foundingLevel, value => this.setField(f, 'foundingLevel', value), path('foundingLevel'), formatNumber(defaultFoundingLevel(this.context) / 1000, 3)));
			const pileCell = append(row, $('td'));
			if (f.type === 'pileCap') {
				append(pileCell, this.selectInput(document.pileTypes.map(p => ({ value: p.id, label: p.id })), capPileType(f, document)?.id ?? '', value => this.setPileType(f, value), path('pileType'), localize('sub.f.pileType', "Pile type"), true));
			} else {
				pileCell.classList.add('sub-muted');
				pileCell.textContent = '—';
			}
			append(row, $('td.number', undefined, f.type === 'pileCap' ? String(f.piles?.length ?? 0) : ''));
			this.utilisationCell(row, this.resultOf(f)?.utilisation);
			this.removeButton(row, () => {
				this.selectedFoundations = [index];
				void this.deleteSelection();
			});
			this.viewDisposables.add(addDisposableListener(row, EventType.CLICK, e => {
				if (!(e.target as HTMLElement).closest('input, select, button')) {
					this.selectFoundation(index, e.shiftKey || e.ctrlKey || e.metaKey);
				}
			}));
		});
		if (!document.foundations.length) {
			append(append(body, $('tr')), $('td.sub-muted', { colspan: String(columns.length) }, localize('sub.noRows', "None yet.")));
		}
		this.markSelectedRows();
	}

	private markSelectedRows(): void {
		for (const [row, index] of this.foundationRows) {
			row.classList.toggle('selected', this.selectedFoundations.includes(index));
		}
	}

	private renderPileTypeTable(document: ISubstructure): void {
		const section = this.section(localize('sub.pileTypes', "Pile types"), document.pileTypes.length, { label: localize('sub.addPileType', "Add Pile Type"), run: () => this.addPileType() });
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const columns = [
			{ label: F.id.label, width: 64 }, { label: localize('sub.f.kind', "Kind"), width: 170 }, { label: localize('sub.f.pileShape', "Shape"), width: 90 },
			{ label: F.diameter.label, unit: MM, numeric: true, width: 80 },
			{ label: F.pileLength.label, unit: M, numeric: true }, { label: localize('sub.f.material', "Concrete"), width: 96 },
			{ label: localize('sub.f.pileBars', "Bars"), width: 84 }, { label: localize('sub.f.pileTies', "Ties"), width: 110 },
			{ label: localize('sub.f.headFixity', "Head"), width: 120 }, { label: F.fixityDepth.label, unit: M, numeric: true, width: 80 },
			{ label: localize('sub.f.pileCount', "Piles"), numeric: true, width: 48 }, { label: '', width: 28 },
		];
		this.tableHead(table, columns);
		const body = append(table, $('tbody'));
		document.pileTypes.forEach((pile, index) => {
			const row = append(body, $('tr'));
			const path = (field: string) => `pileTypes.${index}.${field}`;
			append(append(row, $('td')), this.textInput(F.id, pile.id, value => this.renamePileType(pile, String(value ?? '')), path('id')));
			append(append(row, $('td')), this.selectInput(PILE_KINDS.map(k => ({ value: k, label: pileKindLabel(k) })), pile.kind, value => {
				pile.kind = value as IPileType['kind'];
				this.changed(true);
			}, path('kind'), localize('sub.f.kind', "Kind")));
			// Driven precast piles: square (side = the diameter column) or round; the others are round.
			const shape = append(row, $('td'));
			if (pile.kind === 'driven') {
				append(shape, this.selectInput(PILE_SHAPES.map(k => ({ value: k, label: pileShapeLabel(k) })), pile.shape ?? 'square', value => {
					if (value === 'square') {
						delete pile.shape;
					} else {
						pile.shape = value as IPileType['shape'];
					}
					this.changed(true);
				}, path('shape'), localize('sub.f.pileShape', "Shape")));
			}
			append(append(row, $('td')), this.textInput(F.diameter, pile.diameter, value => {
				pile.diameter = typeof value === 'number' ? value : 0;
				this.changed(false);
			}, path('diameter')));
			append(append(row, $('td')), this.textInput(F.pileLength, pile.length, value => {
				pile.length = typeof value === 'number' ? value : 0;
				this.changed(false);
			}, path('length')));
			append(append(row, $('td')), this.materialInput(pile.material, value => {
				if (value) {
					pile.material = value;
					this.changed(true);
				}
			}, path('material'), true));
			append(append(row, $('td')), this.pileBarsInput(pile, path('reinforcement.longitudinal')));
			append(append(row, $('td')), this.pileTiesInput(pile, path('reinforcement.transverse')));
			append(append(row, $('td')), this.selectInput(PILE_FIXITIES.map(k => ({ value: k, label: pileFixityLabel(k) })), pile.headFixity ?? 'fixed', value => {
				pile.headFixity = value as IPileType['headFixity'];
				this.changed(false);
			}, path('headFixity'), localize('sub.f.headFixity', "Head")));
			append(append(row, $('td')), this.textInput(F.fixityDepth, pile.fixityDepth, value => {
				if (typeof value === 'number') {
					pile.fixityDepth = value;
				} else {
					delete pile.fixityDepth;
				}
				this.changed(false);
			}, path('fixityDepth')));
			append(row, $('td.number', undefined, String(document.piles.filter(p => p.type === pile.id).length)));
			this.removeButton(row, () => {
				document.pileTypes.splice(index, 1);
				this.changed(true);
			});
		});
		if (!document.pileTypes.length) {
			append(append(body, $('tr')), $('td.sub-muted', { colspan: String(columns.length) }, localize('sub.noPileTypes', "None yet. A pile cap adds a 500 mm bored pile type to start with.")));
		}
		append(section, $('p.sub-muted', undefined, localize('sub.lateralChecked', "Lateral load on piles is checked by the code pack's rules: the head deflection with the pile a long beam on the soil springs (Hetényi, the line modulus from the soil report), the group ratio of in-line piles, the pile section under the head moment and the axial load, unbraced piles as columns and lateral load tests.")));
	}

	/** Opens the Data view, scrolls to Pile Group Interaction Factors and computes. */
	async runPileGroupInteraction(): Promise<void> {
		this.flush();
		this.view = 'data';
		this.render();
		this.groupIntSection?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
		await this.computePileGroupInteraction();
	}

	/** Opens the Data view, scrolls to Piled Raft (PDR) and computes. */
	async runPiledRaft(): Promise<void> {
		this.flush();
		this.view = 'data';
		this.render();
		this.piledRaftSection?.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
		await this.computePiledRaft();
	}

	private calcNumberInput(parent: HTMLElement, label: string, value: number, onChange: (v: number) => void, step = 'any'): void {
		const box = append(parent, $('.sub-calc-field'));
		append(box, $('span.sub-calc-label', undefined, label));
		const input = append(box, $<HTMLInputElement>('input.sub-input.number', { type: 'number', step, value: String(value), 'aria-label': label }));
		this.viewDisposables.add(addDisposableListener(input, EventType.INPUT, () => {
			const parsed = Number(input.value);
			if (Number.isFinite(parsed)) {
				onChange(parsed);
			}
		}));
	}

	private calcSelectInput(parent: HTMLElement, label: string, options: readonly { value: string; label: string }[], value: string, onChange: (v: string) => void): void {
		const box = append(parent, $('.sub-calc-field'));
		append(box, $('span.sub-calc-label', undefined, label));
		const select = append(box, $<HTMLSelectElement>('select.sub-select', { 'aria-label': label }));
		for (const opt of options) {
			const el = append(select, $<HTMLOptionElement>('option', { value: opt.value }, opt.label));
			el.selected = opt.value === value;
		}
		this.viewDisposables.add(addDisposableListener(select, EventType.CHANGE, () => onChange(select.value)));
	}

	private calcMetrics(parent: HTMLElement, items: readonly { label: string; value: string; status?: 'ok' | 'fail' }[]): void {
		const row = append(parent, $('.sub-calc-metrics'));
		for (const item of items) {
			const card = append(row, $('.sub-calc-metric'));
			append(card, $('span.sub-calc-metric-label', undefined, item.label));
			append(card, $(`span.sub-calc-metric-value${item.status ? `.${item.status}` : ''}`, undefined, item.value));
		}
	}

	private boreholeOptions(): { value: string; label: string }[] {
		const list = this.context.boreholes.map(b => ({ value: b.id, label: b.id }));
		return [{ value: '', label: localize('sub.calc.autoBh', "Auto / First borehole") }, ...list];
	}

	private selectedPileCapPositionsM(document: ISubstructure): number[][] | undefined {
		if (!this.groupIntState.capId) {
			return undefined;
		}
		const cap = document.foundations.find(f => f.id === this.groupIntState.capId && f.type === 'pileCap');
		if (!cap?.piles?.length) {
			return undefined;
		}
		const pileById = new Map(document.piles.map(p => [p.id, p]));
		const coords: number[][] = [];
		for (const pid of cap.piles) {
			const pile = pileById.get(pid);
			if (pile) {
				coords.push([pile.position[0] / 1000, pile.position[1] / 1000]);
			}
		}
		return coords.length ? coords : undefined;
	}

	private async computePileGroupInteraction(): Promise<void> {
		const root = this.projectRoot?.fsPath;
		if (!root || !this.document) {
			return;
		}
		this.groupIntBusy = true;
		this.groupIntError = undefined;
		this.render();
		try {
			const positionsM = this.selectedPileCapPositionsM(this.document);
			const res = await this.commandService.executeCommand<Record<string, unknown>>(
				'saengine.engine.request',
				'substructure/pileGroupInteraction',
				{
					projectRoot: root,
					borehole: this.groupIntState.borehole || undefined,
					nx: Math.max(1, Math.round(this.groupIntState.nx)),
					ny: Math.max(1, Math.round(this.groupIntState.ny)),
					spacingMm: this.groupIntState.spacingMm,
					diameterMm: this.groupIntState.diameterMm,
					lengthM: this.groupIntState.lengthM,
					totalLoadKn: this.groupIntState.totalLoadKn,
					mxKnm: this.groupIntState.mxKnm,
					myKnm: this.groupIntState.myKnm,
					soilModulusMpa: this.groupIntState.soilModulusMpa,
					capStiffness: this.groupIntState.capStiffness,
					pileModulusMpa: this.groupIntState.pileModulusMpa,
					structureType: this.document.design?.structureType ?? 'rcc',
					...(positionsM ? { positionsM } : {}),
				},
			);
			this.groupIntResult = res ?? undefined;
		} catch (e) {
			this.groupIntError = e instanceof Error ? e.message : String(e);
		} finally {
			this.groupIntBusy = false;
			this.render();
		}
	}

	private async computePiledRaft(): Promise<void> {
		const root = this.projectRoot?.fsPath;
		if (!root || !this.document) {
			return;
		}
		this.piledRaftBusy = true;
		this.piledRaftError = undefined;
		this.render();
		try {
			const res = await this.commandService.executeCommand<Record<string, unknown>>(
				'saengine.engine.request',
				'substructure/piledRaft',
				{
					projectRoot: root,
					borehole: this.piledRaftState.borehole || undefined,
					raftBM: this.piledRaftState.raftBM,
					raftLM: this.piledRaftState.raftLM,
					raftThicknessMm: this.piledRaftState.raftThicknessMm,
					foundingDepthM: this.piledRaftState.foundingDepthM,
					totalLoadKn: this.piledRaftState.totalLoadKn,
					nx: Math.max(1, Math.round(this.piledRaftState.nx)),
					ny: Math.max(1, Math.round(this.piledRaftState.ny)),
					spacingMm: this.piledRaftState.spacingMm,
					diameterMm: this.piledRaftState.diameterMm,
					lengthM: this.piledRaftState.lengthM,
					soilModulusMpa: this.piledRaftState.soilModulusMpa,
					concreteFcMpa: this.piledRaftState.concreteFcMpa,
					springModel: this.piledRaftState.springModel,
					targetPileSharePct: this.piledRaftState.targetPileSharePct,
					structureType: this.document.design?.structureType ?? 'rcc',
				},
			);
			this.piledRaftResult = res ?? undefined;
		} catch (e) {
			this.piledRaftError = e instanceof Error ? e.message : String(e);
		} finally {
			this.piledRaftBusy = false;
			this.render();
		}
	}

	private renderPileGroupInteractionSection(document: ISubstructure): void {
		const caps = document.foundations.filter(f => f.type === 'pileCap');
		const section = this.section(
			localize('sub.groupIntHeading', "Pile group settlement by interaction factors"),
			this.groupIntState.capId ? (caps.find(c => c.id === this.groupIntState.capId)?.piles?.length ?? 0) : Math.max(1, Math.round(this.groupIntState.nx)) * Math.max(1, Math.round(this.groupIntState.ny)),
			{
				label: this.groupIntBusy ? localize('sub.groupInt.computing', "Computing…") : localize('sub.computeInteraction', "Compute Interaction Factors"),
				run: () => { void this.computePileGroupInteraction(); },
			},
		);
		this.groupIntSection = section;

		const grid = append(section, $('.sub-calc-grid'));
		const capOpts = [
			{ value: '', label: localize('sub.calc.customGrid', "Custom grid") },
			...caps.map(c => ({ value: c.id, label: `${c.id} (${c.piles?.length ?? 0} piles)` })),
		];
		this.calcSelectInput(grid, localize('sub.calc.pileGroupSource', "Pile layout"), capOpts, this.groupIntState.capId, v => {
			this.groupIntState.capId = v;
			const cap = caps.find(c => c.id === v);
			if (cap) {
				const pt = capPileType(cap, document);
				if (pt) {
					this.groupIntState.diameterMm = pt.diameter;
					this.groupIntState.lengthM = pt.length / 1000;
				}
			}
			this.render();
		});
		this.calcSelectInput(grid, localize('sub.calc.capStiffness', "Cap stiffness"), [
			{ value: 'rigid', label: localize('sub.calc.rigidCap', "Rigid") },
			{ value: 'flexible', label: localize('sub.calc.flexibleCap', "Flexible") },
		], this.groupIntState.capStiffness, v => { this.groupIntState.capStiffness = v === 'flexible' ? 'flexible' : 'rigid'; });
		this.calcNumberInput(grid, localize('sub.calc.soilEs', "Soil modulus Es (MPa)"), this.groupIntState.soilModulusMpa, v => { this.groupIntState.soilModulusMpa = v; });
		this.calcNumberInput(grid, localize('sub.calc.totalLoad', "Total load (kN)"), this.groupIntState.totalLoadKn, v => { this.groupIntState.totalLoadKn = v; });
		if (!this.groupIntState.capId) {
			this.calcNumberInput(grid, localize('sub.calc.nx', "Piles X (nx)"), this.groupIntState.nx, v => { this.groupIntState.nx = v; }, '1');
			this.calcNumberInput(grid, localize('sub.calc.ny', "Piles Y (ny)"), this.groupIntState.ny, v => { this.groupIntState.ny = v; }, '1');
			this.calcNumberInput(grid, localize('sub.calc.spacingMm', "Spacing (mm)"), this.groupIntState.spacingMm, v => { this.groupIntState.spacingMm = v; });
		}
		this.calcNumberInput(grid, localize('sub.calc.diameterMm', "Diameter (mm)"), this.groupIntState.diameterMm, v => { this.groupIntState.diameterMm = v; });
		this.calcNumberInput(grid, localize('sub.calc.lengthM', "Pile length (m)"), this.groupIntState.lengthM, v => { this.groupIntState.lengthM = v; });
		this.calcNumberInput(grid, localize('sub.calc.mxKnm', "Moment Mx (kN·m)"), this.groupIntState.mxKnm, v => { this.groupIntState.mxKnm = v; });
		this.calcNumberInput(grid, localize('sub.calc.myKnm', "Moment My (kN·m)"), this.groupIntState.myKnm, v => { this.groupIntState.myKnm = v; });
		this.calcSelectInput(grid, localize('sub.calc.borehole', "Borehole"), this.boreholeOptions(), this.groupIntState.borehole, v => { this.groupIntState.borehole = v; });

		if (this.groupIntError) {
			append(section, $('p.sub-note.error', undefined, this.groupIntError));
		}
		const res = this.groupIntResult;
		if (!res) {
			append(section, $('p.sub-muted', undefined, localize('sub.groupIntHint', "Computes Randolph-Wroth single-pile stiffness, logarithmic interaction factors α(s), per-pile settlements and rigid/flexible cap load sharing.")));
			return;
		}
		const problems = Array.isArray(res.problems) ? res.problems.map(String) : [];
		for (const p of problems) {
			append(section, $('p.sub-note.error', undefined, p));
		}
		const share = (res.loadShare ?? {}) as Record<string, number>;
		const ok = res.ok !== false;
		if (typeof res.maxSettlementMm === 'number') {
			this.calcMetrics(section, [
				{ label: localize('sub.calc.maxSettle', "Max settlement"), value: `${formatNumber(res.maxSettlementMm, 2)} mm`, status: ok ? 'ok' : 'fail' },
				{ label: localize('sub.calc.diffSettle', "Differential"), value: `${formatNumber(Number(res.differentialMm ?? 0), 2)} mm` },
				{ label: localize('sub.calc.tilt', "Cap tilt / δ/L"), value: `${formatNumber(Number(res.capTiltPerMille ?? 0), 3)} ‰` },
				{ label: localize('sub.calc.rs', "Group ratio Rs"), value: formatNumber(Number(res.settlementRatioRs ?? 1), 3) },
				{ label: localize('sub.calc.eff', "Efficiency ηw"), value: formatNumber(Number(res.groupEfficiency ?? 1), 3) },
				{ label: localize('sub.calc.cornerCentre', "Corner / centre load"), value: typeof share.cornerToCentreRatio === 'number' ? formatNumber(share.cornerToCentreRatio, 2) : '—' },
			]);
		}
		const checks = Array.isArray(res.checks) ? (res.checks as readonly ISubstructureCheck[]) : [];
		if (checks.length) {
			this.appendCheckTable(section, checks, () => '');
		}
		const pileRows = Array.isArray(res.piles) ? (res.piles as readonly Record<string, unknown>[]) : [];
		if (pileRows.length) {
			const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table.sub-result-table'));
			this.tableHead(table, [
				{ label: localize('sub.pile', "Pile"), width: 56 },
				{ label: localize('sub.calc.role', "Role"), width: 80 },
				{ label: 'X', unit: M, numeric: true, width: 64 },
				{ label: 'Y', unit: M, numeric: true, width: 64 },
				{ label: localize('sub.calc.pileLoad', "Load"), unit: localize('sub.unit.kn', "kN"), numeric: true, width: 84 },
				{ label: localize('sub.calc.sharePct', "Share"), unit: '%', numeric: true, width: 72 },
				{ label: localize('sub.calc.settlement', "Settlement"), unit: MM, numeric: true, width: 88 },
			]);
			const tbody = append(table, $('tbody'));
			for (const pr of pileRows) {
				const tr = append(tbody, $('tr'));
				append(tr, $('td', undefined, String(pr.id ?? '')));
				append(tr, $('td', undefined, String(pr.role ?? '')));
				append(tr, $('td.number', undefined, formatNumber(Number(pr.xM ?? 0), 2)));
				append(tr, $('td.number', undefined, formatNumber(Number(pr.yM ?? 0), 2)));
				append(tr, $('td.number', undefined, formatNumber(Number(pr.loadKn ?? 0), 1)));
				append(tr, $('td.number', undefined, formatNumber(Number(pr.sharePct ?? 0), 1)));
				append(tr, $('td.number', undefined, formatNumber(Number(pr.settlementMm ?? 0), 2)));
			}
		}
		for (const note of Array.isArray(res.notes) ? res.notes.map(String) : []) {
			append(section, $('p.sub-note', undefined, note));
		}
	}

	private renderPiledRaftSection(document: ISubstructure): void {
		const rafts = document.foundations.filter(f => f.type === 'raft');
		const section = this.section(
			localize('sub.piledRaftHeading', "Piled raft (Poulos-Davis-Randolph)"),
			Math.max(1, Math.round(this.piledRaftState.nx)) * Math.max(1, Math.round(this.piledRaftState.ny)),
			{
				label: this.piledRaftBusy ? localize('sub.piledRaft.computing', "Computing…") : localize('sub.computePiledRaft', "Compute Piled Raft"),
				run: () => { void this.computePiledRaft(); },
			},
		);
		this.piledRaftSection = section;

		const grid = append(section, $('.sub-calc-grid'));
		const raftOpts = [
			{ value: '', label: localize('sub.calc.customRaft', "Custom raft") },
			...rafts.map(r => ({ value: r.id, label: r.id })),
		];
		this.calcSelectInput(grid, localize('sub.calc.raftSource', "Raft"), raftOpts, this.piledRaftState.raftId, v => {
			this.piledRaftState.raftId = v;
			const raft = rafts.find(r => r.id === v);
			if (raft?.outline?.length) {
				const xs = raft.outline.map(p => p[0]);
				const ys = raft.outline.map(p => p[1]);
				this.piledRaftState.raftBM = Math.max(1, Number(((Math.max(...xs) - Math.min(...xs)) / 1000).toFixed(2)));
				this.piledRaftState.raftLM = Math.max(1, Number(((Math.max(...ys) - Math.min(...ys)) / 1000).toFixed(2)));
			}
			if (raft?.thickness) {
				this.piledRaftState.raftThicknessMm = raft.thickness;
			}
			this.render();
		});
		this.calcSelectInput(grid, localize('sub.calc.springModel', "Pile spring model"), [
			{ value: 'loadTransfer', label: localize('sub.calc.loadTransfer', "Load-transfer (t-z, q-z)") },
			{ value: 'elastic', label: localize('sub.calc.elasticSpring', "Linear elastic (Randolph-Wroth)") },
		], this.piledRaftState.springModel, v => { this.piledRaftState.springModel = v === 'elastic' ? 'elastic' : 'loadTransfer'; });
		this.calcNumberInput(grid, localize('sub.calc.targetShare', "Target pile share (%)"), this.piledRaftState.targetPileSharePct, v => { this.piledRaftState.targetPileSharePct = v; });
		this.calcNumberInput(grid, localize('sub.calc.soilEs', "Soil modulus Es (MPa)"), this.piledRaftState.soilModulusMpa, v => { this.piledRaftState.soilModulusMpa = v; });
		this.calcNumberInput(grid, localize('sub.calc.raftB', "Raft width B (m)"), this.piledRaftState.raftBM, v => { this.piledRaftState.raftBM = v; });
		this.calcNumberInput(grid, localize('sub.calc.raftL', "Raft length L (m)"), this.piledRaftState.raftLM, v => { this.piledRaftState.raftLM = v; });
		this.calcNumberInput(grid, localize('sub.calc.raftThick', "Raft thickness (mm)"), this.piledRaftState.raftThicknessMm, v => { this.piledRaftState.raftThicknessMm = v; });
		this.calcNumberInput(grid, localize('sub.calc.totalLoad', "Total load (kN)"), this.piledRaftState.totalLoadKn, v => { this.piledRaftState.totalLoadKn = v; });
		this.calcNumberInput(grid, localize('sub.calc.nx', "Piles X (nx)"), this.piledRaftState.nx, v => { this.piledRaftState.nx = v; }, '1');
		this.calcNumberInput(grid, localize('sub.calc.ny', "Piles Y (ny)"), this.piledRaftState.ny, v => { this.piledRaftState.ny = v; }, '1');
		this.calcNumberInput(grid, localize('sub.piledRaft.spacingMm', "Pile spacing (mm)"), this.piledRaftState.spacingMm, v => { this.piledRaftState.spacingMm = v; });
		this.calcNumberInput(grid, localize('sub.piledRaft.diameterMm', "Pile diameter (mm)"), this.piledRaftState.diameterMm, v => { this.piledRaftState.diameterMm = v; });
		this.calcNumberInput(grid, localize('sub.calc.lengthM', "Pile length (m)"), this.piledRaftState.lengthM, v => { this.piledRaftState.lengthM = v; });
		this.calcSelectInput(grid, localize('sub.calc.borehole', "Borehole"), this.boreholeOptions(), this.piledRaftState.borehole, v => { this.piledRaftState.borehole = v; });

		if (this.piledRaftError) {
			append(section, $('p.sub-note.error', undefined, this.piledRaftError));
		}
		const res = this.piledRaftResult;
		if (!res) {
			append(section, $('p.sub-muted', undefined, localize('sub.piledRaftHint', "Combines raft stiffness Kr, pile group stiffness Kp and raft-pile interaction αrp into a tri-linear PDR load-settlement check.")));
			return;
		}
		const problems = Array.isArray(res.problems) ? res.problems.map(String) : [];
		for (const p of problems) {
			append(section, $('p.sub-note.error', undefined, p));
		}
		const ok = res.ok !== false;
		if (typeof res.settlementMm === 'number') {
			this.calcMetrics(section, [
				{ label: localize('sub.calc.pileShare', "Pile load share"), value: `${formatNumber(Number(res.pileSharePct ?? 0), 1)}%` },
				{ label: localize('sub.calc.raftShare', "Raft load share"), value: `${formatNumber(Number(res.raftSharePct ?? 0), 1)}%` },
				{ label: localize('sub.calc.settlement', "Settlement"), value: `${formatNumber(res.settlementMm, 2)} mm`, status: ok ? 'ok' : 'fail' },
				{ label: localize('sub.piledRaft.diffSettle', "Differential est."), value: `${formatNumber(Number(res.differentialMm ?? 0), 2)} mm` },
				{ label: localize('sub.calc.avgPileLoad', "Mean pile load"), value: `${formatNumber(Number(res.avgPileLoadKn ?? 0), 1)} kN` },
				{ label: localize('sub.calc.raftPressure', "Raft contact"), value: `${formatNumber(Number(res.raftContactPressureKpa ?? 0), 1)} kPa` },
				{ label: localize('sub.calc.kpr', "Stiffness Kpr"), value: `${formatNumber(Number(res.kprKnPerM ?? 0), 0)} kN/m` },
				{ label: localize('sub.calc.stage', "PDR stage"), value: String(res.stage ?? 'elastic') },
			]);
		}
		const checks = Array.isArray(res.checks) ? (res.checks as readonly ISubstructureCheck[]) : [];
		if (checks.length) {
			this.appendCheckTable(section, checks, () => '');
		}
		const curve = Array.isArray(res.curve) ? (res.curve as readonly Record<string, unknown>[]) : [];
		if (curve.length) {
			const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table.sub-result-table'));
			this.tableHead(table, [
				{ label: localize('sub.calc.curveStage', "Tri-linear stage"), width: 180 },
				{ label: localize('sub.calc.curveLoad', "Total load"), unit: localize('sub.unit.kn', "kN"), numeric: true, width: 100 },
				{ label: localize('sub.calc.settlement', "Settlement"), unit: MM, numeric: true, width: 100 },
			]);
			const tbody = append(table, $('tbody'));
			for (const pt of curve) {
				const tr = append(tbody, $('tr'));
				append(tr, $('td', undefined, String(pt.stage ?? '')));
				append(tr, $('td.number', undefined, formatNumber(Number(pt.loadKn ?? 0), 1)));
				append(tr, $('td.number', undefined, formatNumber(Number(pt.settlementMm ?? 0), 2)));
			}
		}
		for (const note of Array.isArray(res.notes) ? res.notes.map(String) : []) {
			append(section, $('p.sub-note', undefined, note));
		}
	}

	/** The pile types' detailing and lateral inputs: placement and driving, cage, casing,
	 * unbraced length and the allowable head deflection (the code pack's rules check them). */
	private renderPileDetailTable(document: ISubstructure): void {
		if (!document.pileTypes.length) {
			return;
		}
		const section = this.section(localize('sub.pileDetails', "Pile detailing and lateral load"), document.pileTypes.length);
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const columns = [
			{ label: F.id.label, width: 64 }, { label: localize('sub.f.placement', "Concrete / driving"), width: 170 },
			{ label: F.tipDiameter.label, unit: MM, numeric: true, width: 72 }, { label: F.reinforcedLength.label, unit: M, numeric: true, width: 80 },
			{ label: F.casingDepth.label, unit: M, numeric: true, width: 80 }, { label: F.unbracedLength.label, unit: M, numeric: true, width: 80 },
			{ label: F.lateralDeflection.label, unit: MM, numeric: true, width: 80 },
		];
		this.tableHead(table, columns);
		const body = append(table, $('tbody'));
		const optional = (pile: IPileType, field: keyof IPileType & string) => (value: number | string | undefined) => {
			if (typeof value === 'number') {
				pile[field] = value;
			} else {
				delete pile[field];
			}
			this.changed(false);
		};
		document.pileTypes.forEach((pile, index) => {
			const row = append(body, $('tr'));
			const path = (field: string) => `pileTypes.${index}.${field}`;
			append(row, $('td', undefined, pile.id));
			const cell = append(row, $('td'));
			if (pile.kind === 'driven') {
				append(cell, this.selectInput([
					{ value: 'easy', label: localize('sub.driving.easy', "Easy driving") },
					{ value: 'hard', label: localize('sub.driving.hard', "Hard driving") },
				], pile.hardDriving ? 'hard' : 'easy', value => {
					if (value === 'hard') {
						pile.hardDriving = true;
					} else {
						delete pile.hardDriving;
					}
					this.changed(false);
				}, path('hardDriving'), localize('sub.f.hardDriving', "Driving")));
			} else {
				append(cell, this.selectInput(PILE_PLACEMENTS.map(k => ({ value: k, label: pilePlacementLabel(k) })), pile.placement ?? 'submerged', value => {
					if (value === 'submerged') {
						delete pile.placement;
					} else {
						pile.placement = value as IPileType['placement'];
					}
					this.changed(false);
				}, path('placement'), localize('sub.f.placement', "Concrete / driving")));
			}
			const tip = append(row, $('td'));
			if (pile.kind === 'drivenCastInPlace') {
				append(tip, this.textInput(F.tipDiameter, pile.tipDiameter, optional(pile, 'tipDiameter'), path('tipDiameter')));
			}
			append(append(row, $('td')), this.textInput(F.reinforcedLength, pile.reinforcedLength, optional(pile, 'reinforcedLength'), path('reinforcedLength'), localize('sub.fullLength', "full")));
			const casing = append(row, $('td'));
			if (pile.kind === 'bored') {
				append(casing, this.textInput(F.casingDepth, pile.casingDepth, optional(pile, 'casingDepth'), path('casingDepth')));
			}
			append(append(row, $('td')), this.textInput(F.unbracedLength, pile.unbracedLength, optional(pile, 'unbracedLength'), path('unbracedLength')));
			append(append(row, $('td')), this.textInput(F.lateralDeflection, pile.lateralDeflection, optional(pile, 'lateralDeflection'), path('lateralDeflection'), localize('sub.codePack', "code pack")));
		});
		appendPropertyNote(section, localize('sub.pileDetailsNote', "The code pack's pile rules check the concrete, bars, ties, cover and cage of each kind, the head deflection on the soil springs (with the group ratio of in-line piles) and unbraced piles as columns."));
	}

	/** Static pile load tests at the site: each one's pile type, kind, stage and curve. */
	private renderLoadTestTable(document: ISubstructure): void {
		const tests = document.loadTests ?? [];
		if (!document.pileTypes.length && !tests.length) {
			return;
		}
		const section = this.section(localize('sub.loadTests', "Pile load tests"), tests.length, {
			label: localize('sub.addLoadTest', "Add Load Test"),
			run: () => {
				(document.loadTests ??= []).push(newLoadTest(document));
				this.changed(true);
			},
		});
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const columns = [
			{ label: F.testId.label, width: 64 }, { label: localize('sub.f.pileType', "Pile type"), width: 96 },
			{ label: localize('sub.f.testKind', "Kind"), width: 120 }, { label: localize('sub.f.testStage', "Stage"), width: 170 },
			{ label: localize('sub.f.testGroup', "On"), width: 96 }, { label: F.testCurve.label, width: 320 },
			{ label: F.breakLoad.label, unit: localize('sub.unit.kn', "kN"), numeric: true, width: 80 },
			{ label: F.bulbDiameter.label, unit: MM, numeric: true, width: 72 }, { label: '', width: 28 },
		];
		this.tableHead(table, columns);
		const body = append(table, $('tbody'));
		tests.forEach((test, index) => {
			const row = append(body, $('tr'));
			const path = (field: string) => `loadTests.${index}.${field}`;
			append(append(row, $('td')), this.textInput(F.testId, test.id, value => {
				if (value) {
					test.id = String(value);
					this.changed(false);
				}
			}, path('id')));
			append(append(row, $('td')), this.selectInput(document.pileTypes.map(p => ({ value: p.id, label: p.id })), test.pileType, value => {
				test.pileType = value;
				this.changed(true);
			}, path('pileType'), localize('sub.f.pileType', "Pile type")));
			append(append(row, $('td')), this.selectInput(PILE_TEST_KINDS.map(k => ({ value: k, label: pileTestKindLabel(k) })), test.kind ?? 'compression', value => {
				test.kind = value as IPileLoadTest['kind'];
				this.changed(true);
			}, path('kind'), localize('sub.f.testKind', "Kind")));
			append(append(row, $('td')), this.selectInput(PILE_TEST_STAGES.map(k => ({ value: k, label: pileTestStageLabel(k) })), test.test ?? 'initial', value => {
				test.test = value as IPileLoadTest['test'];
				this.changed(false);
			}, path('test'), localize('sub.f.testStage', "Stage")));
			append(append(row, $('td')), this.selectInput([
				{ value: 'single', label: localize('sub.test.single', "Single pile") },
				{ value: 'group', label: localize('sub.test.group', "Pile group") },
			], test.group ? 'group' : 'single', value => {
				if (value === 'group') {
					test.group = true;
				} else {
					delete test.group;
				}
				this.changed(false);
			}, path('group'), localize('sub.f.testGroup', "On")));
			const curve: HTMLInputElement = this.textInput(F.testCurve, formatTestCurve(test.points ?? []), value => {
				const points = parseTestCurve(String(value ?? ''));
				this.markInvalid(curve, points ? undefined : localize('sub.testCurveInvalid', "Pairs of load (kN) and movement (mm), not negative, separated by ';'."));
				if (points) {
					test.points = points;
					this.changed(false);
				}
			}, path('points'), '0 0; 500 2.1; 1000 4.8');
			append(append(row, $('td')), curve);
			for (const field of [F.breakLoad, F.bulbDiameter]) {
				append(append(row, $('td')), this.textInput(field, test[field.key], value => {
					if (typeof value === 'number') {
						test[field.key] = value;
					} else {
						delete test[field.key];
					}
					this.changed(false);
				}, path(field.key)));
			}
			this.removeButton(row, () => {
				tests.splice(index, 1);
				this.changed(true);
			});
		});
		if (!tests.length) {
			append(append(body, $('tr')), $('td.sub-muted', { colspan: String(columns.length) }, localize('sub.noLoadTests', "None yet. A compression test of a pile type lets its capacity take the code pack's factor of safety with a load test, and caps its allowable load at the test's safe load.")));
		}
	}

	/** The piles placed in plan: mark, pile type, position and the cap each is under. */
	private renderPileTable(document: ISubstructure): void {
		const section = this.section(localize('sub.pilesHeading', "Piles"), document.piles.length, { label: localize('sub.placePilesShort', "Place Piles"), run: () => this.setTool('pile') });
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const columns = [
			{ label: localize('sub.f.mark', "Mark"), width: 64 }, { label: localize('sub.f.pileType', "Pile type"), width: 96 },
			{ label: F.pileX.label, unit: M, numeric: true, width: 84 }, { label: F.pileY.label, unit: M, numeric: true, width: 84 },
			{ label: localize('sub.f.cap', "Cap"), width: 64 }, { label: '', width: 28 },
		];
		this.tableHead(table, columns);
		const body = append(table, $('tbody'));
		const caps = pileCaps(document);
		document.piles.forEach((pile, index) => {
			const row = append(body, $('tr.sub-row'));
			row.classList.toggle('selected', this.selectedPiles.has(pile.id));
			const path = (field: string) => `piles.${index}.${field}`;
			append(append(row, $('td')), this.textInput(F.id, pile.id, value => this.renamePile(pile, String(value ?? '')), path('id')));
			append(append(row, $('td')), this.selectInput(document.pileTypes.map(p => ({ value: p.id, label: p.id })), pile.type, value => {
				pile.type = value;
				this.changed(true);
			}, path('type'), localize('sub.f.pileType', "Pile type")));
			for (const [field, axis] of [[F.pileX, 0], [F.pileY, 1]] as const) {
				append(append(row, $('td')), this.textInput(field, pile.position[axis], value => this.setPilePosition(pile, axis, value), path(`position.${axis}`)));
			}
			append(row, $(caps.has(pile.id) ? 'td' : 'td.sub-muted', undefined, caps.get(pile.id) ?? localize('sub.noCap', "none")));
			this.removeButton(row, () => {
				this.selectedPiles = new Set([pile.id]);
				void this.deleteSelection();
			});
			this.viewDisposables.add(addDisposableListener(row, EventType.CLICK, e => {
				if (!(e.target as HTMLElement).closest('input, select, button')) {
					this.selectPile(pile.id, e.shiftKey || e.ctrlKey || e.metaKey);
				}
			}));
		});
		if (!document.piles.length) {
			append(append(body, $('tr')), $('td.sub-muted', { colspan: String(columns.length) }, localize('sub.noPiles', "None yet. Place piles on the pile grid in the plan, or a pile group under a column.")));
		}
	}

	private renamePile(pile: IPile, id: string): void {
		const old = pile.id;
		pile.id = id;
		for (const f of this.document?.foundations ?? []) {
			if (f.piles?.includes(old)) {
				f.piles = f.piles.map(p => p === old ? id : p);
			}
		}
		if (this.selectedPiles.delete(old)) {
			this.selectedPiles.add(id);
		}
		this.changed(false);
	}

	private setPilePosition(pile: IPile, axis: 0 | 1, value: number | string | undefined): void {
		if (typeof value !== 'number' || !this.document) {
			return;
		}
		const position: Point = [...pile.position] as Point;
		position[axis] = value;
		pile.position = position;
		const cap = this.document.foundations.find(f => f.type === 'pileCap' && f.piles?.includes(pile.id));
		if (cap) {
			refitCap(this.document, cap);
		}
		this.changed(false);
	}

	private renderTieBeamTable(document: ISubstructure): void {
		const section = this.section(localize('sub.tieBeams', "Tie beams"), document.tieBeams.length, document.foundations.length >= 2 ? {
			label: localize('sub.addTieShort', "Add Tie Beam"),
			run: () => {
				const [a, b] = this.selectedFoundations.length === 2 ? this.selectedFoundations.map(i => document.foundations[i].id) : [document.foundations[0].id, document.foundations[1].id];
				document.tieBeams.push(newTieBeam(document, this.context, a, b));
				this.changed(true);
			},
		} : undefined);
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const columns = [
			{ label: F.id.label, width: 64 }, { label: localize('sub.f.from', "From"), width: 84 }, { label: localize('sub.f.to', "To"), width: 84 },
			{ label: localize('sub.f.beamType', "Beam type"), width: 150 }, { label: F.level.label, unit: M, numeric: true }, { label: localize('sub.f.span', "Span"), unit: M, numeric: true, width: 64 }, { label: '', width: 28 },
		];
		this.tableHead(table, columns);
		const body = append(table, $('tbody'));
		const foundationOptions = document.foundations.map(f => ({ value: f.id, label: f.id }));
		document.tieBeams.forEach((tie, index) => {
			const row = append(body, $('tr'));
			const path = (field: string) => `tieBeams.${index}.${field}`;
			append(append(row, $('td')), this.textInput(F.id, tie.id, value => {
				tie.id = String(value ?? '');
				this.changed(false);
			}, path('id')));
			for (const end of ['from', 'to'] as const) {
				append(append(row, $('td')), this.selectInput(foundationOptions, tie[end], value => {
					tie[end] = value;
					this.changed(true);
				}, path(end), end === 'from' ? localize('sub.f.from', "From") : localize('sub.f.to', "To")));
			}
			append(append(row, $('td')), this.beamTypeInput(tie, path('type')));
			append(append(row, $('td')), this.textInput(F.level, tie.level, value => this.setTieLevel(tie, value), path('level'), this.tieLevelPlaceholder(tie)));
			append(row, $('td.number', undefined, this.tieSpan(tie)));
			this.removeButton(row, () => {
				document.tieBeams.splice(index, 1);
				this.changed(true);
			});
		});
		if (!document.tieBeams.length) {
			append(append(body, $('tr')), $('td.sub-muted', { colspan: String(columns.length) }, localize('sub.noTies', "None yet. Select two foundations in the plan and add a tie beam between them.")));
		}
	}

	/** Excavation support and shoring: planned features of this part, shown as chips. */
	/** A checkbox in a table cell: its state is stored at once. */
	private checkInput(checked: boolean | undefined, store: (value: boolean) => void, key: string, label: string): HTMLInputElement {
		const input = $<HTMLInputElement>('input.sub-check', { type: 'checkbox', 'aria-label': label, title: label });
		input.checked = !!checked;
		this.inputStore.add(addDisposableListener(input, EventType.CHANGE, () => store(input.checked)));
		this.inputMap.set(key, input);
		return input;
	}

	/**
	 * The excavations (their sides, the loads and buildings beside them, the ground water) and the
	 * slab formwork, checked by the code pack's construction rules; the embedded walls by its
	 * embeddedWalls method and, with a wall type, stage by stage with their supports (alpha 9 P1).
	 */
	private renderExcavationSupport(document: ISubstructure): void {
		const excavations = document.excavations ?? [];
		const section = this.section(localize('sub.excavations', "Excavations"), excavations.length, {
			label: localize('sub.addExcavation', "Add Excavation"),
			run: () => {
				document.excavations = [...excavations, newExcavation(document, this.context)];
				this.changed(true);
			},
		});
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		// W4B-16: each column says what it holds and from where (its header's tooltip).
		const bottom: IFieldSpec = { key: 'bottomLevel', label: localize('sub.f.bottomLevel', "Bottom"), unit: M, kind: 'length', title: localize('sub.f.bottomLevelTitle', "Level of the excavation's bottom on the project datum") };
		const slope: IFieldSpec = { key: 'sideSlope', label: localize('sub.f.sideSlope', "Slope H per V"), kind: 'number', min: 0, title: localize('sub.f.sideSlopeTitle', "Horizontal per vertical of a sloped side, or the average of a stepped one") };
		const step: IFieldSpec = { key: 'stepHeight', label: localize('sub.f.stepHeight', "Step"), unit: MM, kind: 'number', min: 0, title: localize('sub.f.stepHeightTitle', "Highest step of a stepped side") };
		const sheet: IFieldSpec = { key: 'sheetPileTop', label: localize('sub.f.sheetPileTop', "Sheet piles above ground"), unit: MM, kind: 'number', min: 0, title: localize('sub.f.sheetPileTopTitle', "Sheeted sides: height of the sheet piles above the natural ground") };
		const cutoff: IFieldSpec = { key: 'cutoffLevel', label: localize('sub.f.cutoffLevel', "Cut-off toe"), unit: M, kind: 'length', title: localize('sub.f.cutoffLevelTitle', "Toe of the sheet piles or cut-off wall on the project datum (for the seepage check)") };
		const water: IFieldSpec = { key: 'designWaterTable', label: localize('sub.f.exWater', "Water table depth"), unit: M, kind: 'number', min: 0, title: localize('sub.f.exWaterTitle', "Depth of the design ground water below the ground beside the excavation; empty: the nearest borehole's water table") };
		const flags: { key: string; label: string }[] = [
			{ key: 'guardRail', label: localize('sub.f.guardRail', "Guard rail") },
			{ key: 'accessPrecluded', label: localize('sub.f.accessPrecluded', "Access precluded") },
			{ key: 'permanent', label: localize('sub.f.permanent', "Permanent") },
			{ key: 'dewatered', label: localize('sub.f.dewatered', "Dewatered") },
			{ key: 'piling', label: localize('sub.f.piling', "Piling nearby") },
			{ key: 'erraticSoil', label: localize('sub.f.erraticSoil', "Erratic soil") },
		];
		const columns = [
			{ label: localize('sub.f.id', "ID"), width: 64 }, { label: bottom.label, unit: M, numeric: true, title: bottom.title }, { label: localize('sub.f.exSupport', "Sides"), width: 150, title: localize('sub.f.exSupportTitle', "How the sides are kept: sloped, stepped, sheeted or shored") },
			{ label: slope.label, numeric: true, width: 72, title: slope.title }, { label: step.label, unit: MM, numeric: true, width: 64, title: step.title }, { label: sheet.label, unit: MM, numeric: true, width: 90, title: sheet.title },
			{ label: cutoff.label, unit: M, numeric: true, width: 72, title: cutoff.title }, { label: water.label, unit: M, numeric: true, width: 80, title: water.title },
			...flags.map(f => ({ label: f.label, width: 72 })),
			{ label: localize('sub.f.utilisation', "Utilisation"), numeric: true, width: 120 }, { label: '', width: 28 },
		];
		this.tableHead(table, columns);
		const body = append(table, $('tbody'));
		const supports = EXCAVATION_SUPPORTS.map(s => ({ value: s, label: excavationSupportLabel(s) }));
		excavations.forEach((excavation: IExcavation, index) => {
			const row = append(body, $('tr'));
			const path = (field: string) => `excavations.${index}.${field}`;
			const set = (key: string) => (value: number | string | undefined) => {
				if (value === undefined || value === '') {
					delete excavation[key];
				} else {
					excavation[key] = value;
				}
				this.changed(false);
			};
			append(append(row, $('td')), this.textInput({ key: 'id', label: localize('sub.f.id', "ID"), kind: 'text' }, excavation.id, value => {
				excavation.id = String(value ?? '');
				this.changed(false);
			}, path('id')));
			append(append(row, $('td')), this.textInput(bottom, excavation.bottomLevel, value => {
				if (typeof value === 'number') {
					excavation.bottomLevel = value;
					this.changed(false);
				}
			}, path('bottomLevel')));
			append(append(row, $('td')), this.selectInput(supports, excavation.support ?? 'sloped', value => {
				excavation.support = value as ExcavationSupport;
				this.changed(true);
			}, path('support'), localize('sub.f.exSupport', "Sides")));
			for (const field of [slope, step, sheet, cutoff, water]) {
				append(append(row, $('td')), this.textInput(field, excavation[field.key], set(field.key), path(field.key)));
			}
			for (const flag of flags) {
				append(append(row, $('td')), this.checkInput(excavation[flag.key] as boolean | undefined, value => {
					if (value) {
						excavation[flag.key] = true;
					} else {
						delete excavation[flag.key];
					}
					this.changed(false);
				}, path(flag.key), flag.label));
			}
			const result = this.report?.excavations?.find(r => r.id === excavation.id);
			this.utilisationCell(row, result?.utilisation);
			this.removeButton(row, () => {
				document.excavations = excavations.filter((_, i) => i !== index);
				this.changed(true);
			});
		});
		if (!excavations.length) {
			append(append(body, $('tr')), $('td.sub-muted', { colspan: String(columns.length) }, localize('sub.noExcavations', "None yet. An excavation is checked by the code pack's rules of excavation work: protection of the sides, guard rail, surcharge zone, machinery setback, adjoining buildings and the ground water at its base.")));
		} else {
			this.renderExcavationLoads(section, excavations);
			this.renderAdjoining(section, excavations);
			this.renderEmbeddedWalls(section, excavations);
			this.renderWallSections(section, excavations);
			this.renderWallStages(section, excavations);
			this.renderWallSupports(section, excavations);
			this.renderWallResults(section, excavations);
			for (const excavation of excavations) {
				const needs = this.report?.excavations?.find(r => r.id === excavation.id)?.requirements ?? [];
				if (needs.length) {
					append(section, $('p.sub-muted', undefined, localize('sub.excavationNeeds', "{0} also needs:", excavation.id)));
					const list = append(section, $('ul.sub-muted'));
					for (const need of needs) {
						append(list, $('li', undefined, need));
					}
				}
			}
		}
		this.renderFormwork(document);
		append(section, $('p.sub-muted', undefined, localize('sub.excavationNote', "An embedded wall is designed per metre run in Embedded walls by the code pack's method (embedment, moment, prop force). With a wall type in Embedded wall sections it is also analysed stage by stage on soil springs, its section designed, and its struts, walers, anchors and rakers checked (the code pack's excavation support method).")));
	}

	/** Spoil, materials and machinery beside the excavations, one row each. */
	private renderExcavationLoads(section: HTMLElement, excavations: IExcavation[]): void {
		const heading = append(section, $('.sub-section-heading'));
		append(heading, $('span.sub-section-title', undefined, localize('sub.excavationLoads', "Loads beside the excavations")));
		const button = append(heading, $<HTMLButtonElement>('button.sub-add', { type: 'button' }));
		append(button, $(ThemeIcon.asCSSSelector(Codicon.add)));
		append(button, $('span', undefined, localize('sub.addExcavationLoad', "Add Load")));
		this.viewDisposables.add(addDisposableListener(button, EventType.CLICK, () => {
			const first = excavations[0];
			first.loads = [...(first.loads ?? []), { kind: 'spoil', distance: 2000 }];
			this.changed(true);
		}));
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const distance: IFieldSpec = { key: 'distance', label: localize('sub.f.loadDistance', "From the edge"), unit: M, kind: 'length', min: 0 };
		const pressure: IFieldSpec = { key: 'pressure', label: localize('sub.f.loadPressure', "Surcharge"), unit: 'kPa', kind: 'number', min: 0 };
		this.tableHead(table, [
			{ label: localize('sub.f.excavation', "Excavation"), width: 90 }, { label: localize('sub.f.loadKind', "Kind"), width: 130 },
			{ label: distance.label, unit: M, numeric: true, width: 84 }, { label: pressure.label, unit: 'kPa', numeric: true, width: 72 }, { label: '', width: 28 },
		]);
		const body = append(table, $('tbody'));
		const kinds = [
			{ value: 'spoil', label: localize('sub.load.spoil', "Excavated spoil") },
			{ value: 'materials', label: localize('sub.load.materials', "Construction materials") },
			{ value: 'equipment', label: localize('sub.load.equipment', "Equipment, trucks") },
			{ value: 'machinery', label: localize('sub.load.machinery', "Heavy machinery") },
		];
		const owners = excavations.map(e => ({ value: e.id, label: e.id }));
		excavations.forEach((excavation, e) => {
			(excavation.loads ?? []).forEach((load: IExcavationLoad, index) => {
				const row = append(body, $('tr'));
				const path = (field: string) => `excavations.${e}.loads.${index}.${field}`;
				append(append(row, $('td')), this.selectInput(owners, excavation.id, value => {
					const target = excavations.find(x => x.id === value);
					if (target && target !== excavation) {
						excavation.loads = (excavation.loads ?? []).filter((_, i) => i !== index);
						target.loads = [...(target.loads ?? []), load];
						this.changed(true);
					}
				}, path('excavation'), localize('sub.f.excavation', "Excavation")));
				append(append(row, $('td')), this.selectInput(kinds, load.kind, value => {
					load.kind = value as IExcavationLoad['kind'];
					this.changed(false);
				}, path('kind'), localize('sub.f.loadKind', "Kind")));
				append(append(row, $('td')), this.textInput(distance, load.distance, value => {
					if (typeof value === 'number') {
						load.distance = value;
						this.changed(false);
					}
				}, path('distance')));
				append(append(row, $('td')), this.textInput(pressure, load.pressure, value => {
					if (typeof value === 'number') {
						load.pressure = value;
					} else {
						delete load.pressure;
					}
					this.changed(false);
				}, path('pressure')));
				this.removeButton(row, () => {
					excavation.loads = (excavation.loads ?? []).filter((_, i) => i !== index);
					this.changed(true);
				});
			});
		});
	}

	/** The buildings next to the excavations: their foundation level, distance and protection. */
	private renderAdjoining(section: HTMLElement, excavations: IExcavation[]): void {
		const heading = append(section, $('.sub-section-heading'));
		append(heading, $('span.sub-section-title', undefined, localize('sub.adjoining', "Adjoining structures")));
		const button = append(heading, $<HTMLButtonElement>('button.sub-add', { type: 'button' }));
		append(button, $(ThemeIcon.asCSSSelector(Codicon.add)));
		append(button, $('span', undefined, localize('sub.addAdjoining', "Add Adjoining Structure")));
		this.viewDisposables.add(addDisposableListener(button, EventType.CLICK, () => {
			const first = excavations[0];
			const ids = excavations.flatMap(e => (e.adjoining ?? []).map(a => a.id));
			let n = 1;
			while (ids.includes(`AB${n}`)) {
				n++;
			}
			first.adjoining = [...(first.adjoining ?? []), { id: `AB${n}`, distance: 1000, foundingLevel: this.context.groundLevel - 1500 }];
			this.changed(true);
		}));
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const distance: IFieldSpec = { key: 'distance', label: localize('sub.f.adjDistance', "From the edge"), unit: M, kind: 'length', min: 0 };
		const level: IFieldSpec = { key: 'foundingLevel', label: localize('sub.f.adjLevel', "Its founding level"), unit: M, kind: 'length' };
		const flags = [
			{ key: 'underpinned', label: localize('sub.f.underpinned', "Underpinned") },
			{ key: 'otherProperty', label: localize('sub.f.otherProperty', "Another owner's") },
			{ key: 'sensitive', label: localize('sub.f.sensitive', "Old, sensitive") },
		];
		// Alpha 9 P1: its footing as a strip load on an embedded wall.
		const footing: IFieldSpec = { key: 'pressure', label: localize('sub.f.adjPressure', "Footing pressure"), unit: 'kPa', kind: 'number', min: 0 };
		const footingWidth: IFieldSpec = { key: 'width', label: localize('sub.f.adjWidth', "Footing width"), unit: MM, kind: 'number', min: 0 };
		this.tableHead(table, [
			{ label: localize('sub.f.excavation', "Excavation"), width: 90 }, { label: localize('sub.f.id', "ID"), width: 64 }, { label: localize('sub.f.adjName', "What it is"), width: 150 },
			{ label: distance.label, unit: M, numeric: true, width: 84 }, { label: level.label, unit: M, numeric: true, width: 90 },
			{ label: footing.label, unit: 'kPa', numeric: true, width: 84 }, { label: footingWidth.label, unit: MM, numeric: true, width: 84 },
			...flags.map(f => ({ label: f.label, width: 84 })), { label: '', width: 28 },
		]);
		const body = append(table, $('tbody'));
		excavations.forEach((excavation, e) => {
			(excavation.adjoining ?? []).forEach((adj: IAdjoiningStructure, index) => {
				const row = append(body, $('tr'));
				const path = (field: string) => `excavations.${e}.adjoining.${index}.${field}`;
				append(row, $('td', undefined, excavation.id));
				append(append(row, $('td')), this.textInput({ key: 'id', label: localize('sub.f.id', "ID"), kind: 'text' }, adj.id, value => {
					adj.id = String(value ?? '');
					this.changed(false);
				}, path('id')));
				append(append(row, $('td')), this.textInput({ key: 'name', label: localize('sub.f.adjName', "What it is"), kind: 'text' }, adj.name ?? '', value => {
					if (value) {
						adj.name = String(value);
					} else {
						delete adj.name;
					}
					this.changed(false);
				}, path('name')));
				append(append(row, $('td')), this.textInput(distance, adj.distance ?? 0, value => {
					if (typeof value === 'number') {
						adj.distance = value;
						this.changed(false);
					}
				}, path('distance')));
				append(append(row, $('td')), this.textInput(level, adj.foundingLevel, value => {
					if (typeof value === 'number') {
						adj.foundingLevel = value;
						this.changed(false);
					}
				}, path('foundingLevel')));
				this.fieldCell(row, adj, footing, path('pressure'));
				this.fieldCell(row, adj, footingWidth, path('width'));
				for (const flag of flags) {
					const current = flag.key === 'otherProperty' ? adj.otherProperty !== false : !!adj[flag.key];
					append(append(row, $('td')), this.checkInput(current, value => {
						if (flag.key === 'otherProperty') {
							if (value) {
								delete adj.otherProperty;
							} else {
								adj.otherProperty = false;
							}
						} else if (value) {
							adj[flag.key] = true;
						} else {
							delete adj[flag.key];
						}
						this.changed(false);
					}, path(flag.key), flag.label));
				}
				this.removeButton(row, () => {
					excavation.adjoining = (excavation.adjoining ?? []).filter((_, i) => i !== index);
					this.changed(true);
				});
			});
		});
	}

	/**
	 * Alpha 9 P7: the embedded wall of each excavation, designed per metre run by the code pack's
	 * method (embedment, bending moment, prop force; the checks join the excavation's row).
	 */
	private renderEmbeddedWalls(section: HTMLElement, excavations: IExcavation[]): void {
		const heading = append(section, $('.sub-section-heading'));
		append(heading, $('span.sub-section-title', undefined, localize('sub.embeddedWalls', "Embedded walls")));
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const prop: IFieldSpec = { key: 'propLevel', label: localize('sub.f.propLevel', "Prop level"), unit: M, kind: 'length' };
		const toe: IFieldSpec = { key: 'toeLevel', label: localize('sub.f.toeLevel', "Toe level"), unit: M, kind: 'length' };
		const surcharge: IFieldSpec = { key: 'surcharge', label: localize('sub.f.wallSurcharge', "Surcharge"), unit: 'kPa', kind: 'number', min: 0 };
		const capacity: IFieldSpec = { key: 'momentCapacity', label: localize('sub.f.momentCapacity', "Moment capacity"), unit: 'kN·m/m', kind: 'number', min: 0 };
		const spacing: IFieldSpec = { key: 'propSpacing', label: localize('sub.f.propSpacing', "Prop spacing"), unit: MM, kind: 'number', min: 0 };
		const kinds = [
			{ value: 'cantilever', label: localize('sub.wall.cantilever', "Cantilever") },
			{ value: 'propped:free', label: localize('sub.wall.proppedFree', "Propped, free earth support") },
			{ value: 'propped:fixed', label: localize('sub.wall.proppedFixed', "Propped, fixed earth support") },
		];
		this.tableHead(table, [
			{ label: localize('sub.f.excavation', "Excavation"), width: 90 }, { label: localize('sub.f.wall', "Wall"), width: 200 },
			{ label: prop.label, unit: M, numeric: true, width: 80 }, { label: toe.label, unit: M, numeric: true, width: 80 },
			{ label: surcharge.label, unit: 'kPa', numeric: true, width: 80 }, { label: capacity.label, unit: 'kN·m/m', numeric: true, width: 100 },
			{ label: spacing.label, unit: MM, numeric: true, width: 80 },
		]);
		const body = append(table, $('tbody'));
		excavations.forEach((excavation, e) => {
			const row = append(body, $('tr'));
			const path = (field: string) => `excavations.${e}.wall.${field}`;
			const wall = excavation.wall;
			append(row, $('td', undefined, excavation.id));
			const current = !wall ? '' : wall.kind === 'propped' ? `propped:${wall.earthSupport ?? 'free'}` : 'cantilever';
			append(append(row, $('td')), this.selectInput(kinds, current, value => {
				if (!value) {
					delete excavation.wall;
				} else {
					const [kind, support] = value.split(':');
					const next = { ...(excavation.wall ?? {}), kind: kind as 'cantilever' | 'propped' };
					if (support) {
						next.earthSupport = support as 'free' | 'fixed';
					} else {
						delete next.earthSupport;
					}
					excavation.wall = next;
				}
				this.changed(true);
			}, path('kind'), localize('sub.f.wall', "Wall"), true));
			for (const field of [prop, toe, surcharge, capacity, spacing]) {
				const input = this.textInput(field, wall?.[field.key], value => {
					if (!excavation.wall) {
						return;
					}
					if (value === undefined || value === '') {
						delete excavation.wall[field.key];
					} else {
						excavation.wall[field.key] = value;
					}
					this.changed(false);
				}, path(field.key));
				input.disabled = !wall || (field === prop && wall.kind !== 'propped') || (field === spacing && wall.kind !== 'propped');
				append(append(row, $('td')), input);
			}
		});
	}

	/** Alpha 9 P1: a text or number cell of `target[field.key]`: stored, or deleted when emptied. */
	private fieldCell(row: HTMLElement, target: Record<string, unknown> | undefined, field: IFieldSpec, key: string, disabled = false): void {
		const input = this.textInput(field, target?.[field.key], value => {
			if (!target) {
				return;
			}
			if (value === undefined || value === '') {
				delete target[field.key];
			} else {
				target[field.key] = value;
			}
			this.changed(false);
		}, key);
		input.disabled = disabled || !target;
		append(append(row, $('td')), input);
	}

	/**
	 * Alpha 9 P1: the section of each embedded wall with a type (sheet piles, bored piles, soldier
	 * piles, a diaphragm wall): the wall is then analysed stage by stage by the code pack's
	 * excavationSupport method and its section designed.
	 */
	private renderWallSections(section: HTMLElement, excavations: IExcavation[]): void {
		const heading = append(section, $('.sub-section-heading'));
		append(heading, $('span.sub-section-title', undefined, localize('sub.wallSections', "Embedded wall sections")));
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const text = (key: string, label: string): IFieldSpec => ({ key, label, kind: 'text' });
		const mm = (key: string, label: string): IFieldSpec => ({ key, label, unit: MM, kind: 'number', min: 0 });
		const fields: { spec: IFieldSpec; types: readonly EmbeddedWallType[] }[] = [
			{ spec: text('section', localize('sub.f.wallSection', "Section")), types: ['sheetPile', 'soldier'] },
			{ spec: text('material', localize('sub.f.wallMaterial', "Material")), types: EMBEDDED_WALL_TYPES },
			{ spec: mm('pileDiameter', localize('sub.f.wallPileD', "Pile Ø")), types: ['contiguous', 'secant'] },
			{ spec: mm('pileSpacing', localize('sub.f.wallPileS', "Pile spacing")), types: ['contiguous', 'secant', 'soldier'] },
			{ spec: mm('thickness', localize('sub.f.wallThickness', "Thickness")), types: ['diaphragm'] },
			{ spec: text('rebar', localize('sub.f.wallRebar', "Bar material")), types: ['contiguous', 'secant', 'diaphragm'] },
			{ spec: { key: 'barCount', label: localize('sub.f.wallBars', "Bars per pile"), kind: 'number', min: 0 }, types: ['contiguous', 'secant'] },
			{ spec: mm('barDia', localize('sub.f.wallBarDia', "Bar Ø")), types: ['contiguous', 'secant', 'diaphragm'] },
			{ spec: mm('barSpacing', localize('sub.f.wallBarSpacing', "Bar spacing")), types: ['diaphragm'] },
			{ spec: mm('linkDia', localize('sub.f.wallLinkDia', "Link Ø")), types: ['contiguous', 'secant'] },
			{ spec: mm('linkSpacing', localize('sub.f.wallLinkSpacing', "Link spacing")), types: ['contiguous', 'secant'] },
			{ spec: mm('cover', localize('sub.f.wallCover', "Cover")), types: ['contiguous', 'secant', 'diaphragm'] },
			{ spec: mm('laggingThickness', localize('sub.f.wallLagging', "Lagging")), types: ['soldier'] },
			{ spec: mm('length', localize('sub.f.wallLength', "Wall length")), types: EMBEDDED_WALL_TYPES },
		];
		this.tableHead(table, [
			{ label: localize('sub.f.excavation', "Excavation"), width: 90 }, { label: localize('sub.f.wallType', "Wall type"), width: 190 },
			...fields.map(f => ({ label: f.spec.label, unit: f.spec.unit, numeric: f.spec.kind !== 'text', width: f.spec.kind === 'text' ? 120 : 76 })),
			{ label: localize('sub.f.allReinforced', "All piles reinforced"), width: 84 },
		]);
		const body = append(table, $('tbody'));
		const types = EMBEDDED_WALL_TYPES.map(t => ({ value: t, label: embeddedWallTypeLabel(t) }));
		excavations.forEach((excavation, e) => {
			const row = append(body, $('tr'));
			const path = (field: string) => `excavations.${e}.wall.${field}`;
			const wall = excavation.wall;
			append(row, $('td', undefined, excavation.id));
			const select = this.selectInput(types, wall?.wallType ?? '', value => {
				if (!excavation.wall) {
					return;
				}
				if (value) {
					excavation.wall.wallType = value as EmbeddedWallType;
				} else {
					delete excavation.wall.wallType;
				}
				this.changed(true);
			}, path('wallType'), localize('sub.f.wallType', "Wall type"), true);
			select.disabled = !wall;
			append(append(row, $('td')), select);
			for (const field of fields) {
				this.fieldCell(row, wall, field.spec, path(field.spec.key), !wall?.wallType || !field.types.includes(wall.wallType));
			}
			append(append(row, $('td')), this.checkInput(wall?.allReinforced, value => {
				if (!excavation.wall) {
					return;
				}
				if (value) {
					excavation.wall.allReinforced = true;
				} else {
					delete excavation.wall.allReinforced;
				}
				this.changed(false);
			}, path('allReinforced'), localize('sub.f.allReinforced', "All piles reinforced")));
		});
	}

	/** Alpha 9 P1: the construction stages of each typed wall: dig level, supports placed and removed. */
	private renderWallStages(section: HTMLElement, excavations: IExcavation[]): void {
		const walls = excavations.filter(e => e.wall?.wallType);
		const heading = append(section, $('.sub-section-heading'));
		append(heading, $('span.sub-section-title', undefined, localize('sub.wallStages', "Excavation stages")));
		if (walls.length) {
			const button = append(heading, $<HTMLButtonElement>('button.sub-add', { type: 'button' }));
			append(button, $(ThemeIcon.asCSSSelector(Codicon.add)));
			append(button, $('span', undefined, localize('sub.addStage', "Add Stage")));
			this.viewDisposables.add(addDisposableListener(button, EventType.CLICK, () => {
				const wall = walls[0].wall!;
				wall.stages = [...(wall.stages ?? []), { digLevel: walls[0].bottomLevel }];
				this.changed(true);
			}));
		}
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const dig: IFieldSpec = { key: 'digLevel', label: localize('sub.f.digLevel', "Dig level"), unit: M, kind: 'length' };
		const name: IFieldSpec = { key: 'name', label: localize('sub.f.stageName', "Stage"), kind: 'text' };
		const surcharge: IFieldSpec = { key: 'surcharge', label: localize('sub.f.stageSurcharge', "Surcharge"), unit: 'kPa', kind: 'number', min: 0 };
		const ids = (key: 'install' | 'remove', label: string): IFieldSpec => ({ key, label, kind: 'text' });
		const install = ids('install', localize('sub.f.stageInstall', "Place supports"));
		const remove = ids('remove', localize('sub.f.stageRemove', "Remove supports"));
		this.tableHead(table, [
			{ label: localize('sub.f.excavation', "Excavation"), width: 90 }, { label: name.label, width: 150 },
			{ label: install.label, width: 120 }, { label: remove.label, width: 120 },
			{ label: dig.label, unit: M, numeric: true, width: 84 }, { label: surcharge.label, unit: 'kPa', numeric: true, width: 80 }, { label: '', width: 28 },
		]);
		const body = append(table, $('tbody'));
		let rows = 0;
		excavations.forEach((excavation, e) => {
			const wall = excavation.wall;
			if (!wall?.wallType) {
				return;
			}
			(wall.stages ?? []).forEach((stage: IExcavationStage, index) => {
				rows++;
				const row = append(body, $('tr'));
				const path = (field: string) => `excavations.${e}.wall.stages.${index}.${field}`;
				append(row, $('td', undefined, excavation.id));
				this.fieldCell(row, stage, name, path('name'));
				for (const field of [install, remove]) {
					const input = this.textInput(field, (stage[field.key as 'install' | 'remove'] ?? []).join(', '), value => {
						const list = parseIdList(String(value ?? ''));
						if (list.length) {
							stage[field.key] = list;
						} else {
							delete stage[field.key];
						}
						this.changed(false);
					}, path(field.key), 'S1, A1');
					append(append(row, $('td')), input);
				}
				append(append(row, $('td')), this.textInput(dig, stage.digLevel, value => {
					if (typeof value === 'number') {
						stage.digLevel = value;
						this.changed(false);
					}
				}, path('digLevel')));
				this.fieldCell(row, stage, surcharge, path('surcharge'));
				this.removeButton(row, () => {
					wall.stages = (wall.stages ?? []).filter((_, i) => i !== index);
					this.changed(true);
				});
			});
		});
		if (!rows) {
			append(append(body, $('tr')), $('td.sub-muted', { colspan: '7' }, localize('sub.noStages', "No stages: the wall is dug to the bottom in one go, or, with supports, to 0.5 m below each support before it is placed. Give a wall type in Embedded wall sections to add stages.")));
		}
	}

	/** Alpha 9 P1: the struts, ground anchors and rakers of the typed walls. */
	private renderWallSupports(section: HTMLElement, excavations: IExcavation[]): void {
		const walls = excavations.filter(e => e.wall?.wallType);
		const heading = append(section, $('.sub-section-heading'));
		append(heading, $('span.sub-section-title', undefined, localize('sub.wallSupports', "Struts, anchors and rakers")));
		if (walls.length) {
			const button = append(heading, $<HTMLButtonElement>('button.sub-add', { type: 'button' }));
			append(button, $(ThemeIcon.asCSSSelector(Codicon.add)));
			append(button, $('span', undefined, localize('sub.addWallSupport', "Add Support")));
			this.viewDisposables.add(addDisposableListener(button, EventType.CLICK, () => {
				const wall = walls[0].wall!;
				const taken = (wall.supports ?? []).map(s => s.id);
				let n = 1;
				while (taken.includes(`S${n}`)) {
					n++;
				}
				const top = walls[0].groundLevel ?? this.context.groundLevel;
				wall.supports = [...(wall.supports ?? []), { id: `S${n}`, kind: 'strut', level: top - 1500, spacing: 3000 }];
				this.changed(true);
			}));
		}
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const level: IFieldSpec = { key: 'level', label: localize('sub.f.supportLevel', "Level"), unit: M, kind: 'length' };
		const text = (key: string, label: string): IFieldSpec => ({ key, label, kind: 'text' });
		const mm = (key: string, label: string): IFieldSpec => ({ key, label, unit: MM, kind: 'number', min: 0 });
		const fields: { spec: IFieldSpec; kinds: readonly string[] }[] = [
			{ spec: mm('spacing', localize('sub.f.supportSpacing', "Spacing")), kinds: ['strut', 'anchor', 'raker'] },
			{ spec: text('section', localize('sub.f.supportSection', "Section")), kinds: ['strut', 'raker'] },
			{ spec: text('material', localize('sub.f.supportMaterial', "Steel")), kinds: ['strut', 'raker'] },
			{ spec: mm('length', localize('sub.f.supportLength', "Length")), kinds: ['strut', 'raker'] },
			{ spec: { key: 'inclination', label: localize('sub.f.supportInclination', "Inclination"), unit: '°', kind: 'number', min: 0, max: 79 }, kinds: ['anchor', 'raker'] },
			{ spec: { key: 'preload', label: localize('sub.f.supportPreload', "Preload"), unit: 'kN', kind: 'number', min: 0 }, kinds: ['strut', 'anchor', 'raker'] },
			{ spec: text('waler', localize('sub.f.supportWaler', "Waler")), kinds: ['strut', 'anchor', 'raker'] },
			{ spec: { key: 'tendonArea', label: localize('sub.f.tendonArea', "Tendon area"), unit: 'mm²', kind: 'number', min: 0 }, kinds: ['anchor'] },
			{ spec: { key: 'tendonStrength', label: localize('sub.f.tendonStrength', "fpk"), unit: 'MPa', kind: 'number', min: 0 }, kinds: ['anchor'] },
			{ spec: mm('groutDiameter', localize('sub.f.groutDiameter', "Grout Ø")), kinds: ['anchor'] },
			{ spec: mm('freeLength', localize('sub.f.freeLength', "Free length")), kinds: ['anchor'] },
			{ spec: mm('fixedLength', localize('sub.f.fixedLength', "Fixed length")), kinds: ['anchor'] },
		];
		const kinds = [
			{ value: 'strut', label: localize('sub.support.strut', "Strut") },
			{ value: 'anchor', label: localize('sub.support.anchor', "Ground anchor") },
			{ value: 'raker', label: localize('sub.support.raker', "Raker") },
		];
		this.tableHead(table, [
			{ label: localize('sub.f.excavation', "Excavation"), width: 90 }, { label: localize('sub.f.id', "ID"), width: 64 }, { label: localize('sub.f.supportKind', "Kind"), width: 120 },
			{ label: level.label, unit: M, numeric: true, width: 80 },
			...fields.map(f => ({ label: f.spec.label, unit: f.spec.unit, numeric: f.spec.kind !== 'text', width: f.spec.kind === 'text' ? 110 : 76 })),
			{ label: localize('sub.f.permanent', "Permanent"), width: 72 }, { label: '', width: 28 },
		]);
		const body = append(table, $('tbody'));
		let rows = 0;
		excavations.forEach((excavation, e) => {
			const wall = excavation.wall;
			if (!wall?.wallType) {
				return;
			}
			(wall.supports ?? []).forEach((support: IWallSupport, index) => {
				rows++;
				const row = append(body, $('tr'));
				const path = (field: string) => `excavations.${e}.wall.supports.${index}.${field}`;
				const kind = support.kind ?? 'strut';
				append(row, $('td', undefined, excavation.id));
				append(append(row, $('td')), this.textInput({ key: 'id', label: localize('sub.f.id', "ID"), kind: 'text' }, support.id, value => {
					support.id = String(value ?? '');
					this.changed(false);
				}, path('id')));
				append(append(row, $('td')), this.selectInput(kinds, kind, value => {
					support.kind = value as IWallSupport['kind'];
					this.changed(true);
				}, path('kind'), localize('sub.f.supportKind', "Kind")));
				append(append(row, $('td')), this.textInput(level, support.level, value => {
					if (typeof value === 'number') {
						support.level = value;
						this.changed(false);
					}
				}, path('level')));
				for (const field of fields) {
					this.fieldCell(row, support, field.spec, path(field.spec.key), !field.kinds.includes(kind));
				}
				const permanent = this.checkInput(support.permanent, value => {
					if (value) {
						support.permanent = true;
					} else {
						delete support.permanent;
					}
					this.changed(false);
				}, path('permanent'), localize('sub.f.permanent', "Permanent"));
				permanent.disabled = kind !== 'anchor';
				append(append(row, $('td')), permanent);
				this.removeButton(row, () => {
					wall.supports = (wall.supports ?? []).filter((_, i) => i !== index);
					for (const stage of wall.stages ?? []) {
						stage.install = (stage.install ?? []).filter(id => id !== support.id);
						stage.remove = (stage.remove ?? []).filter(id => id !== support.id);
					}
					this.changed(true);
				});
			});
		});
		if (!rows) {
			append(append(body, $('tr')), $('td.sub-muted', { colspan: String(fields.length + 6) }, localize('sub.noWallSupports', "No supports: the wall is a cantilever (or propped at its prop level). Struts and rakers are steel sections of the steel sections table; anchors need their tendon for the tendon checks.")));
		}
	}

	/**
	 * Alpha 9 P1: the results of each staged excavation: the envelopes of moment and deflection
	 * down the wall, the last stage's pressures, the stages and the supports' forces.
	 */
	private renderWallResults(section: HTMLElement, excavations: IExcavation[]): void {
		for (const excavation of excavations) {
			const result = this.report?.excavations?.find(r => r.id === excavation.id)?.support;
			if (!result) {
				continue;
			}
			const heading = append(section, $('.sub-section-heading'));
			append(heading, $('span.sub-section-title', undefined, localize('sub.wallResults', "{0}: staged analysis", excavation.id)));
			append(section, $('p.sub-muted', undefined, localize('sub.wallResultsNote', "{0}; toe {1} m below the retained ground ({2}); design dig level {3} m with the overdig {4} m; runs: {5}.",
				result.section, formatNumber(result.length, 2), result.toe, formatNumber(result.design, 2), formatNumber(result.overdig, 2),
				result.runs.map((r, i) => `${r} (× ${formatNumber(result.factors[i] ?? 1, 2)})`).join('; '))));
			const charts = append(section, $('.sub-wall-charts'));
			charts.style.display = 'flex';
			charts.style.flexWrap = 'wrap';
			charts.style.gap = '12px';
			const env = result.envelope;
			this.depthChart(charts, localize('sub.chart.moment', "Moment envelope (kN·m/m), M+ retained face in tension"), env.z, [
				{ values: env.Mpos, color: 'var(--vscode-charts-red)' }, { values: env.Mneg, color: 'var(--vscode-charts-blue)' },
			]);
			this.depthChart(charts, localize('sub.chart.shear', "Shear envelope (kN/m)"), env.z, [{ values: env.V, color: 'var(--vscode-charts-orange)' }]);
			this.depthChart(charts, localize('sub.chart.deflection', "Deflection (mm), unfactored run"), env.z, [{ values: env.y, color: 'var(--vscode-charts-green)' }]);
			const pressures = result.pressures;
			this.depthChart(charts, localize('sub.chart.pressure', "Last stage pressures (kPa): behind, in front"), pressures.z, [
				{ values: pressures.behind, color: 'var(--vscode-charts-red)' }, { values: pressures.front.map(v => -v), color: 'var(--vscode-charts-blue)' },
			]);
			const ids = result.supports.map(s => s.id);
			const stages = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
			this.tableHead(stages, [
				{ label: localize('sub.f.stageName', "Stage"), width: 170 }, { label: localize('sub.f.dig', "Dig"), unit: M, numeric: true },
				{ label: 'M+', unit: 'kN·m/m', numeric: true }, { label: 'M-', unit: 'kN·m/m', numeric: true }, { label: 'V', unit: 'kN/m', numeric: true },
				{ label: 'y', unit: MM, numeric: true }, { label: localize('sub.f.mobilised', "Passive used"), unit: '%', numeric: true },
				...ids.map(id => ({ label: id, unit: 'kN/m', numeric: true })),
			]);
			const body = append(stages, $('tbody'));
			for (const stage of result.stages) {
				const row = append(body, $('tr'));
				for (const cell of [stage.name, formatNumber(stage.dig, 2), formatNumber(stage.Mmax, 1), formatNumber(stage.Mmin, 1), formatNumber(stage.Vmax, 1),
					formatNumber(stage.ymax, 1), formatNumber(stage.mobilised * 100, 0), ...ids.map(id => stage.forces[id] === undefined ? '–' : formatNumber(stage.forces[id], 1))]) {
					append(row, $('td', undefined, cell));
				}
			}
			if (result.supports.length) {
				const supports = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
				this.tableHead(supports, [
					{ label: localize('sub.f.id', "ID"), width: 64 }, { label: localize('sub.f.supportKind', "Kind"), width: 80 },
					{ label: localize('sub.f.perMetre', "Per metre"), unit: 'kN/m', numeric: true }, { label: localize('sub.f.working', "Working"), unit: 'kN', numeric: true },
					{ label: localize('sub.f.designForce', "Design"), unit: 'kN', numeric: true }, { label: localize('sub.f.proof', "Proof"), unit: 'kN', numeric: true },
					{ label: localize('sub.f.lockOff', "Lock-off"), unit: 'kN', numeric: true }, { label: localize('sub.f.fixedRequired', "Fixed length needed"), unit: M, numeric: true },
				]);
				const rows = append(supports, $('tbody'));
				for (const s of result.supports) {
					const row = append(rows, $('tr'));
					const optional = (v: number | null | undefined, d: number) => v === undefined || v === null ? '–' : formatNumber(v, d);
					for (const cell of [s.id, s.kind, formatNumber(s.perMetre, 1), formatNumber(s.working, 0), formatNumber(s.design, 0), optional(s.proof, 0), optional(s.lockOff, 0), optional(s.fixedRequired, 2)]) {
						append(row, $('td', undefined, cell));
					}
				}
			}
		}
	}

	/** A small chart of curves against the depth down the wall (depth down, zero line). */
	private depthChart(parent: HTMLElement, title: string, z: readonly number[], curves: readonly { values: readonly number[]; color: string }[]): void {
		const box = append(parent, $('.sub-wall-chart'));
		append(box, $('div.sub-muted', undefined, title));
		const width = 260, height = 300, pad = 30;
		const chart = svg(box, 'svg', { width, height, viewBox: `0 0 ${width} ${height}`, role: 'img', 'aria-label': title });
		const all = curves.flatMap(c => c.values);
		const lo = Math.min(0, ...all), hi = Math.max(0, ...all);
		const span = hi - lo || 1;
		const depth = Math.max(...z, 1);
		const x = (v: number) => pad + (v - lo) / span * (width - 2 * pad);
		const y = (d: number) => 10 + d / depth * (height - 30);
		svg(chart, 'line', { x1: x(0), y1: y(0), x2: x(0), y2: y(depth), stroke: 'var(--vscode-foreground)', 'stroke-opacity': 0.4 });
		for (const curve of curves) {
			const points = z.map((d, i) => `${x(curve.values[i] ?? 0).toFixed(1)},${y(d).toFixed(1)}`).join(' ');
			svg(chart, 'polyline', { points, fill: 'none', stroke: curve.color, 'stroke-width': 1.5 });
		}
		const label = { 'font-size': 10, fill: 'var(--vscode-foreground)' };
		svg(chart, 'text', { ...label, x: pad, y: height - 4 }, formatNumber(lo, 0));
		svg(chart, 'text', { ...label, x: width - pad, y: height - 4, 'text-anchor': 'end' }, formatNumber(hi, 0));
		svg(chart, 'text', { ...label, x: 2, y: y(depth) }, `${formatNumber(depth, 1)} m`);
	}

	/** The slab formwork: one row, checked against the code pack's construction loads. */
	private renderFormwork(document: ISubstructure): void {
		const formwork = document.formwork;
		const section = this.section(localize('sub.formwork', "Formwork"), formwork ? 1 : 0, formwork ? undefined : {
			label: localize('sub.addFormwork', "Add Formwork Check"),
			run: () => {
				document.formwork = newFormwork();
				this.changed(true);
			},
		});
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const fields: IFieldSpec[] = [
			{ key: 'slabThickness', label: localize('sub.f.fwSlab', "Slab"), unit: MM, kind: 'number', min: 0 },
			{ key: 'liveLoad', label: localize('sub.f.fwLive', "Workers"), unit: 'kPa', kind: 'number', min: 0 },
			{ key: 'sheeting', label: localize('sub.f.fwSheeting', "Sheeting"), unit: MM, kind: 'number', min: 0 },
			{ key: 'joistWidth', label: localize('sub.f.fwJoistB', "Joist b"), unit: MM, kind: 'number', min: 0 },
			{ key: 'joistDepth', label: localize('sub.f.fwJoistH', "Joist h"), unit: MM, kind: 'number', min: 0 },
			{ key: 'joistSpacing', label: localize('sub.f.fwSpacing', "Joist spacing"), unit: MM, kind: 'number', min: 0 },
			{ key: 'joistSpan', label: localize('sub.f.fwJoistSpan', "Joist span"), unit: MM, kind: 'number', min: 0 },
			{ key: 'postHeight', label: localize('sub.f.fwPostHeight', "Post height"), unit: MM, kind: 'number', min: 0 },
			{ key: 'postDiameter', label: localize('sub.f.fwPostDia', "Post Ø"), unit: MM, kind: 'number', min: 0 },
		];
		this.tableHead(table, [
			...fields.map(f => ({ label: f.label, unit: f.unit, numeric: true, width: 72 })),
			{ label: localize('sub.f.fwPosts', "Posts"), width: 110 }, { label: localize('sub.f.utilisation', "Utilisation"), numeric: true, width: 120 }, { label: '', width: 28 },
		]);
		const body = append(table, $('tbody'));
		if (!formwork) {
			append(append(body, $('tr')), $('td.sub-muted', { colspan: String(fields.length + 3) }, localize('sub.noFormwork', "Not checked. The slab formwork is checked for the code pack's construction loads: sheeting and joists in bending, and the posts' height and size.")));
		} else {
			const row = append(body, $('tr'));
			for (const field of fields) {
				append(append(row, $('td')), this.textInput(field, formwork[field.key], value => {
					if (typeof value === 'number') {
						formwork[field.key] = value;
					} else {
						delete formwork[field.key];
					}
					this.changed(false);
				}, `formwork.${field.key}`, field.key === 'slabThickness' ? localize('sub.fwSlabAuto', "thickest") : undefined));
			}
			const posts = [
				{ value: 'timber', label: localize('sub.post.timber', "Timber") },
				{ value: 'bamboo', label: localize('sub.post.bamboo', "Bamboo") },
				{ value: 'ballie', label: localize('sub.post.ballie', "Ballie") },
				{ value: 'steel', label: localize('sub.post.steel', "Steel centering") },
			];
			append(append(row, $('td')), this.selectInput(posts, formwork.postKind ?? 'timber', value => {
				formwork.postKind = value as IFormwork['postKind'];
				this.changed(false);
			}, 'formwork.postKind', localize('sub.f.fwPosts', "Posts")));
			this.utilisationCell(row, this.report?.temporaryWorks?.[0]?.utilisation);
			this.removeButton(row, () => {
				delete document.formwork;
				this.changed(true);
			});
			for (const need of this.report?.temporaryWorks?.[0]?.requirements ?? []) {
				append(section, $('p.sub-muted', undefined, need));
			}
		}
	}

	/** The slabs on grade: thickness, concrete, loads, sub-base k, mesh and utilisation. */
	private renderGroundSlabTable(document: ISubstructure): void {
		const section = this.section(localize('sub.groundSlabs', "Slabs on grade"), document.groundSlabs.length, {
			label: localize('sub.addGroundSlab', "Add Slab on Grade"),
			run: () => {
				document.groundSlabs.push(newGroundSlab(document, this.context));
				this.changed(true);
			},
		});
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const columns = [
			{ label: F.id.label, width: 64 }, { label: F.slabThickness.label, unit: MM, numeric: true, width: 72 }, { label: localize('sub.f.material', "Concrete"), width: 96 },
			{ label: F.uniformLoad.label, unit: F.uniformLoad.unit, numeric: true, width: 72 }, { label: F.pointLoad.label, unit: F.pointLoad.unit, numeric: true, width: 72 },
			{ label: F.contactSide.label, unit: MM, numeric: true, width: 72 }, { label: F.subgradeModulus.label, unit: F.subgradeModulus.unit, numeric: true, width: 80 },
			{ label: localize('sub.f.slabMesh', "Mesh"), width: 84 }, { label: localize('sub.f.utilisation', "Utilisation"), numeric: true, width: 120 }, { label: '', width: 28 },
		];
		this.tableHead(table, columns);
		const body = append(table, $('tbody'));
		document.groundSlabs.forEach((slab, index) => {
			const row = append(body, $('tr'));
			const path = (field: string) => `groundSlabs.${index}.${field}`;
			const set = (key: string) => (value: number | string | undefined) => {
				if (value === undefined || value === '') {
					delete slab[key];
				} else {
					slab[key] = value;
				}
				this.changed(false);
			};
			append(append(row, $('td')), this.textInput(F.id, slab.id, value => {
				slab.id = String(value ?? '');
				this.changed(false);
			}, path('id')));
			append(append(row, $('td')), this.textInput(F.slabThickness, slab.thickness, set('thickness'), path('thickness')));
			append(append(row, $('td')), this.materialInput(slab.material, value => {
				if (value) {
					slab.material = value;
					this.changed(true);
				}
			}, path('material'), true));
			append(append(row, $('td')), this.textInput(F.uniformLoad, slab.uniformLoad, set('uniformLoad'), path('uniformLoad'), '5'));
			append(append(row, $('td')), this.textInput(F.pointLoad, slab.pointLoad, set('pointLoad'), path('pointLoad'), '0'));
			append(append(row, $('td')), this.textInput(F.contactSide, slab.contactSide, set('contactSide'), path('contactSide'), '150'));
			append(append(row, $('td')), this.textInput(F.subgradeModulus, slab.subgradeModulus, set('subgradeModulus'), path('subgradeModulus')));
			const mesh = $<HTMLInputElement>('input.sub-input', { type: 'text', spellcheck: 'false', placeholder: localize('sub.plain', "plain"), 'aria-label': localize('sub.f.slabMesh', "Mesh") });
			mesh.value = formatMesh(slab.mesh);
			this.viewDisposables.add(addDisposableListener(mesh, EventType.CHANGE, () => {
				const parsed = parseMesh(mesh.value);
				if (parsed.error) {
					mesh.classList.add('invalid');
					mesh.title = parsed.error;
					return;
				}
				if (parsed.value) {
					slab.mesh = parsed.value;
					slab.meshMaterial ??= this.context.barMaterial;
				} else {
					delete slab.mesh;
					delete slab.meshMaterial;
				}
				this.changed(false);
			}));
			append(append(row, $('td')), mesh);
			this.utilisationCell(row, this.report?.groundSlabs.find(r => r.id === slab.id)?.utilisation);
			this.removeButton(row, () => {
				document.groundSlabs.splice(index, 1);
				this.changed(true);
			});
		});
		if (!document.groundSlabs.length) {
			append(append(body, $('tr')), $('td.sub-muted', { colspan: String(columns.length) }, localize('sub.noGroundSlabs', "None yet. A slab on grade is checked for its largest post or wheel load (Westergaard) and punching.")));
		}
	}

	/** The block foundations of machines and generators, checked by the code pack's machine foundation rules. */
	private renderMachineFoundations(document: ISubstructure): void {
		const machines = document.machineFoundations ?? [];
		const section = this.section(localize('sub.machines', "Machine foundations"), machines.length, {
			label: localize('sub.addMachine', "Add Machine Foundation"),
			run: () => {
				document.machineFoundations = [...machines, newMachineFoundation(document, this.context)];
				this.changed(true);
			},
		});
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const fields: IFieldSpec[] = [
			{ key: 'length', label: localize('sub.f.mfLength', "L"), unit: M, kind: 'length', min: 0 },
			{ key: 'width', label: localize('sub.f.mfWidth', "B"), unit: M, kind: 'length', min: 0 },
			{ key: 'height', label: localize('sub.f.mfHeight', "Depth"), unit: M, kind: 'length', min: 0 },
			{ key: 'foundingLevel', label: localize('sub.f.mfLevel', "Founding level"), unit: M, kind: 'length' },
			{ key: 'machineMass', label: localize('sub.f.mfMass', "Machine mass"), unit: 't', kind: 'number', min: 0 },
			{ key: 'speed', label: localize('sub.f.mfSpeed', "Speed"), unit: 'rpm', kind: 'number', min: 0 },
			{ key: 'force', label: localize('sub.f.mfForce', "Unbalanced force"), unit: 'kN', kind: 'number', min: 0 },
			{ key: 'unbalance', label: localize('sub.f.mfUnbalance', "Unbalance m·e"), unit: 'kg·m', kind: 'number', min: 0 },
			{ key: 'impulse', label: localize('sub.f.mfImpulse', "Impulse per blow"), unit: 'kN·s', kind: 'number', min: 0 },
			{ key: 'allowableAmplitude', label: localize('sub.f.mfAmplitude', "Maker's amplitude"), unit: MM, kind: 'number', min: 0 },
		];
		const soilFields: IFieldSpec[] = [
			{ key: 'E', label: localize('sub.f.mfE', "E"), unit: 'MPa', kind: 'number', min: 0 },
			{ key: 'G', label: localize('sub.f.mfG', "G"), unit: 'MPa', kind: 'number', min: 0 },
			{ key: 'ks', label: localize('sub.f.mfKs', "ks"), unit: 'kN/m³', kind: 'number', min: 0 },
			{ key: 'stiffness', label: localize('sub.f.mfK', "k"), unit: 'kN/m', kind: 'number', min: 0 },
			{ key: 'damping', label: localize('sub.f.mfD', "Damping D"), kind: 'number', min: 0 },
		];
		const required = new Set(['length', 'width', 'height', 'foundingLevel', 'machineMass', 'speed']);
		const columns = [
			{ label: localize('sub.f.id', "ID"), width: 64 }, { label: localize('sub.f.mfName', "Machine"), width: 140 }, { label: localize('sub.f.mfKind', "Kind"), width: 170 },
			...fields.map(f => ({ label: f.label, unit: f.unit, numeric: true, width: 76 })),
			{ label: localize('sub.f.mfSpring', "Spring from"), width: 150 },
			...soilFields.map(f => ({ label: f.label, unit: f.unit, numeric: true, width: 72 })),
			{ label: localize('sub.f.utilisation', "Utilisation"), numeric: true, width: 120 }, { label: '', width: 28 },
		];
		this.tableHead(table, columns);
		const body = append(table, $('tbody'));
		const kinds = MACHINE_KINDS.map(k => ({ value: k, label: machineKindLabel(k) }));
		const springs = MACHINE_SPRINGS.map(k => ({ value: k, label: machineSpringLabel(k) }));
		machines.forEach((machine: IMachineFoundation, index) => {
			const row = append(body, $('tr'));
			const path = (field: string) => `machineFoundations.${index}.${field}`;
			append(append(row, $('td')), this.textInput({ key: 'id', label: localize('sub.f.id', "ID"), kind: 'text' }, machine.id, value => {
				machine.id = String(value ?? '');
				this.changed(false);
			}, path('id')));
			append(append(row, $('td')), this.textInput({ key: 'name', label: localize('sub.f.mfName', "Machine"), kind: 'text' }, machine.name ?? '', value => {
				if (value) {
					machine.name = String(value);
				} else {
					delete machine.name;
				}
				this.changed(false);
			}, path('name')));
			append(append(row, $('td')), this.selectInput(kinds, machine.kind ?? 'rotary', value => {
				machine.kind = value as MachineKind;
				this.changed(false);
			}, path('kind'), localize('sub.f.mfKind', "Kind")));
			const store = (field: IFieldSpec) => (value: number | string | undefined) => {
				if (typeof value === 'number') {
					machine[field.key] = value;
				} else if (!required.has(field.key)) {
					delete machine[field.key];
				} else {
					return;
				}
				this.changed(false);
			};
			for (const field of fields) {
				append(append(row, $('td')), this.textInput(field, machine[field.key], store(field), path(field.key)));
			}
			append(append(row, $('td')), this.selectInput(springs, machine.stiffnessMethod ?? 'barkan', value => {
				machine.stiffnessMethod = value as MachineSpring;
				this.changed(false);
			}, path('stiffnessMethod'), localize('sub.f.mfSpring', "Spring from")));
			for (const field of soilFields) {
				const placeholder = field.key === 'E' || field.key === 'ks' ? localize('sub.mfFromSoil', "soil report") : undefined;
				append(append(row, $('td')), this.textInput(field, machine[field.key], store(field), path(field.key), placeholder));
			}
			const result = this.report?.machineFoundations?.find(r => r.id === machine.id);
			this.utilisationCell(row, result?.utilisation);
			this.removeButton(row, () => {
				document.machineFoundations = machines.filter((_, i) => i !== index);
				this.changed(true);
			});
		});
		if (!machines.length) {
			append(append(body, $('tr')), $('td.sub-muted', { colspan: String(columns.length) }, localize('sub.noMachines', "None yet. A machine foundation is checked by the code pack's machine foundation rules: resonance against the operating speed, the vibration amplitude, the static soil pressure, the eccentricity and the ground water below the base. The soil's spring comes from 1 Soil Report's E or subgrade modulus unless a test value is entered.")));
		}
		for (const machine of machines) {
			const result = this.report?.machineFoundations?.find(r => r.id === machine.id);
			const dynamics = result?.dynamics;
			const range = (key: string): string | undefined => {
				const value = dynamics?.[key];
				return Array.isArray(value) && value.length === 2 && value.every(v => typeof v === 'number') ? `${formatNumber(value[0], 2)}–${formatNumber(value[1], 2)}` : undefined;
			};
			const fn = range('naturalFrequency');
			const ratio = range('frequencyRatio');
			if (fn && ratio) {
				append(section, $('p.sub-muted', undefined, localize('sub.machineDynamics', "{0}: natural frequency {1} Hz, frequency ratio {2}, damping {3}.", machine.id, fn, ratio, formatNumber(Number(dynamics?.damping ?? 0), 3))));
			}
			const needs = result?.requirements ?? [];
			if (needs.length) {
				append(section, $('p.sub-muted', undefined, localize('sub.machineNeeds', "{0} also needs:", machine.id)));
				const list = append(section, $('ul.sub-muted'));
				for (const need of needs) {
					append(list, $('li', undefined, need));
				}
			}
		}
		const skipped = (this.report?.skipped ?? []).filter(s => s.type === 'machineFoundation');
		for (const s of skipped) {
			append(section, $('p.sub-muted', undefined, localize('sub.machineSkipped', "{0} not checked: {1}", s.id, s.reason)));
		}
	}

	// ───────────────────────────── alpha 9 L8: slopes ─────────────────────────────

	/**
	 * Slopes on 2D sections, drawn or cut from the site's strata (01 Soil Report), checked by the
	 * code pack's slope stability methods (limit equilibrium of slices), with an optional 2D FE.
	 */
	private renderSlopes(document: ISubstructure): void {
		const slopes = document.slopes ?? [];
		const section = this.section(localize('sub.slopes', "Slopes"), slopes.length, {
			label: localize('sub.addSlope', "Add Slope"),
			run: () => this.addSlope(),
		});
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const points = (key: string, label: string): IFieldSpec => ({ key, label, kind: 'text' });
		const surface = points('surface', localize('sub.f.slopeSurface', "Ground surface (x, level; …)"));
		const water = points('water', localize('sub.f.slopeWater', "Water line (x, level; …)"));
		const start = points('start', localize('sub.f.slopeStart', "Start (x, y)"));
		const end = points('end', localize('sub.f.slopeEnd', "End (x, y)"));
		const base: IFieldSpec = { key: 'base', label: localize('sub.f.slopeBase', "Base"), unit: M, kind: 'length' };
		const numbers: IFieldSpec[] = [
			{ key: 'ru', label: localize('sub.f.slopeRu', "ru"), kind: 'number', min: 0, max: 0.99 },
			{ key: 'kh', label: localize('sub.f.slopeKh', "kh"), unit: 'g', kind: 'number', min: 0, max: 1 },
			{ key: 'kv', label: localize('sub.f.slopeKv', "kv"), unit: 'g', kind: 'number', min: 0, max: 1 },
			{ key: 'requiredFS', label: localize('sub.f.slopeFs', "Required F"), kind: 'number', min: 0 },
		];
		const minDepth: IFieldSpec = { key: 'minDepth', label: localize('sub.f.slopeMinDepth', "Least depth"), unit: M, kind: 'length', min: 0 };
		const centres = points('centres', localize('sub.f.slopeCentres', "Centre grid (x, level; x, level)"));
		const columns = [
			{ label: localize('sub.f.id', "ID"), width: 64 }, { label: localize('sub.f.slopeSection', "Section"), width: 150 },
			{ label: start.label, unit: M, width: 110 }, { label: end.label, unit: M, width: 110 },
			{ label: surface.label, unit: M, width: 240 }, { label: base.label, unit: M, numeric: true, width: 72 }, { label: water.label, unit: M, width: 200 },
			...numbers.map(f => ({ label: f.label, unit: f.unit, numeric: true, width: 64 })),
			{ label: localize('sub.f.slopeTemporary', "Temporary"), width: 72 }, { label: localize('sub.f.slopeSeismic', "Seismic"), width: 64 },
			{ label: localize('sub.f.slopeDirection', "Fails"), width: 110 }, { label: localize('sub.f.slopeSearch', "Slip surfaces"), width: 120 },
			{ label: localize('sub.f.slopeSearchMethod', "Search method"), width: 150 }, { label: minDepth.label, unit: M, numeric: true, width: 72 },
			{ label: centres.label, unit: M, width: 160 },
			...SLOPE_METHODS.map(m => ({ label: slopeMethodLabel(m), width: 72 })),
			{ label: localize('sub.f.utilisation', "Utilisation"), numeric: true, width: 120 }, { label: '', width: 28 },
		];
		this.tableHead(table, columns);
		const body = append(table, $('tbody'));
		const sections = [
			{ value: 'drawn', label: localize('sub.slopeSection.drawn', "Drawn") },
			{ value: 'strata', label: localize('sub.slopeSection.strata', "Cut from the site's strata") },
		];
		const directions = [
			{ value: 'auto', label: localize('sub.slopeDirection.auto', "Down the slope") },
			{ value: 'left', label: localize('sub.slopeDirection.left', "To the left") },
			{ value: 'right', label: localize('sub.slopeDirection.right', "To the right") },
		];
		const surfaces = [
			{ value: 'circular', label: localize('sub.slopeSurface.circular', "Circular") },
			{ value: 'nonCircular', label: localize('sub.slopeSurface.nonCircular', "Non-circular") },
		];
		const methods = SLOPE_METHODS.map(m => ({ value: m, label: slopeMethodLabel(m) }));
		slopes.forEach((slope: ISlope, index) => {
			const row = append(body, $('tr'));
			const path = (field: string) => `slopes.${index}.${field}`;
			append(append(row, $('td')), this.textInput({ key: 'id', label: localize('sub.f.id', "ID"), kind: 'text' }, slope.id, value => {
				slope.id = String(value ?? '');
				this.changed(false);
			}, path('id')));
			append(append(row, $('td')), this.selectInput(sections, slope.section ?? 'drawn', value => {
				slope.section = value as ISlope['section'];
				this.changed(true);
			}, path('section'), localize('sub.f.slopeSection', "Section")));
			const strata = slope.section === 'strata';
			for (const field of [start, end]) {
				const current = slope[field.key] as Point | undefined;
				const input = this.pointsInput(field, current ? [current] : undefined, found => {
					if (found) {
						slope[field.key] = found[0];
					} else {
						delete slope[field.key];
					}
					return true;
				}, path(field.key), true);
				input.disabled = !strata;
				append(append(row, $('td')), input);
			}
			append(append(row, $('td')), this.pointsInput(surface, slope.surface, found => {
				if (found) {
					slope.surface = found;
				} else {
					delete slope.surface;
				}
				return true;
			}, path('surface'), false, strata ? localize('sub.slopeSurfaceFromStrata', "the boreholes' ground") : undefined));
			this.fieldCell(row, slope, base, path('base'));
			append(append(row, $('td')), this.pointsInput(water, slope.water, found => {
				if (found) {
					slope.water = found;
				} else {
					delete slope.water;
				}
				return true;
			}, path('water'), false, strata ? localize('sub.slopeWaterFromStrata', "the boreholes' water table") : localize('sub.slopeNoWater', "none")));
			for (const field of numbers) {
				this.fieldCell(row, slope, field, path(field.key));
			}
			for (const flag of ['temporary', 'seismic'] as const) {
				append(append(row, $('td')), this.checkInput(slope[flag], value => {
					if (value) {
						slope[flag] = true;
					} else {
						delete slope[flag];
					}
					this.changed(false);
				}, path(flag), flag === 'temporary' ? localize('sub.f.slopeTemporary', "Temporary") : localize('sub.f.slopeSeismic', "Seismic")));
			}
			append(append(row, $('td')), this.selectInput(directions, slope.direction ?? 'auto', value => {
				if (value === 'auto') {
					delete slope.direction;
				} else {
					slope.direction = value as ISlope['direction'];
				}
				this.changed(false);
			}, path('direction'), localize('sub.f.slopeDirection', "Fails")));
			// The search's settings: created on the first edit (the file keeps only what was set).
			const search = (): NonNullable<ISlope['search']> => slope.search ??= {};
			append(append(row, $('td')), this.selectInput(surfaces, slope.search?.surface ?? 'circular', value => {
				search().surface = value as 'circular' | 'nonCircular';
				this.changed(false);
			}, path('search.surface'), localize('sub.f.slopeSearch', "Slip surfaces")));
			append(append(row, $('td')), this.selectInput(methods, slope.search?.method ?? '', value => {
				if (value) {
					search().method = value as SlopeMethod;
				} else {
					delete search().method;
				}
				this.changed(false);
			}, path('search.method'), localize('sub.f.slopeSearchMethod', "Search method"), true));
			append(append(row, $('td')), this.textInput(minDepth, slope.search?.minDepth, value => {
				if (typeof value === 'number') {
					search().minDepth = value;
				} else {
					delete search().minDepth;
				}
				this.changed(false);
			}, path('search.minDepth')));
			const given = slope.search?.centres;
			const box: Point[] | undefined = given?.length === 4 ? [[given[0], given[1]], [given[2], given[3]]] : undefined;
			append(append(row, $('td')), this.pointsInput(centres, box, found => {
				if (found && found.length !== 2) {
					return false;
				}
				if (found) {
					search().centres = [found[0][0], found[0][1], found[1][0], found[1][1]];
				} else {
					delete search().centres;
				}
				return true;
			}, path('search.centres'), false, localize('sub.slopeCentresAuto', "above the slope")));
			for (const method of SLOPE_METHODS) {
				append(append(row, $('td')), this.checkInput(slope.methods?.includes(method), value => {
					const chosen = new Set(slope.methods ?? []);
					if (value) {
						chosen.add(method);
					} else {
						chosen.delete(method);
					}
					if (chosen.size) {
						slope.methods = SLOPE_METHODS.filter(m => chosen.has(m));
					} else {
						delete slope.methods; // none ticked: the code pack's methods
					}
					this.changed(false);
				}, path(`methods.${method}`), slopeMethodLabel(method)));
			}
			const result = this.report?.slopes?.find(r => r.id === slope.id);
			this.utilisationCell(row, result?.utilisation);
			this.removeButton(row, () => {
				document.slopes = slopes.filter((_, i) => i !== index);
				this.changed(true);
			});
		});
		if (!slopes.length) {
			append(append(body, $('tr')), $('td.sub-muted', { colspan: String(columns.length) }, localize('sub.noSlopes', "None yet. A slope is checked on a 2D section, drawn or cut from the site's strata, by the code pack's limit equilibrium methods (Bishop, Janbu, Spencer, Morgenstern-Price) against its required factor of safety or partial factors, with the water, surcharges, the pseudo-static seismic coefficients and soil nails or anchors.")));
		} else {
			this.renderSlopeSoils(section, slopes);
			this.renderSlopeStrata(section, slopes);
			this.renderSlopeLoads(section, slopes);
			this.renderSlopeNails(section, slopes);
			this.renderSlopeFe(section, document, slopes);
			this.renderSlopeResults(section, slopes);
		}
		append(section, $('p.sub-muted', undefined, localize('sub.slopesNote', "Points are typed as x, level pairs in m separated by semicolons (x along the section from its left end). Tick methods to run only those; none ticked runs the code pack's. A section cut from the strata takes its soils from the boreholes' layers of each unit (U1, U2, …): a soil row with the unit's id overrides single values, and a soil FILL gives a designed fill its own values.")));
	}

	/** A text input of section points ("x, level; …" in m, stored in mm); `store` returns false to refuse. */
	private pointsInput(field: IFieldSpec, points: readonly Point[] | undefined, store: (points: Point[] | undefined) => boolean, key: string, single = false, placeholder?: string): HTMLInputElement {
		return this.textInput(field, formatSectionPoints(points), value => {
			const found = parseSectionPoints(String(value ?? ''));
			if (found === null || (single && found && found.length !== 1) || !store(found ?? undefined)) {
				this.notificationService.warn(localize('sub.badPoints', "{0}: type x, level pairs in m separated by semicolons, e.g. 0, 10; 20, 0.", field.label));
				return;
			}
			this.changed(false);
		}, key, placeholder);
	}

	/** Alpha 9 L8: the soils of each slope (a unit's id overrides the boreholes' values). */
	private renderSlopeSoils(section: HTMLElement, slopes: ISlope[]): void {
		const heading = append(section, $('.sub-section-heading'));
		append(heading, $('span.sub-section-title', undefined, localize('sub.slopeSoils', "Slope soils")));
		this.addRowButton(heading, localize('sub.addSlopeSoil', "Add Soil"), () => {
			const slope = slopes[slopes.length - 1];
			const taken = (slope.soils ?? []).map(s => s.id);
			let n = 1;
			while (taken.includes(`S${n}`)) {
				n++;
			}
			slope.soils = [...(slope.soils ?? []), { id: `S${n}`, unitWeight: 18, c: 0, phi: 30 }];
			this.changed(true);
		});
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const fields: IFieldSpec[] = [
			{ key: 'name', label: localize('sub.f.soilName', "Name"), kind: 'text' },
			{ key: 'unitWeight', label: localize('sub.f.soilGamma', "γ"), unit: 'kN/m³', kind: 'number', min: 0 },
			{ key: 'saturatedUnitWeight', label: localize('sub.f.soilGammaSat', "γsat"), unit: 'kN/m³', kind: 'number', min: 0 },
			{ key: 'c', label: localize('sub.f.soilC', "c'"), unit: 'kPa', kind: 'number', min: 0 },
			{ key: 'phi', label: localize('sub.f.soilPhi', "φ'"), unit: '°', kind: 'number', min: 0, max: 50 },
			{ key: 'cu', label: localize('sub.f.soilCu', "cu"), unit: 'kPa', kind: 'number', min: 0 },
			{ key: 'ru', label: localize('sub.f.soilRu', "ru"), kind: 'number', min: 0, max: 0.99 },
			{ key: 'E', label: localize('sub.f.soilE', "E (FE)"), unit: 'MPa', kind: 'number', min: 0 },
			{ key: 'poisson', label: localize('sub.f.soilNu', "ν (FE)"), kind: 'number', min: 0, max: 0.49 },
			{ key: 'dilatancy', label: localize('sub.f.soilPsi', "ψ (FE)"), unit: '°', kind: 'number', min: 0, max: 30 },
		];
		const strengths = [
			{ value: 'drained', label: localize('sub.soilStrength.drained', "Drained (c', φ')") },
			{ value: 'undrained', label: localize('sub.soilStrength.undrained', "Undrained (cu)") },
		];
		const models = [
			{ value: 'mohrCoulomb', label: localize('sub.soilModel.mc', "Mohr-Coulomb") },
			{ value: 'multiYield', label: localize('sub.soilModel.multiYield', "Hardening (multi-yield)") },
			{ value: 'vonMises', label: localize('sub.soilModel.vonMises', "Von Mises (undrained)") },
		];
		this.tableHead(table, [
			{ label: localize('sub.f.slope', "Slope"), width: 64 }, { label: localize('sub.f.id', "ID"), width: 64 },
			...fields.map(f => ({ label: f.label, unit: f.unit, numeric: f.kind !== 'text', width: f.kind === 'text' ? 120 : 64 })),
			{ label: localize('sub.f.soilStrength', "Strength"), width: 130 }, { label: localize('sub.f.soilModel', "FE model"), width: 150 }, { label: '', width: 28 },
		]);
		const body = append(table, $('tbody'));
		slopes.forEach((slope, s) => {
			(slope.soils ?? []).forEach((soil: ISlopeSoil, index) => {
				const row = append(body, $('tr'));
				const path = (field: string) => `slopes.${s}.soils.${index}.${field}`;
				append(row, $('td', undefined, slope.id));
				append(append(row, $('td')), this.textInput({ key: 'id', label: localize('sub.f.id', "ID"), kind: 'text' }, soil.id, value => {
					const old = soil.id;
					soil.id = String(value ?? '');
					for (const stratum of slope.strata ?? []) {
						if (stratum.soil === old) {
							stratum.soil = soil.id;
						}
					}
					this.changed(false);
				}, path('id')));
				for (const field of fields) {
					this.fieldCell(row, soil, field, path(field.key));
				}
				append(append(row, $('td')), this.selectInput(strengths, soil.strength ?? '', value => {
					if (value) {
						soil.strength = value as ISlopeSoil['strength'];
					} else {
						delete soil.strength;
					}
					this.changed(false);
				}, path('strength'), localize('sub.f.soilStrength', "Strength"), true));
				append(append(row, $('td')), this.selectInput(models, soil.model ?? '', value => {
					if (value) {
						soil.model = value as ISlopeSoil['model'];
					} else {
						delete soil.model;
					}
					this.changed(false);
				}, path('model'), localize('sub.f.soilModel', "FE model"), true));
				this.removeButton(row, () => {
					slope.soils = (slope.soils ?? []).filter((_, i) => i !== index);
					this.changed(true);
				});
			});
		});
	}

	/** Alpha 9 L8: the strata of the drawn sections, from the top down (the first's top is the ground). */
	private renderSlopeStrata(section: HTMLElement, slopes: ISlope[]): void {
		const drawn = slopes.filter(s => (s.section ?? 'drawn') === 'drawn');
		if (!drawn.length) {
			return;
		}
		const heading = append(section, $('.sub-section-heading'));
		append(heading, $('span.sub-section-title', undefined, localize('sub.slopeStrata', "Slope strata")));
		this.addRowButton(heading, localize('sub.addSlopeStratum', "Add Stratum"), () => {
			const slope = drawn[drawn.length - 1];
			const soil = slope.soils?.[slope.soils.length - 1]?.id ?? 'S1';
			slope.strata = [...(slope.strata ?? []), { soil }];
			this.changed(true);
		});
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const top: IFieldSpec = { key: 'points', label: localize('sub.f.stratumTop', "Top line (x, level; …)"), kind: 'text' };
		this.tableHead(table, [
			{ label: localize('sub.f.slope', "Slope"), width: 64 }, { label: localize('sub.f.stratumSoil', "Soil"), width: 120 },
			{ label: top.label, unit: M, width: 320 }, { label: '', width: 28 },
		]);
		const body = append(table, $('tbody'));
		for (const slope of drawn) {
			const s = (this.document?.slopes ?? []).indexOf(slope);
			const soils = (slope.soils ?? []).map(soil => ({ value: soil.id, label: soil.name ? `${soil.id} (${soil.name})` : soil.id }));
			(slope.strata ?? []).forEach((stratum: ISlopeStratum, index) => {
				const row = append(body, $('tr'));
				const path = (field: string) => `slopes.${s}.strata.${index}.${field}`;
				append(row, $('td', undefined, slope.id));
				append(append(row, $('td')), this.selectInput(soils, stratum.soil, value => {
					stratum.soil = value;
					this.changed(false);
				}, path('soil'), localize('sub.f.stratumSoil', "Soil")));
				const input = this.pointsInput(top, stratum.points, found => {
					if (found) {
						stratum.points = found;
					} else {
						delete stratum.points;
					}
					return true;
				}, path('points'), false, index === 0 ? localize('sub.stratumGround', "the ground surface") : undefined);
				input.disabled = index === 0;
				append(append(row, $('td')), input);
				this.removeButton(row, () => {
					slope.strata = (slope.strata ?? []).filter((_, i) => i !== index);
					this.changed(true);
				});
			});
		}
	}

	/** Alpha 9 L8: strip loads on the slopes' ground. */
	private renderSlopeLoads(section: HTMLElement, slopes: ISlope[]): void {
		const heading = append(section, $('.sub-section-heading'));
		append(heading, $('span.sub-section-title', undefined, localize('sub.slopeLoads', "Slope surcharges")));
		this.addRowButton(heading, localize('sub.addSlopeLoad', "Add Surcharge"), () => {
			const slope = slopes[slopes.length - 1];
			const x = slope.surface?.[0]?.[0] ?? 0;
			slope.surcharges = [...(slope.surcharges ?? []), { start: x, end: x + 5000, pressure: 10 }];
			this.changed(true);
		});
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const fields: IFieldSpec[] = [
			{ key: 'start', label: localize('sub.f.slopeLoadStart', "From x"), unit: M, kind: 'length' },
			{ key: 'end', label: localize('sub.f.slopeLoadEnd', "To x"), unit: M, kind: 'length' },
			{ key: 'pressure', label: localize('sub.f.slopeLoadPressure', "Pressure"), unit: 'kPa', kind: 'number', min: 0 },
		];
		this.tableHead(table, [
			{ label: localize('sub.f.slope', "Slope"), width: 64 }, ...fields.map(f => ({ label: f.label, unit: f.unit, numeric: true, width: 84 })),
			{ label: localize('sub.f.slopeLoadPermanent', "Permanent"), width: 72 }, { label: '', width: 28 },
		]);
		const body = append(table, $('tbody'));
		slopes.forEach((slope, s) => {
			(slope.surcharges ?? []).forEach((load: ISlopeSurcharge, index) => {
				const row = append(body, $('tr'));
				const path = (field: string) => `slopes.${s}.surcharges.${index}.${field}`;
				append(row, $('td', undefined, slope.id));
				for (const field of fields) {
					append(append(row, $('td')), this.textInput(field, load[field.key], value => {
						if (typeof value === 'number') {
							load[field.key] = value;
							this.changed(false);
						}
					}, path(field.key)));
				}
				append(append(row, $('td')), this.checkInput(load.permanent, value => {
					if (value) {
						load.permanent = true;
					} else {
						delete load.permanent;
					}
					this.changed(false);
				}, path('permanent'), localize('sub.f.slopeLoadPermanent', "Permanent")));
				this.removeButton(row, () => {
					slope.surcharges = (slope.surcharges ?? []).filter((_, i) => i !== index);
					this.changed(true);
				});
			});
		});
	}

	/** Alpha 9 L8: soil nails and ground anchors of the slopes (resisting forces). */
	private renderSlopeNails(section: HTMLElement, slopes: ISlope[]): void {
		const heading = append(section, $('.sub-section-heading'));
		append(heading, $('span.sub-section-title', undefined, localize('sub.slopeNails', "Soil nails and anchors")));
		this.addRowButton(heading, localize('sub.addSlopeNail', "Add Nail"), () => {
			const slope = slopes[slopes.length - 1];
			const taken = (slope.nails ?? []).map(n => n.id);
			let n = 1;
			while (taken.includes(`N${n}`)) {
				n++;
			}
			const [x, level] = slope.surface?.[1] ?? [0, this.context.groundLevel];
			slope.nails = [...(slope.nails ?? []), { id: `N${n}`, kind: 'nail', x, level: level - 1000, inclination: 15, length: 8000, spacing: 1500, capacity: 250, bond: 100, diameter: 100 }];
			this.changed(true);
		});
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const fields: IFieldSpec[] = [
			{ key: 'x', label: localize('sub.f.nailX', "Head x"), unit: M, kind: 'length' },
			{ key: 'level', label: localize('sub.f.nailLevel', "Head level"), unit: M, kind: 'length' },
			{ key: 'inclination', label: localize('sub.f.nailAngle', "Below horizontal"), unit: '°', kind: 'number', min: 0, max: 89 },
			{ key: 'length', label: localize('sub.f.nailLength', "Length"), unit: M, kind: 'length', min: 0 },
			{ key: 'fixedLength', label: localize('sub.f.nailFixed', "Fixed length"), unit: M, kind: 'length', min: 0 },
			{ key: 'spacing', label: localize('sub.f.nailSpacing', "Spacing"), unit: MM, kind: 'number', min: 0 },
			{ key: 'capacity', label: localize('sub.f.nailCapacity', "Tensile capacity"), unit: 'kN', kind: 'number', min: 0 },
			{ key: 'bond', label: localize('sub.f.nailBond', "Bond qs"), unit: 'kPa', kind: 'number', min: 0 },
			{ key: 'diameter', label: localize('sub.f.nailDiameter', "Hole Ø"), unit: MM, kind: 'number', min: 0 },
			{ key: 'headCapacity', label: localize('sub.f.nailHead', "Head capacity"), unit: 'kN', kind: 'number', min: 0 },
		];
		const required = new Set(['x', 'level', 'length', 'capacity', 'bond']);
		const kinds = [
			{ value: 'nail', label: localize('sub.nailKind.nail', "Soil nail") },
			{ value: 'anchor', label: localize('sub.nailKind.anchor', "Ground anchor") },
		];
		this.tableHead(table, [
			{ label: localize('sub.f.slope', "Slope"), width: 64 }, { label: localize('sub.f.id', "ID"), width: 64 }, { label: localize('sub.f.nailKind', "Kind"), width: 120 },
			...fields.map(f => ({ label: f.label, unit: f.unit, numeric: true, width: 76 })), { label: '', width: 28 },
		]);
		const body = append(table, $('tbody'));
		slopes.forEach((slope, s) => {
			(slope.nails ?? []).forEach((nail: ISlopeNail, index) => {
				const row = append(body, $('tr'));
				const path = (field: string) => `slopes.${s}.nails.${index}.${field}`;
				append(row, $('td', undefined, slope.id));
				append(append(row, $('td')), this.textInput({ key: 'id', label: localize('sub.f.id', "ID"), kind: 'text' }, nail.id, value => {
					nail.id = String(value ?? '');
					this.changed(false);
				}, path('id')));
				append(append(row, $('td')), this.selectInput(kinds, nail.kind ?? 'nail', value => {
					nail.kind = value as ISlopeNail['kind'];
					this.changed(true);
				}, path('kind'), localize('sub.f.nailKind', "Kind")));
				for (const field of fields) {
					append(append(row, $('td')), this.textInput(field, nail[field.key], value => {
						if (typeof value === 'number') {
							nail[field.key] = value;
						} else if (!required.has(field.key)) {
							delete nail[field.key];
						} else {
							return;
						}
						this.changed(false);
					}, path(field.key)));
				}
				this.removeButton(row, () => {
					slope.nails = (slope.nails ?? []).filter((_, i) => i !== index);
					this.changed(true);
				});
			});
		});
	}

	/** Alpha 9 L8: the optional 2D FE of each slope's section (for experienced users). */
	private renderSlopeFe(section: HTMLElement, document: ISubstructure, slopes: ISlope[]): void {
		const heading = append(section, $('.sub-section-heading'));
		append(heading, $('span.sub-section-title', undefined, localize('sub.slopeFe', "2D FE (plane strain, for experienced users)")));
		const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
		const meshSize: IFieldSpec = { key: 'meshSize', label: localize('sub.f.feMesh', "Mesh size"), unit: MM, kind: 'number', min: 100 };
		const wallX: IFieldSpec = { key: 'wallX', label: localize('sub.f.feWallX', "Wall x"), unit: M, kind: 'length' };
		const steps: IFieldSpec = { key: 'steps', label: localize('sub.f.feSteps', "Load steps"), kind: 'number', min: 1, max: 100 };
		const walls = (document.excavations ?? []).filter(e => e.wall?.wallType).map(e => ({ value: e.id, label: e.id }));
		const sides = [
			{ value: 'right', label: localize('sub.feSide.right', "Dug out to the right") },
			{ value: 'left', label: localize('sub.feSide.left', "Dug out to the left") },
		];
		this.tableHead(table, [
			{ label: localize('sub.f.slope', "Slope"), width: 64 }, { label: localize('sub.f.feRun', "Run"), width: 48 },
			{ label: meshSize.label, unit: MM, numeric: true, width: 80 }, { label: localize('sub.f.feSrm', "Strength reduction"), width: 90 },
			{ label: localize('sub.f.feExcavation', "Excavation (P1 wall and stages)"), width: 170 }, { label: wallX.label, unit: M, numeric: true, width: 80 },
			{ label: localize('sub.f.feSide', "Side"), width: 150 }, { label: steps.label, numeric: true, width: 72 },
		]);
		const body = append(table, $('tbody'));
		slopes.forEach((slope, s) => {
			const row = append(body, $('tr'));
			const path = (field: string) => `slopes.${s}.fe.${field}`;
			const fe = slope.fe;
			append(row, $('td', undefined, slope.id));
			append(append(row, $('td')), this.checkInput(fe?.run, value => {
				if (value) {
					slope.fe = { ...(slope.fe ?? {}), run: true };
				} else if (slope.fe) {
					delete slope.fe.run;
				}
				this.changed(true);
			}, path('run'), localize('sub.f.feRun', "Run")));
			this.fieldCell(row, fe, meshSize, path('meshSize'), !fe?.run);
			const srm = this.checkInput(fe?.strengthReduction !== false, value => {
				if (!slope.fe) {
					return;
				}
				if (value) {
					delete slope.fe.strengthReduction;
				} else {
					slope.fe.strengthReduction = false;
				}
				this.changed(false);
			}, path('strengthReduction'), localize('sub.f.feSrm', "Strength reduction"));
			srm.disabled = !fe?.run;
			append(append(row, $('td')), srm);
			const excavation = this.selectInput(walls, fe?.excavation ?? '', value => {
				if (!slope.fe) {
					return;
				}
				if (value) {
					slope.fe.excavation = value;
				} else {
					delete slope.fe.excavation;
				}
				this.changed(true);
			}, path('excavation'), localize('sub.f.feExcavation', "Excavation (P1 wall and stages)"), true);
			excavation.disabled = !fe?.run;
			append(append(row, $('td')), excavation);
			this.fieldCell(row, fe, wallX, path('wallX'), !fe?.excavation);
			const side = this.selectInput(sides, fe?.side ?? 'right', value => {
				if (slope.fe) {
					slope.fe.side = value as 'left' | 'right';
					this.changed(false);
				}
			}, path('side'), localize('sub.f.feSide', "Side"));
			side.disabled = !fe?.excavation;
			append(append(row, $('td')), side);
			this.fieldCell(row, fe, steps, path('steps'), !fe?.run);
		});
		append(section, $('p.sub-muted', undefined, localize('sub.slopeFeNote', "The 2D FE meshes the section with Gmsh and analyses it with OpenSees in plane strain: gravity on the elastic soil for the at-rest stresses, then the soil models (Mohr-Coulomb by default), the excavation's stages with its wall and supports when one is linked (the half of a symmetric excavation, dug out to the section's edge), and the factor of safety by reducing c' and tan φ' until the analysis fails. It is reported beside the limit equilibrium, which is the check; it runs with every check of the substructure, so it slows them down.")));
	}

	/** A small "Add …" button in a sub-heading. */
	private addRowButton(heading: HTMLElement, label: string, run: () => void): void {
		const button = append(heading, $<HTMLButtonElement>('button.sub-add', { type: 'button' }));
		append(button, $(ThemeIcon.asCSSSelector(Codicon.add)));
		append(button, $('span', undefined, label));
		this.viewDisposables.add(addDisposableListener(button, EventType.CLICK, run));
	}

	/** Alpha 9 L8: each slope's section with its critical surfaces, the factors of safety and the 2D FE. */
	private renderSlopeResults(section: HTMLElement, slopes: ISlope[]): void {
		for (const slope of slopes) {
			const found = this.report?.slopes?.find(r => r.id === slope.id);
			const result = found?.slope;
			const heading = append(section, $('.sub-section-heading'));
			append(heading, $('span.sub-section-title', undefined, localize('sub.slopeResults', "{0}: section and slip surfaces", slope.id)));
			this.slopePlot(section, slope, result);
			if (!result) {
				const reason = found?.checks.find(c => !c.ok)?.note;
				append(section, $('p.sub-muted', undefined, reason ?? localize('sub.slopeNoResult', "The factors of safety appear here after the check (the section above is as drawn).")));
				continue;
			}
			append(section, $('p.sub-muted', undefined, localize('sub.slopeSource', "{0}; fails to the {1}.", result.section.source, result.direction === 'left' ? localize('sub.left', "left") : localize('sub.right', "right"))));
			const table = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
			this.tableHead(table, [
				{ label: localize('sub.f.slopeCase', "Case"), width: 220 }, { label: localize('sub.f.slopeMethod', "Method"), width: 190 },
				{ label: 'F', numeric: true, width: 64 }, { label: localize('sub.f.slopeRequired', "Required"), numeric: true, width: 72 },
				{ label: 'λ', numeric: true, width: 64 }, { label: localize('sub.f.slopeNote', "Note"), width: 320 },
			]);
			const body = append(table, $('tbody'));
			for (const c of result.cases) {
				for (const r of c.results) {
					const row = append(body, $('tr'));
					const fs = r.fs === null ? '–' : formatNumber(r.fs, 3);
					const cell = append(row, $('td', undefined, c.name));
					cell.title = c.note;
					append(row, $('td', undefined, slopeMethodLabel(r.method)));
					const fsCell = append(row, $('td.number', undefined, fs));
					if (r.fs !== null) {
						fsCell.classList.add(`band-${utilisationBand(c.required / Math.max(r.fs, 1e-9))}`);
					}
					append(row, $('td.number', undefined, formatNumber(c.required, 2)));
					append(row, $('td.number', undefined, r.lambda === null ? '–' : formatNumber(r.lambda, 3)));
					append(row, $('td', undefined, r.note));
				}
			}
			if (result.soils.length) {
				const soils = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
				this.tableHead(soils, [
					{ label: localize('sub.f.soilId', "Soil"), width: 120 }, { label: 'γ', unit: 'kN/m³', numeric: true }, { label: 'γsat', unit: 'kN/m³', numeric: true },
					{ label: localize('sub.f.soilCOrCu', "c' or cu"), unit: 'kPa', numeric: true }, { label: localize('sub.f.soilPhiResult', "φ'"), unit: '°', numeric: true }, { label: localize('sub.f.soilFrom', "From"), width: 360 },
				]);
				const rows = append(soils, $('tbody'));
				for (const soil of result.soils) {
					const row = append(rows, $('tr'));
					for (const cell of [soil.name || soil.id, formatNumber(soil.gamma, 1), formatNumber(soil.gammaSat, 1), formatNumber(soil.undrained ? soil.cu ?? soil.c : soil.c, 1), soil.undrained ? '–' : formatNumber(soil.phi, 1), soil.source]) {
						append(row, $('td', undefined, cell));
					}
				}
			}
			const fe = result.fe;
			if (fe?.error) {
				append(section, $('p.sub-muted', undefined, fe.error));
			} else if (fe) {
				append(section, $('p.sub-muted', undefined, localize('sub.slopeFeSummary', "2D FE: largest displacement {0} mm, {1} plastic points; strength reduction {2}.",
					formatNumber(fe.maxDisplacement ?? 0, 1), fe.plasticPoints ?? 0, fe.fs !== null && fe.fs !== undefined ? `F = ${formatNumber(fe.fs, 2)} (${fe.fsHow ?? ''})` : fe.fsHow ?? '–')));
				this.slopeFePlot(section, fe);
				if (fe.stages?.length) {
					const ids = Object.keys(fe.stages[fe.stages.length - 1].forces ?? {});
					const stages = append(append(section, $('.sub-table-scroll')), $('table.sub-table'));
					this.tableHead(stages, [
						{ label: localize('sub.f.stageName', "Stage"), width: 170 }, { label: localize('sub.f.dig', "Dig"), unit: M, numeric: true },
						{ label: 'M+', unit: 'kN·m/m', numeric: true }, { label: 'M-', unit: 'kN·m/m', numeric: true }, { label: 'V', unit: 'kN/m', numeric: true },
						{ label: localize('sub.f.wallTop', "Wall top"), unit: MM, numeric: true }, { label: localize('sub.f.largest', "Largest"), unit: MM, numeric: true },
						...ids.map(id => ({ label: id, unit: 'kN/m', numeric: true })),
					]);
					const rows = append(stages, $('tbody'));
					for (const stage of fe.stages) {
						const row = append(rows, $('tr'));
						for (const cell of [stage.name, formatNumber(stage.level, 2), formatNumber(stage.Mmax, 1), formatNumber(stage.Mmin, 1), formatNumber(stage.Vmax, 1),
							stage.wallTop === null ? '–' : formatNumber(stage.wallTop, 1), formatNumber(stage.maxDisplacement, 1), ...ids.map(id => stage.forces[id] === undefined ? '–' : formatNumber(stage.forces[id], 1))]) {
							append(row, $('td', undefined, cell));
						}
					}
				}
			}
		}
	}

	/**
	 * The section of a slope to scale: its ground, strata, base and water, nails and surcharges,
	 * the circle centres searched (shaded by their lowest F) and each method's critical surface of
	 * the first case. Before a check, the drawn section as entered.
	 */
	private slopePlot(parent: HTMLElement, slope: ISlope, result: ISlopeResult | undefined): void {
		const mm = (points: readonly Point[] | undefined) => (points ?? []).map(([x, z]) => [x / 1000, z / 1000]);
		const surface = result ? result.section.surface.map(p => [p[0], p[1]]) : mm(slope.surface);
		if (surface.length < 2) {
			return;
		}
		const strata = result ? result.section.strata.slice(1).map(s => s.top.map(p => [p[0], p[1]])) : (slope.strata ?? []).slice(1).map(s => mm(s.points));
		const water = result ? (result.section.water ?? []).map(p => [p[0], p[1]]) : mm(slope.water);
		const base = result ? result.section.base : typeof slope.base === 'number' ? slope.base / 1000 : undefined;
		const surfaces: { method: string; points: number[][] }[] = [];
		for (const r of result?.cases[0]?.results ?? []) {
			if (r.surface) {
				surfaces.push({ method: r.method, points: r.surface.points.map(p => [p[0], p[1]]) });
			}
		}
		const all = [...surface, ...strata.flat(), ...water, ...surfaces.flatMap(s => s.points)];
		const xs = all.map(p => p[0]);
		const zs = [...all.map(p => p[1]), ...(base !== undefined ? [base] : [])];
		const x0 = Math.min(...xs), x1 = Math.max(...xs), z0 = Math.min(...zs), z1 = Math.max(...zs);
		// W4B-18: room on the left and below for the axes' values in metres.
		const width = 680, pad = 24, left = 44, below = 30;
		const scale = Math.min((width - left - pad) / Math.max(x1 - x0, 1), 300 / Math.max(z1 - z0, 1));
		const height = Math.round((z1 - z0) * scale + pad + below);
		const X = (x: number) => left + (x - x0) * scale;
		const Z = (z: number) => height - below - (z - z0) * scale;
		const box = append(parent, $('.sub-slope-plot'));
		const chart = svg(box, 'svg', { width, height, viewBox: `0 0 ${width} ${height}`, role: 'img', 'aria-label': localize('sub.slopePlot', "Section of {0}", slope.id) });
		// The axes: distance and level [m] at a round step, to scale.
		const step = (span: number) => [1, 2, 5, 10, 20, 50, 100].find(v => span / v <= 8) ?? 200;
		const axis = { stroke: 'var(--vscode-descriptionForeground)', 'stroke-width': 0.5 };
		const label = { fill: 'var(--vscode-descriptionForeground)', 'font-size': 10 };
		svg(chart, 'line', { x1: X(x0), y1: Z(z0), x2: X(x1), y2: Z(z0), ...axis });
		svg(chart, 'line', { x1: X(x0), y1: Z(z0), x2: X(x0), y2: Z(z1), ...axis });
		const dx = step(x1 - x0), dz = step(z1 - z0);
		for (let x = Math.ceil(x0 / dx) * dx; x <= x1 + 1e-9; x += dx) {
			svg(chart, 'line', { x1: X(x), y1: Z(z0), x2: X(x), y2: Z(z0) + 4, ...axis });
			svg(chart, 'text', { x: X(x), y: Z(z0) + 14, 'text-anchor': 'middle', ...label }, formatNumber(x, 0));
		}
		for (let z = Math.ceil(z0 / dz) * dz; z <= z1 + 1e-9; z += dz) {
			svg(chart, 'line', { x1: X(x0) - 4, y1: Z(z), x2: X(x0), y2: Z(z), ...axis });
			svg(chart, 'text', { x: X(x0) - 6, y: Z(z) + 3, 'text-anchor': 'end', ...label }, formatNumber(z, 0));
		}
		svg(chart, 'text', { x: X(x1), y: height - 4, 'text-anchor': 'end', ...label }, localize('sub.slopeAxisX', "distance [m]"));
		svg(chart, 'text', { x: 2, y: 10, ...label }, localize('sub.slopeAxisZ', "level [m]"));
		const line = (points: number[][], stroke: string, extra: Record<string, string | number> = {}) => {
			if (points.length > 1) {
				svg(chart, 'polyline', { points: points.map(p => `${X(p[0]).toFixed(1)},${Z(p[1]).toFixed(1)}`).join(' '), fill: 'none', stroke, 'stroke-width': 1.5, ...extra });
			}
		};
		// The ground as a filled body down to the base.
		const bottom = base ?? z0;
		const body = [...surface, [surface[surface.length - 1][0], bottom], [surface[0][0], bottom]];
		svg(chart, 'polygon', { points: body.map(p => `${X(p[0]).toFixed(1)},${Z(p[1]).toFixed(1)}`).join(' '), fill: 'var(--vscode-editorWidget-background)', stroke: 'none' });
		for (const top of strata) {
			line(top, 'var(--vscode-descriptionForeground)', { 'stroke-dasharray': '4 3', 'stroke-width': 1 });
		}
		if (base !== undefined) {
			line([[x0, base], [x1, base]], 'var(--vscode-descriptionForeground)', { 'stroke-width': 1 });
		}
		line(water, 'var(--vscode-charts-blue)', { 'stroke-dasharray': '6 3' });
		line(surface, 'var(--vscode-foreground)');
		for (const nail of result?.section.nails ?? []) {
			line([[nail.head[0], nail.head[1]], [nail.end[0], nail.end[1]]], 'var(--vscode-charts-purple)', { 'stroke-width': 2 });
		}
		for (const load of result?.section.surcharges ?? []) {
			const zTop = Math.max(...surface.map(p => p[1]));
			svg(chart, 'rect', { x: X(load.start), y: Z(zTop) - 10, width: Math.max(X(load.end) - X(load.start), 1), height: 6, fill: 'var(--vscode-charts-orange)', opacity: 0.7 });
		}
		const grid = result?.grid ?? [];
		const values = grid.map(g => g[2]).filter((v): v is number => typeof v === 'number');
		const lo = values.length ? Math.min(...values) : 0, hi = values.length ? Math.max(...values) : 1;
		for (const [gx, gz, f] of grid) {
			if (typeof gx === 'number' && typeof gz === 'number' && gx >= x0 && gx <= x1 && gz >= z0 && gz <= z1) {
				const shade = typeof f === 'number' ? 1 - (f - lo) / Math.max(hi - lo, 1e-9) : 0;
				svg(chart, 'circle', { cx: X(gx), cy: Z(gz), r: 2, fill: 'var(--vscode-charts-red)', opacity: (0.15 + 0.6 * shade).toFixed(2) });
			}
		}
		const colors: Record<string, string> = { bishop: 'var(--vscode-charts-red)', janbu: 'var(--vscode-charts-orange)', spencer: 'var(--vscode-charts-green)', morgensternPrice: 'var(--vscode-charts-blue)' };
		for (const s of surfaces) {
			line(s.points, colors[s.method] ?? 'var(--vscode-charts-red)', { 'stroke-width': 2 });
		}
		// W4B-18: a legend of what is drawn, each with its colour.
		const legend = append(box, $('div.sub-muted.sub-slope-legend'));
		const key = (color: string, text: string, dashed = false) => {
			const item = append(legend, $('span.sub-slope-key'));
			append(item, $('span.sub-slope-swatch', { style: `border-top: 2px ${dashed ? 'dashed' : 'solid'} ${color}; display: inline-block; width: 18px; vertical-align: middle; margin: 0 4px 0 10px;` }));
			append(item, $('span', undefined, text));
		};
		key('var(--vscode-foreground)', localize('sub.slopeKeyGround', "ground"));
		if (strata.length) {
			key('var(--vscode-descriptionForeground)', localize('sub.slopeKeyStrata', "strata"), true);
		}
		if (water.length) {
			key('var(--vscode-charts-blue)', localize('sub.slopeKeyWater', "water table"), true);
		}
		if (grid.length) {
			key('var(--vscode-charts-red)', localize('sub.slopeKeyCentres', "circle centres searched (darker: lower F)"));
		}
		for (const s of surfaces) {
			key(colors[s.method] ?? 'var(--vscode-charts-red)', localize('sub.slopeKeySurface', "critical surface, {0}", slopeMethodLabel(s.method)));
		}
	}

	/** The 2D FE's mesh shaded by the displacement at the end, its plastic points in red. */
	private slopeFePlot(parent: HTMLElement, fe: NonNullable<ISlopeResult['fe']>): void {
		const mesh = fe.mesh;
		if (!mesh || !mesh.nodes.length) {
			return;
		}
		const xs = mesh.nodes.map(n => n[0]), zs = mesh.nodes.map(n => n[1]);
		const x0 = Math.min(...xs), x1 = Math.max(...xs), z0 = Math.min(...zs), z1 = Math.max(...zs);
		const width = 680, pad = 12;
		const scale = Math.min((width - 2 * pad) / Math.max(x1 - x0, 1), 300 / Math.max(z1 - z0, 1));
		const height = Math.round((z1 - z0) * scale + 2 * pad);
		const X = (x: number) => pad + (x - x0) * scale;
		const Z = (z: number) => height - pad - (z - z0) * scale;
		const magnitude = mesh.displacement.map(d => Math.hypot(d[0], d[1]));
		const top = Math.max(...magnitude, 1e-9);
		const box = append(parent, $('.sub-slope-plot'));
		append(box, $('div.sub-muted', undefined, localize('sub.slopeFePlot', "2D FE: displacement at the end (darker is larger, largest {0} mm) and plastic points (red)", formatNumber(top, 1))));
		const chart = svg(box, 'svg', { width, height, viewBox: `0 0 ${width} ${height}`, role: 'img', 'aria-label': localize('sub.slopeFeAria', "2D FE mesh") });
		mesh.elements.forEach((element, index) => {
			const share = element.reduce((sum, n) => sum + magnitude[n], 0) / element.length / top;
			const points = element.map(n => `${X(mesh.nodes[n][0]).toFixed(1)},${Z(mesh.nodes[n][1]).toFixed(1)}`).join(' ');
			svg(chart, 'polygon', { points, fill: 'var(--vscode-charts-blue)', 'fill-opacity': (0.05 + 0.8 * share).toFixed(2), stroke: 'var(--vscode-editorWidget-border)', 'stroke-width': 0.3 });
			if (mesh.plastic[index]) {
				const cx = element.reduce((sum, n) => sum + mesh.nodes[n][0], 0) / element.length;
				const cz = element.reduce((sum, n) => sum + mesh.nodes[n][1], 0) / element.length;
				svg(chart, 'circle', { cx: X(cx), cy: Z(cz), r: 1.5, fill: 'var(--vscode-charts-red)' });
			}
		});
	}

	private tieSpan(tie: ITieBeam): string {
		const from = this.document?.foundations.find(f => f.id === tie.from);
		const to = this.document?.foundations.find(f => f.id === tie.to);
		const a = from && foundationCenter(from, this.context);
		const b = to && foundationCenter(to, this.context);
		return a && b ? formatNumber(Math.hypot(b[0] - a[0], b[1] - a[1]) / 1000, 2) : '';
	}

	/** The level a tie beam without one is designed at: the higher top of its two foundations [m]. */
	private tieLevelPlaceholder(tie: ITieBeam): string | undefined {
		const tops = [tie.from, tie.to].map(id => this.document?.foundations.find(f => f.id === id)).filter((f): f is IFoundation => !!f)
			.map(f => (typeof f.foundingLevel === 'number' ? f.foundingLevel : defaultFoundingLevel(this.context)) + (typeof f.thickness === 'number' ? f.thickness : 0));
		return tops.length ? formatNumber(Math.max(...tops) / 1000, 3) : undefined;
	}

	private setTieLevel(tie: ITieBeam, value: number | string | undefined): void {
		if (typeof value === 'number') {
			tie.level = value;
		} else {
			delete tie.level;
		}
		this.changed(false);
	}

	// ───────────────────────────── edits ─────────────────────────────

	/** An isolated footing's section (flat, sloped, stepped) and the sizes of its top. */
	private renderFootingSection(panel: HTMLElement, foundation: IFoundation, path: (field: string) => string): void {
		const label = localize('sub.f.section', "Section");
		const current = foundation.section ?? 'flat';
		this.propertyRow(panel, label, this.selectInput(FOOTING_SECTIONS.map(k => ({ value: k, label: footingSectionLabel(k) })), current, value => {
			if (value === 'flat') {
				delete foundation.section;
				delete foundation.edgeThickness;
				delete foundation.topLength;
				delete foundation.topWidth;
			} else {
				foundation.section = value as FootingSection;
				// Start from half the thickness at the edges and a top 75 mm round the column.
				const column = this.context.columns.find(c => foundation.columns?.includes(c.id));
				const thickness = foundation.thickness ?? 600;
				foundation.edgeThickness ??= Math.round(thickness / 2 / 25) * 25;
				foundation.topLength ??= Math.min(foundation.length ?? 1500, (column?.xDim ?? 400) + 150);
				foundation.topWidth ??= Math.min(foundation.width ?? 1500, (column?.yDim ?? 400) + 150);
			}
			this.changed(true);
		}, path('section'), label), undefined, localize('sub.f.sectionTitle', "Sloped: the top slopes from a flat top round the column to the edge thickness. Stepped: an upper step round the column on a lower slab. ACI 318-19 13.2.7.3: every section is checked with its own depth."));
		if (current !== 'flat') {
			this.fieldRow(panel, F.edgeThickness, foundation.edgeThickness, value => this.setField(foundation, 'edgeThickness', value), path('edgeThickness'));
			this.fieldRow(panel, F.topLength, foundation.topLength, value => this.setField(foundation, 'topLength', value), path('topLength'));
			this.fieldRow(panel, F.topWidth, foundation.topWidth, value => this.setField(foundation, 'topWidth', value), path('topWidth'));
		}
	}

	private setField(foundation: IFoundation, key: string, value: number | string | undefined): void {
		if (value === undefined || value === '') {
			delete foundation[key];
		} else {
			foundation[key] = value;
		}
		this.changed(false);
	}

	private renameFoundation(foundation: IFoundation, id: string): void {
		const old = foundation.id;
		foundation.id = id;
		for (const tie of this.document?.tieBeams ?? []) {
			if (tie.from === old) {
				tie.from = id;
			}
			if (tie.to === old) {
				tie.to = id;
			}
		}
		this.changed(false);
	}

	private renamePileType(pile: IPileType, id: string): void {
		const old = pile.id;
		pile.id = id;
		for (const p of this.document?.piles ?? []) {
			if (p.type === old) {
				p.type = id;
			}
		}
		if (this.placeType === old) {
			this.placeType = id;
		}
		this.changed(false);
	}

	/** Changes a foundation's type, giving it what the new type needs (piles, an outline, a path). */
	private setType(foundation: IFoundation, type: FoundationType): void {
		const document = this.document;
		if (!document || foundation.type === type) {
			return;
		}
		const columns = this.context.columns.filter(c => foundation.columns?.includes(c.id));
		const center = foundationCenter(foundation, this.context);
		foundation.type = type;
		if (type === 'pileCap') {
			let pile = document.pileTypes[0];
			if (!pile) {
				pile = newPileType(document, this.context);
				document.pileTypes.push(pile);
			}
			applyPileLayout(document, this.context, foundation, pile, columns.length > 1 ? 6 : 4, this.spacingFactor);
		} else {
			deletePiles(document, new Set(foundation.piles ?? []));
			delete foundation.piles;
		}
		if (type === 'raft') {
			const raft = newRaft(document, this.context, columns.length ? columns : this.context.columns);
			foundation.outline = raft?.outline ?? (center ? [[center[0] - 1000, center[1] - 1000], [center[0] + 1000, center[1] - 1000], [center[0] + 1000, center[1] + 1000], [center[0] - 1000, center[1] + 1000]] : []);
			delete foundation.length;
			delete foundation.width;
			delete foundation.center;
			delete foundation.rotation;
		} else {
			delete foundation.outline;
		}
		if (type === 'strip') {
			foundation.path = columns.length >= 2 ? columns.map(c => [c.x, c.y] as Point) : center ? [[center[0] - 1500, center[1]], [center[0] + 1500, center[1]]] : [];
			foundation.width ??= 1200;
			delete foundation.length;
			delete foundation.center;
		} else {
			delete foundation.path;
		}
		if ((type === 'isolated' || type === 'combined') && !(foundation.length && foundation.width)) {
			Object.assign(foundation, { length: 1500, width: 1500 });
		}
		foundation.thickness ??= 450;
		// The bars of the old type may be too light for the new thickness (a footing turned into a
		// 1 m pile cap): raise each bottom layer to the minimum mesh, and give a raft its top bars.
		const least = minimumMesh(Number(foundation.thickness));
		const area = (mesh: { dia: number; spacing: number } | undefined) => mesh ? Math.PI * mesh.dia * mesh.dia / 4 * 1000 / mesh.spacing : 0;
		const bars = foundation.reinforcement;
		if (bars) {
			for (const layer of type === 'raft' ? MESH_KEYS : ['bottomX', 'bottomY'] as const) {
				if (area(bars[layer]) < area(least) - 1e-6) {
					bars[layer] = { ...least };
				}
			}
		}
		this.changed(true);
	}

	/** Sets the pile type of a cap's piles and fits the cap round them (their spacing stays). */
	private setPileType(foundation: IFoundation, id: string): void {
		const document = this.document;
		if (!document || !id) {
			return;
		}
		setCapPileType(document, foundation, id);
		refitCap(document, foundation);
		this.changed(true);
	}

	// ───────────────────────────── inputs ─────────────────────────────

	private get inputStore(): DisposableStore {
		return this.renderingProperties ? this.propertiesDisposables : this.viewDisposables;
	}

	private get inputMap(): Map<string, HTMLElement> {
		return this.renderingProperties ? this.propertyInputs : this.inputs;
	}

	/** An input for a field: a valid value is stored (and saved after a pause), an invalid one is marked. */
	private textInput(field: IFieldSpec, value: unknown, store: (value: number | string | undefined) => void, key: string, placeholder?: string): HTMLInputElement {
		const numeric = field.kind !== 'text';
		const input = $<HTMLInputElement>(`input.sub-input${numeric ? '.number' : ''}`, { type: 'text', spellcheck: 'false', 'aria-label': field.unit ? `${field.label} (${fieldUnitLabel(field)})` : field.label });
		input.value = formatField(field, value);
		if (placeholder) {
			input.placeholder = fieldPlaceholder(field, placeholder); // C13b: in the display units
		}
		this.inputStore.add(addDisposableListener(input, EventType.INPUT, () => {
			const parsed = parseField(field, input.value);
			this.markInvalid(input, parsed.error);
			if (!parsed.error) {
				store(parsed.value);
			}
		}));
		this.inputStore.add(addDisposableListener(input, EventType.BLUR, () => {
			if (!input.classList.contains('invalid')) {
				this.flush();
			}
		}));
		this.inputMap.set(key, input);
		return input;
	}

	private markInvalid(input: HTMLInputElement, error: string | undefined): void {
		input.classList.toggle('invalid', !!error);
		input.title = error ?? '';
		input.setAttribute('aria-invalid', String(!!error));
	}

	private selectInput(options: readonly { value: string; label: string }[], current: string, store: (value: string) => void, key: string, label: string, allowNone = false): HTMLSelectElement {
		const select = $<HTMLSelectElement>('select.sub-select', { 'aria-label': label });
		const all = [...(allowNone ? [{ value: '', label: '—' }] : []), ...options];
		if (current && !all.some(o => o.value === current)) {
			all.push({ value: current, label: current });
		}
		for (const option of all) {
			const element = append(select, $<HTMLOptionElement>('option', { value: option.value }, option.label));
			element.selected = option.value === current;
		}
		// A narrow column cuts the choice ("Bored (cast i"): its full text on hover (SM-13).
		const titled = () => select.title = select.selectedOptions[0]?.textContent ?? label;
		titled();
		this.inputStore.add(addDisposableListener(select, EventType.CHANGE, () => {
			titled();
			store(select.value);
		}));
		this.inputMap.set(key, select);
		return select;
	}

	/** A concrete; `required` offers no empty choice once one is set. */
	private materialInput(current: string | undefined, store: (value: string | undefined) => void, key: string, required = false): HTMLSelectElement {
		return this.selectInput(this.context.materials.map(m => ({ value: m, label: m })), current ?? '', value => store(value || undefined), key, localize('sub.f.material', "Concrete"), !required || !current);
	}

	/** A tie beam's beam type: required, so the empty choice is there only while none is chosen. */
	private beamTypeInput(tie: ITieBeam, key: string): HTMLSelectElement {
		return this.selectInput(this.context.beamTypes.map(b => ({ value: b.id, label: b.name })), tie.type ?? '', value => {
			if (value) {
				tie.type = value;
				this.changed(true);
			}
		}, key, localize('sub.f.beamType', "Beam type"), !tie.type);
	}

	/** A pile's longitudinal bars, typed as "8Ø16"; a pile without bars gets the bar material and cover first. */
	private pileBarsInput(pile: IPileType, key: string): HTMLInputElement {
		const input = $<HTMLInputElement>('input.sub-input', { type: 'text', spellcheck: 'false', 'aria-label': localize('sub.f.pileBars', "Bars"), placeholder: localize('sub.plain', "plain") });
		input.value = formatPileBars(pile.reinforcement);
		input.title = localize('sub.pileBarsTitle', "Bars round the perimeter, count Ø diameter (e.g. 8Ø16); {0} Part 6 Table 6.3.11 gives the least for a bored pile. Empty: plain concrete.", defaultCodeName());
		this.inputStore.add(addDisposableListener(input, EventType.INPUT, () => {
			const parsed = parsePileBars(input.value);
			this.markInvalid(input, parsed.error);
			if (parsed.error) {
				return;
			}
			if (parsed.value) {
				const bars = pile.reinforcement ??= { ...(this.context.barMaterial ? { material: this.context.barMaterial } : {}), cover: 75 };
				bars.longitudinal = [{ position: 'perimeter', ...parsed.value }];
			} else if (pile.reinforcement) {
				delete pile.reinforcement.longitudinal;
				if (!pile.reinforcement.transverse) {
					delete pile.reinforcement;
				}
			}
			this.changed(false);
		}));
		this.inputStore.add(addDisposableListener(input, EventType.BLUR, () => this.flush()));
		this.inputMap.set(key, input);
		return input;
	}

	/** A pile's ties or spiral, typed as "Ø8@250" or "spiral Ø8@75". */
	private pileTiesInput(pile: IPileType, key: string): HTMLInputElement {
		const input = $<HTMLInputElement>('input.sub-input', { type: 'text', spellcheck: 'false', 'aria-label': localize('sub.f.pileTies', "Ties"), placeholder: localize('sub.none', "none") });
		input.value = formatPileTies(pile.reinforcement);
		input.title = localize('sub.pileTiesTitle', "Ties (Ø diameter @ spacing, e.g. Ø8@250) or a spiral (spiral Ø8@75), in mm");
		this.inputStore.add(addDisposableListener(input, EventType.INPUT, () => {
			const parsed = parsePileTies(input.value);
			this.markInvalid(input, parsed.error);
			if (parsed.error) {
				return;
			}
			if (parsed.value) {
				const bars = pile.reinforcement ??= { ...(this.context.barMaterial ? { material: this.context.barMaterial } : {}), cover: 75 };
				bars.transverse = { ...bars.transverse, ...parsed.value };
			} else if (pile.reinforcement) {
				delete pile.reinforcement.transverse;
			}
			this.changed(false);
		}));
		this.inputStore.add(addDisposableListener(input, EventType.BLUR, () => this.flush()));
		this.inputMap.set(key, input);
		return input;
	}

	/** The columns a foundation carries, typed as a list: "C1, C2". */
	private columnsInput(foundation: IFoundation, key: string): HTMLInputElement {
		const input = $<HTMLInputElement>('input.sub-input', { type: 'text', spellcheck: 'false', 'aria-label': localize('sub.f.columns', "Columns") });
		input.value = (foundation.columns ?? []).join(', ');
		input.title = input.value; // a combined footing's or raft's list is longer than the cell
		if (foundation.type === 'raft' && !foundation.columns?.length) {
			input.placeholder = localize('sub.f.columnsInside', "all inside");
		}
		this.inputStore.add(addDisposableListener(input, EventType.INPUT, () => {
			const ids = parseIdList(input.value);
			if (ids.length) {
				foundation.columns = ids;
			} else {
				delete foundation.columns;
			}
			this.changed(false);
		}));
		this.inputStore.add(addDisposableListener(input, EventType.BLUR, () => this.flush()));
		this.inputMap.set(key, input);
		return input;
	}

	/** Marks the inputs that a check found a problem in (without re-rendering, so typing keeps focus). */
	private renderProblems(): void {
		for (const [key, input] of [...this.inputs, ...this.propertyInputs]) {
			if (input.classList.contains('invalid')) {
				continue;
			}
			const problem = this.problems.find(p => p.path === key);
			input.classList.toggle('warning', !!problem);
			input.title = problem?.message ?? '';
		}
	}

	// ───────────────────────────── results view ─────────────────────────────

	private renderResultsView(document: ISubstructure): void {
		const view = this.viewElement;
		if (!document.foundations.length) {
			return;
		}
		if (this.reportState !== 'ok' || !this.report) {
			const state = append(view, $('.sub-results-state'));
			const computing = this.reportState === 'computing' || this.reportState === 'idle';
			const icon = computing ? ThemeIcon.modify(Codicon.loading, 'spin') : this.reportState === 'error' ? Codicon.warning : Codicon.debugDisconnect;
			append(state, $(`span.sub-results-state-icon${ThemeIcon.asCSSSelector(icon)}`));
			append(state, $('.sub-results-state-title', undefined, computing
				? localize('sub.computing', "Checking the foundations...")
				: this.reportState === 'error' ? localize('sub.reportFailed', "The foundations could not be checked")
					: localize('sub.backendMissing', "Backend not available")));
			if (this.reportState === 'error') {
				// One line and Details, never the raw traceback (N-U1).
				const error = errorSummary(this.reportError ?? '');
				append(state, $('.sub-results-state-text', undefined, error.summary));
				const actions = append(state, $('.sub-results-state-actions'));
				const again = this.viewDisposables.add(new Button(actions, { ...defaultButtonStyles, secondary: error.restart }));
				again.label = localize('sub.checkAgain', "Check Again");
				this.viewDisposables.add(again.onDidClick(() => void this.computeReport()));
				if (error.restart) {
					const restart = this.viewDisposables.add(new Button(actions, defaultButtonStyles));
					restart.label = localize('sub.restartEngine', "Restart Engine");
					restart.element.title = localize('sub.restartEngineHint', "The engine's files changed while it ran (a code pack, an update): restart it, then the foundations are checked again.");
					this.viewDisposables.add(restart.onDidClick(async () => {
						await this.commandService.executeCommand(RESTART_ENGINE_COMMAND);
						void this.computeReport();
					}));
					actions.insertBefore(restart.element, again.element);
				}
				if (error.details) {
					const details = append(state, $<HTMLDetailsElement>('details.sub-results-state-details'));
					append(details, $('summary', undefined, localize('sub.errorDetails', "Details")));
					append(details, $('pre', undefined, error.details));
				}
				return;
			}
			append(state, $('.sub-results-state-text', undefined, this.reportState === 'missing' ? localize('sub.backendMissingText', "The bearing, shear, flexure, pile and raft checks are computed by the SAEngine Python backend from the analysis reactions and the soil report; it is not running in this window. The foundations can still be drawn and edited; the checks appear once the backend is available.") : ''));
			return;
		}
		const report = this.report;
		const header = append(view, $('.sub-view-header'));
		append(header, $('span.sub-view-title', undefined, localize('sub.resultsTitle', "Design checks")));
		append(header, $('span.sub-view-subtitle', undefined, localize('sub.resultsSubtitle', "Computed from the analysis reactions and the soil report; not stored in the file.")));
		const state = this.checkState!;
		const verdict = append(view, $(`p.sub-note.sub-verdict.${state.status === 'pass' ? 'ok' : state.status === 'fail' ? 'error' : 'warning'}`, { role: 'status' }));
		verdict.textContent = checkStateText(state);
		// W4B-6: the excavations, slopes and other checks beside the foundations' count.
		const others = otherChecksText(otherChecks(report));
		if (others) {
			verdict.textContent += ` · ${others}`;
			if (otherChecks(report).failed && state.status !== 'fail') {
				verdict.classList.remove('ok', 'warning');
				verdict.classList.add('error');
			}
		}
		if (state.stale) {
			append(verdict, $('span', undefined, ` · ${this.input?.isDirty()
				? localize('sub.resultsUnsavedShort', "save to check the edits")
				: this.busy.has('report') ? localize('sub.recheckingShort', "checking again…") : ''}`));
		}
		if (state.unsupported.length) {
			append(view, $('p.sub-note.warning', undefined, localize('sub.unsupportedList', "Without a foundation, so not designed: {0}. Add a footing (a strip footing for a wall) under each.", state.unsupported.join(', '))));
		}

		this.renderTiles(view, document, state);
		this.renderResultTable(view, document, report);
		this.renderRetainingWallResults(view, document, report);
		this.renderOtherResults(view, document, report);
		const selected =this.foundation ?? document.foundations.find(f => f.id === report.summary.governing);
		const result = selected && this.resultOf(selected);
		if (selected && result) {
			this.renderFoundationDetail(view, selected, result);
		} else if (selected && this.isStale(selected)) {
			const section = this.resultSection(view, localize('sub.detailTitle', "{0}: all checks", selected.id), `${foundationTypeLabel(selected.type)} · ${foundationSize(selected)}`);
			append(section, $('p.sub-note.warning', undefined, localize('sub.detailStale', "{0} changed since its checks were computed, so they are not shown ({1})", selected.id, this.staleText)));
		}
		this.renderPileCapacities(view, report);
		if (report.notes.length || report.skipped.length) {
			const section = this.resultSection(view, localize('sub.notes', "Notes"));
			for (const skipped of report.skipped) {
				append(section, $('p.sub-note.warning', undefined, localize('sub.skipped', "{0} not checked: {1}.", skipped.id, skipped.reason)));
			}
			for (const note of report.notes) {
				append(section, $('p.sub-note', undefined, note));
			}
		}
		if (report.method.length) {
			const section = this.resultSection(view, localize('sub.method', "Method"));
			for (const line of report.method) {
				append(section, $('p.sub-note', undefined, line));
			}
		}
	}

	private resultSection(view: HTMLElement, title: string, detail?: string): HTMLElement {
		const section = append(view, $('.sub-section.result'));
		const heading = append(section, $('.sub-section-heading'));
		append(heading, $('span.sub-section-title', undefined, title));
		if (detail) {
			append(heading, $('span.sub-section-detail', undefined, detail));
		}
		return section;
	}

	private renderTiles(view: HTMLElement, document: ISubstructure, state: ISubstructureCheckState): void {
		const tiles = append(view, $('.sub-tiles'));
		const tile = (value: string, label: string, band?: string) => {
			const element = append(tiles, $('.sub-tile'));
			append(element, $(`span.sub-tile-value${band ? `.band-${band}` : ''}`, undefined, value));
			append(element, $('span.sub-tile-label', undefined, label));
		};
		tile(localize('sub.tileOf', "{0} of {1}", state.checked, state.total), document.tieBeams.length ? localize('sub.tileCheckedTies', "foundations and tie beams checked") : localize('sub.tileChecked', "foundations checked"), state.checked < state.total ? 'warn' : undefined);
		tile(String(state.failed), localize('sub.tileFailed', "fail"), state.failed ? 'fail' : state.status === 'pass' ? 'ok' : undefined);
		// The largest utilisation and pressure of the results that describe the foundations as they are now.
		const current = document.foundations.map(f => this.resultOf(f)).filter((r): r is IFoundationResult => !!r);
		const designed = [...current, ...document.tieBeams.map(t => this.tieResultOf(t)).filter((r): r is IFoundationResult => !!r)];
		const worst = designed.reduce<IFoundationResult | undefined>((w, f) => f.utilisation !== null && (w?.utilisation ?? -1) < f.utilisation ? f : w, undefined);
		// While a check runs the maxima may describe the foundations before the edit (an overlap
		// with a changed neighbour): shown again once it is done (N-U7).
		if (this.busy.has('report')) {
			tile('…', localize('sub.tileChecking', "checking again"));
			return;
		}
		if (typeof worst?.utilisation === 'number') {
			tile(formatUtilisation(worst.utilisation), localize('sub.tileMaxIn', "largest utilisation, {0}", worst.id), utilisationBand(worst.utilisation));
		}
		const pressure = maxPressure({ foundations: current });
		if (pressure) {
			tile(localize('sub.kpaValue', "{0} kPa", formatNumber(pressure.pressure, 0)), typeof pressure.allowable === 'number'
				? localize('sub.tilePressureQa', "max bearing pressure, {0} (qa {1} kPa)", pressure.id, formatNumber(pressure.allowable, 0))
				: localize('sub.tilePressure', "max bearing pressure, {0}", pressure.id),
				typeof pressure.allowable === 'number' ? utilisationBand(pressure.pressure / pressure.allowable) : undefined);
		}
	}

	private utilisationCell(row: HTMLElement, utilisation: number | null | undefined): void {
		const td = append(row, $('td.number.sub-util-cell'));
		if (typeof utilisation !== 'number') {
			td.textContent = '';
			return;
		}
		const band = utilisationBand(utilisation);
		const bar = append(td, $('span.sub-util-bar'));
		append(bar, $(`span.sub-util-fill.band-${band}`, { style: `width: ${Math.min(100, utilisation * 100).toFixed(0)}%` }));
		append(td, $(`span.sub-util-value.band-${band}`, undefined, formatUtilisation(utilisation)));
	}

	private renderResultTable(view: HTMLElement, document: ISubstructure, report: ISubstructureReport): void {
		const section = this.resultSection(view, localize('sub.byFoundation', "By foundation"), localize('sub.byFoundationDetail', "the governing check of each; click one for all its checks"));
		const table = append(section, $('table.sub-table.sub-result-table.sub-results'));
		this.tableHead(table, [
			{ label: F.id.label, width: 64 }, { label: localize('sub.f.type', "Type"), width: 130 }, { label: localize('sub.f.size', "Size"), width: 150 },
			{ label: localize('sub.governing', "Governing check"), width: 200 }, { label: localize('sub.combination', "Combination"), width: 180 }, { label: localize('sub.f.utilisation', "Utilisation"), numeric: true, width: 120 },
		]);
		const body = append(table, $('tbody'));
		document.foundations.forEach((f, index) => {
			const result = this.resultOf(f);
			const stale = !result && this.isStale(f);
			const row = append(body, $('tr.sub-row', { 'data-index': String(index), tabIndex: 0 }));
			this.foundationRows.set(row, index);
			row.classList.toggle('stale', stale);
			const governing = governingCheck(result);
			append(row, $('td', undefined, f.id));
			append(row, $('td', undefined, foundationTypeLabel(f.type)));
			append(row, $('td', undefined, foundationSize(f)));
			append(row, $('td', undefined, result ? governing?.name ?? '' : stale ? this.staleText : this.notCheckedText(f.id)));
			append(row, $('td.sub-muted-cell', undefined, governing?.combination || '—'));
			if (result?.notChecked?.includes('bearing') && result.ok) {
				// Passing what was checked is not passing: the bearing that sizes it was not (N-U3).
				append(append(row, $('td.number.sub-util-cell')), $('span.sub-util-value.band-warn', undefined, localize('sub.noBearing', "bearing not checked")));
			} else {
				this.utilisationCell(row, result?.utilisation);
			}
			if (result && !result.ok) {
				row.classList.add('failed');
			}
			this.viewDisposables.add(addDisposableListener(row, EventType.CLICK, e => this.selectFoundation(index, e.shiftKey || e.ctrlKey || e.metaKey)));
			this.viewDisposables.add(addDisposableListener(row, EventType.KEY_DOWN, e => {
				if (e.key === 'Enter') {
					this.selectFoundation(index, false);
				}
			}));
		});
		document.tieBeams.forEach((tie, index) => {
			const result = this.tieResultOf(tie);
			const stale = !result && this.isStale(tie, true);
			const row = append(body, $('tr.sub-row.tie', { tabIndex: 0 }));
			row.classList.toggle('stale', stale);
			const governing = governingCheck(result);
			append(row, $('td', undefined, tie.id));
			append(row, $('td', undefined, localize('sub.tieBeam', "Tie beam")));
			append(row, $('td', undefined, localize('sub.tieBetween', "{0} – {1}", tie.from, tie.to)));
			append(row, $('td', undefined, result ? governing?.name ?? '' : stale ? this.staleText : this.notCheckedText(tie.id)));
			append(row, $('td.sub-muted-cell', undefined, governing?.combination || '—'));
			this.utilisationCell(row, result?.utilisation);
			if (result && !result.ok) {
				row.classList.add('failed');
			}
			this.viewDisposables.add(addDisposableListener(row, EventType.CLICK, () => this.selectTieBeam(index)));
		});
		this.markSelectedRows();
	}

	/**
	 * The retaining walls' checks (stability, stem and base, flotation) in Results, not only their
	 * utilisation in Data (walkthrough 3, SM-2: a failing stem shear showed only as a red number).
	 */
	private renderRetainingWallResults(view: HTMLElement, document: ISubstructure, report: ISubstructureReport): void {
		const walls = document.retainingWalls ?? [];
		if (!walls.length) {
			return;
		}
		const results = walls.map(w => report.retainingWalls?.find(r => r.id === w.id));
		const failed = results.filter(r => r && !r.ok).length;
		const section = this.resultSection(view, localize('sub.rwResults', "Retaining walls"), failed
			? localize('sub.rwResultsFail', "{0} of {1} fail", failed, walls.length)
			: localize('sub.rwResultsDetail', "{0} checked of {1}", results.filter(Boolean).length, walls.length));
		walls.forEach((wall, i) => {
			const result = results[i];
			const governing = governingCheck(result);
			const heading = append(section, $(`p.sub-note${result && !result.ok ? '.error' : ''}`));
			heading.textContent = result
				? localize('sub.rwGoverning', "{0} ({1}): {2}, utilisation {3}", wall.id, wall.kind === 'basement' ? localize('sub.rw.basement', "Basement (propped)") : localize('sub.rw.cantilever', "Cantilever"), governing?.name ?? '—', formatUtilisation(result.utilisation ?? 0))
				: this.notCheckedText(wall.id);
			if (result) {
				this.appendCheckTable(section, result.checks, () => '');
				for (const note of result.notes ?? []) {
					append(section, $('p.sub-note', undefined, note));
				}
			}
		});
	}

	/**
	 * W4B-6: every other checked item (excavations with their struts, slopes, ground slabs,
	 * formwork, machine foundations, the building's flotation) with its governing check and all
	 * its checks, so that what governs the substructure is always in Results.
	 */
	private renderOtherResults(view: HTMLElement, document: ISubstructure, report: ISubstructureReport): void {
		const walls = new Set((document.retainingWalls ?? []).map(w => w.id));
		const results = otherResults(report).filter(r => !walls.has(r.id)); // the walls are above
		if (!results.length) {
			return;
		}
		const failed = results.filter(r => !r.ok).length;
		const section = this.resultSection(view, localize('sub.otherResults', "Excavations, slopes and other checks"), failed
			? localize('sub.otherResultsFail', "{0} of {1} fail", failed, results.length)
			: localize('sub.otherResultsDetail', "{0} checked", results.length));
		for (const result of results) {
			const governing = governingCheck(result);
			const actions = result.checks.filter(c => c.action).map(c => c.name);
			const heading = append(section, $(`p.sub-note${!result.ok ? '.error' : actions.length ? '.warning' : ''}`));
			heading.textContent = localize('sub.otherGoverning', "{0} ({1}): {2}, utilisation {3}", result.id, result.type, governing?.name ?? '—', formatUtilisation(result.utilisation ?? 0))
				+ (actions.length ? ` · ${localize('sub.otherActions', "action needed: {0}", actions.join(', '))}` : '');
			this.appendCheckTable(section, result.checks, () => '');
		}
	}

	/** "not checked: <the backend's reason>" for a foundation or tie beam the design skipped. */
	private notCheckedText(id: string): string {
		const reason = this.report?.skipped.find(s => s.id === id)?.reason;
		return reason ? localize('sub.notCheckedWhy', "not checked: {0}", reason) : localize('sub.notChecked', "not checked");
	}

	/** The checks of a foundation, tie beam or retaining wall, the counting ones first by utilisation, each note on its own line. */
	private appendCheckTable(section: HTMLElement, checks: readonly ISubstructureCheck[], suggest: (check: ISubstructureCheck) => string): void {
		// The note (and for a failing check, the suggested fix) on its own full-width line under each
		// check, so that the table fits a 1366 px window instead of running off to the right.
		const table = append(section, $('table.sub-table.sub-result-table.sub-check-table'));
		const columns = [
			{ label: localize('sub.check', "Check"), width: 200 }, { label: localize('sub.demand', "Demand / required"), numeric: true, width: 96 }, { label: localize('sub.capacity', "Capacity / provided"), numeric: true, width: 96 },
			{ label: localize('sub.unit', "Unit"), width: 60 }, { label: localize('sub.f.utilisation', "Utilisation"), numeric: true, width: 120 }, { label: localize('sub.combination', "Combination"), width: 150 },
		];
		this.tableHead(table, columns);
		const body = append(table, $('tbody'));
		const value = (v: number | null) => v === null ? '—' : Math.abs(v) >= 100 ? formatNumber(v, 0) : Math.abs(v) >= 1 || v === 0 ? formatNumber(v, 2) : String(Number(v.toPrecision(3)));
		// The checks that count first, by utilisation; the ones only reported after them.
		for (const check of [...checks].sort((a, b) => Number(a.flag) - Number(b.flag) || (b.utilisation ?? -1) - (a.utilisation ?? -1))) {
			const row = append(body, $(check.flag ? 'tr.flag' : 'tr'));
			append(row, $('td', undefined, check.action ? localize('sub.actionNeeded', "{0} (action needed)", check.name) : check.flag ? localize('sub.flagged', "{0} (reported only)", check.name) : check.name));
			append(row, $('td.number', undefined, value(check.demand)));
			const overlap = check.name === CLEARANCE_CHECK;
			// The clearance between footings passes or fails; its "capacity" 0 mm and a ratio mean little (N-U12).
			append(row, $('td.number', undefined, overlap ? '—' : value(check.capacity)));
			append(row, $('td.sub-muted-cell', undefined, check.unit));
			if (check.action) {
				// W4B-7: an action to take, not a ratio.
				append(append(row, $('td.number.sub-util-cell')), $('span.sub-util-value.band-warn', undefined, localize('sub.actionCell', "action needed")));
			} else if (check.missing) {
				// Re-walk 4 R4B-3: missing input is not checked, not a fail.
				append(append(row, $('td.number.sub-util-cell')), $('span.sub-util-value.band-warn', undefined, localize('sub.inputMissingCell', "input missing")));
			} else if (check.flag && check.utilisation === null) {
				// W4B-8: a value reported without a capacity is not checked (not "1.000 OK").
				append(append(row, $('td.number.sub-util-cell')), $('span.sub-util-value', undefined, localize('sub.notCheckedCell', "not checked")));
			} else if (overlap && !check.ok) {
				append(append(row, $('td.number.sub-util-cell')), $('span.sub-util-value.band-fail', undefined, localize('sub.overlapBy', "overlaps by {0} mm", formatNumber(check.demand ?? 0, 0))));
			} else if (check.capacity === 0 && (check.utilisation ?? 0) >= 99) {
				// Nothing provided (no bars in that layer): a ratio means nothing.
				append(append(row, $('td.number.sub-util-cell')), $('span.sub-util-value.band-fail', undefined, localize('sub.needsBars', "none provided")));
			} else {
				this.utilisationCell(row, check.utilisation);
			}
			append(row, $('td.sub-muted-cell.sub-combination-cell', undefined, check.combination || '—'));
			const suggestion = check.ok || check.flag ? '' : suggest(check);
			if (suggestion || check.note) {
				row.classList.add('has-note');
				const line = append(append(body, $(check.flag ? 'tr.sub-note-row.flag' : 'tr.sub-note-row')), $('td.sub-wrap.sub-note-cell', { colspan: String(columns.length) }));
				if (suggestion) {
					append(line, $('span.sub-suggestion', undefined, localize('sub.suggestedText', "Suggested: {0}. ", suggestion)));
				}
				append(line, $('span', undefined, check.note));
			}
		}
	}

	private renderFoundationDetail(view: HTMLElement, foundation: IFoundation, result: IFoundationResult): void {
		const section = this.resultSection(view, localize('sub.detailTitle', "{0}: all checks", foundation.id), `${foundationTypeLabel(foundation.type)} · ${foundationSize(foundation)}`);
		this.appendCheckTable(section, result.checks, check => this.suggestion(foundation, check));
		for (const note of result.notes ?? []) {
			append(section, $('p.sub-note', undefined, note));
		}
		if (result.piles?.length) {
			this.renderPileLoads(section, result);
		}
		if (result.raft) {
			this.renderRaft(section, foundation, result);
		}
	}

	/** A first step to make a failing check pass. */
	private suggestion(foundation: IFoundation, check: { readonly name: string }): string {
		const name = check.name.toLowerCase();
		const thickness = typeof foundation.thickness === 'number' ? foundation.thickness : undefined;
		if ((name.startsWith('min') || name.includes('flexure') || name.includes('steel') || name.includes('tie (')) && thickness) {
			return localize('sub.suggestBars', "at least {0} each way (As,min of {1} mm); more for the flexure", formatMesh(minimumMesh(thickness)), formatNumber(thickness, 0));
		}
		// Size Footings proposes a raft only from scratch: a raft is made thicker or larger by hand.
		if (foundation.type === 'raft' && (name.includes('punching') || name.includes('shear'))) {
			return localize('sub.suggestRaftThicker', "thicker: raise its Thickness, then Save and Check");
		}
		if (foundation.type === 'raft' && (name.includes('bearing') || name.includes('contact') || name.includes('settlement'))) {
			return localize('sub.suggestRaftLarger', "a larger outline (or piles under it), then Save and Check");
		}
		if (name.includes('bearing') || name.includes('resultant') || name.includes('contact') || name.includes('uplift')) {
			return localize('sub.suggestSize', "larger plan: Size Footings with it selected");
		}
		if (name.includes('punching') || name.includes('shear')) {
			return localize('sub.suggestThicker', "thicker: Size Footings with it selected");
		}
		if (name.includes('pile')) {
			return localize('sub.suggestPiles', "more or larger piles (Layout, Pile type)");
		}
		return '';
	}

	private renderPileLoads(section: HTMLElement, result: IFoundationResult): void {
		append(section, $('.sub-subheading', undefined, localize('sub.pileLoads', "Pile loads")));
		const table = append(section, $('table.sub-table.sub-result-table'));
		const kn = localize('sub.unit.kn', "kN");
		const capacity = result.capacity?.compression;
		this.tableHead(table, [
			{ label: localize('sub.pile', "Pile"), width: 48 }, { label: 'u', unit: M, numeric: true, width: 64 }, { label: 'v', unit: M, numeric: true, width: 64 },
			{ label: localize('sub.serviceMax', "Service max"), unit: kn, numeric: true, width: 96 }, { label: localize('sub.serviceMin', "Service min"), unit: kn, numeric: true, width: 96 },
			{ label: localize('sub.factoredMax', "Factored max"), unit: kn, numeric: true, width: 96 }, { label: localize('sub.allowable', "Allowable"), unit: kn, numeric: true, width: 84 },
			{ label: localize('sub.f.utilisation', "Utilisation"), numeric: true, width: 120 },
		]);
		const body = append(table, $('tbody'));
		const dash = (v: number | undefined, scale = 1, decimals = 0) => typeof v === 'number' ? formatNumber(v / scale, decimals) : '—';
		for (const pile of result.piles ?? []) {
			const row = append(body, $('tr'));
			const allowable = pile.capacity ?? capacity;
			append(row, $('td', undefined, pile.mark ?? String(pile.number)));
			append(row, $('td.number', undefined, dash(pile.u, 1000, 2)));
			append(row, $('td.number', undefined, dash(pile.v, 1000, 2)));
			append(row, $('td.number', undefined, dash(pile.compression, 1, 1)));
			append(row, $('td.number', undefined, dash(pile.least, 1, 1)));
			append(row, $('td.number', undefined, dash(pile.factored, 1, 1)));
			append(row, $('td.number', undefined, dash(allowable)));
			this.utilisationCell(row, pile.utilisation ?? (typeof pile.compression === 'number' && allowable ? pile.compression / allowable : undefined));
		}
		append(section, $('p.sub-note', undefined, localize('sub.pileLoadsNote', "u, v: offsets from the cap's centre in its local axes. Service min below zero: the pile pulls out.")));
	}

	private renderRaft(section: HTMLElement, foundation: IFoundation, result: IFoundationResult): void {
		const raft = result.raft!;
		append(section, $('.sub-subheading', undefined, localize('sub.raftHeading', "Contact pressure and settlement")));
		const facts = append(section, $('dl.sub-basis'));
		const fact = (label: string, text: string | undefined) => {
			if (text) {
				append(facts, $('dt', undefined, label));
				append(facts, $('dd', undefined, text));
			}
		};
		const n = (v: number | undefined, unit: string, decimals = 0) => typeof v === 'number' ? `${formatNumber(v, decimals)} ${unit}` : undefined;
		const kpa = localize('sub.unit.kpa', "kPa");
		const net = result.pressure;
		fact(localize('sub.raftNetPressure', "Max net pressure"), typeof net?.max === 'number'
			? typeof net.allowable === 'number' ? localize('sub.raftPressureQa', "{0} kPa (qa {1} kPa)", formatNumber(net.max, 0), formatNumber(net.allowable, 0)) : n(net.max, kpa)
			: undefined);
		fact(localize('sub.raftGrossPressure', "Max gross contact pressure"), typeof raft.maxPressure === 'number'
			? localize('sub.raftGrossValue', "{0} kPa (with the overburden)", formatNumber(raft.maxPressure, 0))
			: undefined);
		fact(localize('sub.raftMaxSettlement', "Max settlement"), n(raft.maxSettlement, MM, 1));
		fact(localize('sub.raftDifferential', "Differential settlement"), n(raft.differentialSettlement, MM, 1));
		fact(localize('sub.raftDistortion', "Angular distortion"), typeof raft.angularDistortion === 'number' && raft.angularDistortion > 0 ? localize('sub.raftDistortionValue', "1/{0}", formatNumber(1 / raft.angularDistortion, 0)) : undefined);
		fact(localize('sub.combination', "Combination"), raft.combination);
		if (!raft.points.length) {
			return;
		}
		const switcher = append(section, $('.sa-segmented.sub-heat-switch', { role: 'tablist' }));
		for (const [quantity, label] of [['pressure', localize('sub.heatPressureShort', "Contact pressure")], ['settlement', localize('sub.heatSettlementShort', "Settlement")]] as const) {
			const button = append(switcher, $<HTMLButtonElement>('button.sa-segment', { type: 'button', role: 'tab' }, label));
			button.classList.toggle('active', this.raftQuantity === quantity);
			button.setAttribute('aria-selected', String(this.raftQuantity === quantity));
			this.viewDisposables.add(addDisposableListener(button, EventType.CLICK, () => {
				this.raftQuantity = quantity;
				this.renderView();
			}));
		}
		const chart = append(section, $('.sub-heat-chart'));
		const width = Math.min(640, Math.max(320, this.viewElement.clientWidth - 80));
		const outline = foundationOutlines(foundation, this.context).flat();
		const spanX = outline.length ? Math.max(...outline.map(p => p[0])) - Math.min(...outline.map(p => p[0])) : 1;
		const spanY = outline.length ? Math.max(...outline.map(p => p[1])) - Math.min(...outline.map(p => p[1])) : 1;
		const height = Math.round(Math.max(160, Math.min(width * 0.75, (width - 48) * spanY / Math.max(spanX, 1) + 48)));
		const range = renderRaftHeatMap(chart, foundation, raft, this.context, this.raftQuantity, { width, height });
		if (range) {
			const unit = this.raftQuantity === 'pressure' ? localize('sub.unit.kpa', "kPa") : MM;
			const scale = append(chart, $('.sub-heat-scale'));
			append(scale, $('span', undefined, `${formatNumber(range.min, this.raftQuantity === 'pressure' ? 0 : 1)} ${unit}`));
			const ramp = append(scale, $('span.sub-heat-ramp'));
			for (let i = 0; i < HEAT_STEPS; i++) {
				append(ramp, $(`span.sub-heat-${i}`));
			}
			append(scale, $('span', undefined, `${formatNumber(range.max, this.raftQuantity === 'pressure' ? 0 : 1)} ${unit}`));
		}
	}

	private renderPileCapacities(view: HTMLElement, report: ISubstructureReport): void {
		if (!report.pileCapacities.length) {
			return;
		}
		const document = this.document;
		const capacity = document?.design.pileCapacity;
		const method = capacity === 'spt' ? localize('sub.capacitySpt', "SPT relations of the code pack")
			: capacity === 'static' ? localize('sub.capacityStatic', "static method of the code pack")
				: localize('sub.capacitySoil', "per-layer skin friction and end bearing of the soil report");
		const section = this.resultSection(view, localize('sub.pileCapacities', "Pile capacity"), localize('sub.pileCapacitiesDetail', "per pile type and borehole · {0}", method));
		const kn = localize('sub.unit.kn', "kN");
		const table = append(section, $('table.sub-table.sub-result-table'));
		this.tableHead(table, [
			{ label: localize('sub.pileTypeShort', "Pile type"), width: 72 }, { label: localize('sub.borehole', "Borehole"), width: 84 }, { label: localize('sub.skin', "Skin friction"), unit: kn, numeric: true, width: 96 },
			{ label: localize('sub.base', "End bearing"), unit: kn, numeric: true, width: 96 }, { label: localize('sub.ultimate', "Ultimate"), unit: kn, numeric: true, width: 84 },
			{ label: localize('sub.allowableCompression', "Allowable compression"), unit: kn, numeric: true, width: 120 }, { label: localize('sub.allowableUplift', "Allowable uplift"), unit: kn, numeric: true, width: 100 }, { label: localize('sub.note', "Note"), width: 260 },
		]);
		const body = append(table, $('tbody'));
		const dash = (v: number | undefined) => typeof v === 'number' ? formatNumber(v, 0) : '—';
		for (const row of report.pileCapacities) {
			const tr = append(body, $('tr'));
			append(tr, $('td', undefined, row.pileType));
			append(tr, $('td', undefined, row.borehole ?? '—'));
			append(tr, $('td.number', undefined, dash(row.skin)));
			append(tr, $('td.number', undefined, dash(row.base)));
			append(tr, $('td.number', undefined, dash(row.ultimate)));
			append(tr, $('td.number', undefined, dash(row.compression)));
			append(tr, $('td.number', undefined, dash(row.uplift)));
			append(tr, $('td.sub-wrap', undefined, row.note ?? row.method ?? ''));
		}
	}

	// ───────────────────────────── properties panel ─────────────────────────────

	private renderProperties(): void {
		const panel = this.frame?.properties;
		if (!panel) {
			return;
		}
		const document = this.document;
		const active = panel.ownerDocument.activeElement;
		const focused = active && panel.contains(active) && (isHTMLInputElement(active) || active.tagName === 'SELECT') ? active : undefined;
		const selection = this.selectionKey;
		const same = this.propertiesFor?.document === document && this.propertiesFor?.selection === selection;
		if (focused && same) {
			return;
		}
		const focusedKey = focused ? [...this.propertyInputs].find(([, input]) => input === focused)?.[0] : undefined;
		this.propertiesDisposables.clear();
		this.propertyInputs.clear();
		clearNode(panel);
		// C13b: the quantities of the texts drawn below in the display units
		convertTextNodes(panel);
		this.propertiesFor = { document, selection };
		if (!document) {
			// Before the file is open (opening waits on the backend, busy on a big model): loading.
			appendPropertyNote(panel, this.parseError ?? (this.model ? localize('sub.propsNone', "No substructure.") : localize('sub.propsLoading', "Opening the substructure…")));
			return;
		}
		this.renderingProperties = true;
		let paths: string[] = [];
		try {
			const foundation = this.foundation;
			if (this.selectedPiles.size) {
				this.renderPileProperties(panel, document);
				paths = document.piles.flatMap((p, i) => this.selectedPiles.has(p.id) ? [`piles.${i}.`] : []);
			} else if (this.gridSelected) {
				this.renderPileGridProperties(panel, document);
				paths = ['pileGrid.'];
			} else if (foundation) {
				this.renderFoundationProperties(panel, document, foundation);
				paths = [`foundations.${this.selectedFoundations[0]}.`];
			} else if (this.selectedTieBeam !== undefined && document.tieBeams[this.selectedTieBeam]) {
				this.renderTieProperties(panel, document, document.tieBeams[this.selectedTieBeam]);
				paths = [`tieBeams.${this.selectedTieBeam}.`];
			} else if (this.selectedFoundations.length > 1) {
				appendPropertyHeading(panel, localize('sub.manySelected', "{0} foundations", this.selectedFoundations.length));
				const ids = this.selectedFoundations.map(i => document.foundations[i]?.id).filter((id): id is string => !!id);
				append(panel, $('.sub-selected-list', undefined, ids.join(', ')));
				// The next step that fits the selection (N-U11): overlapping footings are combined first.
				const overlapping = ids.some(id => this.report?.foundations.find(r => r.id === id)?.checks.some(c => c.name === CLEARANCE_CHECK && !c.ok));
				appendPropertyNote(panel, overlapping
					? localize('sub.overlapHint', "Some of them overlap: Size Footings with them selected makes one combined footing, or Add Raft replaces them with a raft.")
					: this.selectedFoundations.length === 2
						? localize('sub.tieHint', "Add a tie beam between them with the tie beam button in the toolbar, or Delete removes both.")
						: localize('sub.manyHint', "Size Footings, Add Raft and Delete act on all of them. Select exactly two to tie them."));
			} else if (this.selectedColumns.size) {
				this.renderColumnProperties(panel, document);
			} else {
				if (this.tool === 'pile') {
					this.renderPileToolProperties(panel, document);
				}
				this.renderDesignProperties(panel, document);
				paths = ['pileTypes.', 'tieBeams.', 'foundations.', 'piles.', 'pileGrid.'];
			}
		} finally {
			this.renderingProperties = false;
		}
		const shown = this.problems.filter(p => paths.some(prefix => p.path.startsWith(prefix)));
		if (shown.length) {
			appendPropertyHeading(panel, localize('sub.problems', "Problems ({0})", shown.length));
			for (const problem of shown) {
				appendPropertyNote(panel, problem.message).classList.add(problem.severity);
			}
		}
		this.renderProblems();
		if (focusedKey) {
			this.propertyInputs.get(focusedKey)?.focus();
		}
	}

	private propertyRow(panel: HTMLElement, label: string, control: HTMLElement, unit?: string, title?: string): void {
		const wrapper = $('.sub-prop-control');
		append(wrapper, control);
		if (unit) {
			append(wrapper, $('span.sub-prop-unit', undefined, unit));
		}
		const row = appendPropertyRow(panel, label, wrapper);
		row.classList.add('sub-prop-row');
		if (title) {
			row.title = title;
		}
	}

	private fieldRow(panel: HTMLElement, field: IFieldSpec, value: unknown, store: (value: number | string | undefined) => void, key: string, placeholder?: string): void {
		this.propertyRow(panel, field.label, this.textInput(field, value, store, key, placeholder), fieldUnitLabel(field), field.title);
	}

	private renderFoundationProperties(panel: HTMLElement, document: ISubstructure, foundation: IFoundation): void {
		const index = this.selectedFoundations[0];
		const path = (field: string) => `foundations.${index}.${field}`;
		appendPropertyHeading(panel, localize('sub.foundationHeading', "{0} {1}", foundationTypeLabel(foundation.type), foundation.id));
		this.fieldRow(panel, F.id, foundation.id, value => this.renameFoundation(foundation, String(value ?? '')), path('id'));
		this.propertyRow(panel, localize('sub.f.type', "Type"), this.selectInput(FOUNDATION_TYPES.map(t => ({ value: t, label: foundationTypeLabel(t) })), foundation.type, value => this.setType(foundation, value as FoundationType), path('type'), localize('sub.f.type', "Type")));
		this.propertyRow(panel, localize('sub.f.columns', "Columns"), this.columnsInput(foundation, path('columns')), undefined, localize('sub.f.columnsTitle', "Ids of the building model's columns it carries, separated by commas"));

		appendPropertyHeading(panel, localize('sub.geometry', "Geometry"));
		const rectangular = foundation.type !== 'raft' && foundation.type !== 'strip';
		if (rectangular) {
			const centroid = foundationCenter({ ...foundation, center: undefined }, this.context);
			const center = foundation.center;
			for (const [field, axis] of [[F.x, 0], [F.y, 1]] as const) {
				this.fieldRow(panel, field, center?.[axis], value => {
					if (typeof value === 'number') {
						const next: Point = foundation.center ? [...foundation.center] as Point : centroid ? [...centroid] as Point : [0, 0];
						next[axis] = value;
						foundation.center = next;
					} else {
						delete foundation.center;
					}
					this.changed(false);
				}, path(`center.${axis}`), centroid ? formatNumber(centroid[axis] / 1000, 3) : undefined);
			}
			this.fieldRow(panel, F.rotation, foundation.rotation, value => this.setField(foundation, 'rotation', value), path('rotation'), '0');
			this.fieldRow(panel, F.length, foundation.length, value => this.setField(foundation, 'length', value), path('length'));
		}
		if (foundation.type !== 'raft') {
			this.fieldRow(panel, F.width, foundation.width, value => this.setField(foundation, 'width', value), path('width'));
		}
		this.fieldRow(panel, F.thickness, foundation.thickness, value => this.setField(foundation, 'thickness', value), path('thickness'));
		if (foundation.type === 'isolated') {
			this.renderFootingSection(panel, foundation, path);
		}
		this.fieldRow(panel, F.foundingLevel, foundation.foundingLevel, value => this.setField(foundation, 'foundingLevel', value), path('foundingLevel'), formatNumber(defaultFoundingLevel(this.context) / 1000, 3));
		if (foundation.type === 'isolated' || foundation.type === 'combined' || foundation.type === 'strip') {
			this.fieldRow(panel, F.slopeDistance, foundation.slopeDistance, value => this.setField(foundation, 'slopeDistance', value), path('slopeDistance'), localize('sub.levelGround', "level ground"));
		}
		if (foundation.type === 'raft') {
			this.renderRaftOutline(panel, foundation, path);
		}
		if (foundation.type === 'strip') {
			appendPropertyRow(panel, localize('sub.path', "Path"), localize('sub.outlinePoints', "{0} points", foundation.path?.length ?? 0));
		}

		if (foundation.type === 'pileCap') {
			appendPropertyHeading(panel, localize('sub.pilesHeading', "Piles"));
			const capType = capPileType(foundation, document);
			this.propertyRow(panel, localize('sub.f.pileType', "Pile type"), this.selectInput(document.pileTypes.map(p => ({ value: p.id, label: `${p.id} · ${pileKindLabel(p.kind)} ${formatNumber(p.diameter, 0)} mm` })), capType?.id ?? '', value => this.setPileType(foundation, value), path('pileType'), localize('sub.f.pileType', "Pile type"), true));
			const count = foundation.piles?.length ?? 0;
			const layouts = PILE_LAYOUTS.map(n => ({ value: String(n), label: localize('sub.layoutOptionK', "{0} piles at {1} D under its columns", n, formatNumber(this.spacingFactor, 2)) }));
			const layoutSelect = this.selectInput(layouts, '', value => {
				const pile = capType ?? this.pileType();
				if (!pile || !value) {
					return;
				}
				applyPileLayout(document, this.context, foundation, pile, Number(value), this.spacingFactor);
				this.changed(true);
			}, path('piles'), localize('sub.f.layout', "Layout"), true);
			this.propertyRow(panel, localize('sub.f.relayout', "Lay out again"), layoutSelect, undefined, localize('sub.layoutTitleK', "Replaces its piles by a standard group at k diameters centre to centre (k of the pile tools, at least 2.5: {0} Part 6 Secs 3.10.1.19, 3.10.1.30), centred on its columns, and fits the cap 150 mm beyond the piles", defaultCodeName()));
			appendPropertyRow(panel, localize('sub.f.piles', "Piles"), count ? `${count} · ${(foundation.piles ?? []).join(', ')}` : '0');
			const center = foundation.center;
			const columns = this.context.columns.filter(c => foundation.columns?.includes(c.id));
			if (center && columns.length) {
				const cx = columns.reduce((s, c) => s + c.x, 0) / columns.length;
				const cy = columns.reduce((s, c) => s + c.y, 0) / columns.length;
				appendPropertyRow(panel, localize('sub.f.eccentricity', "Columns off its centre"), localize('sub.eccValue', "{0}, {1} mm", formatNumber(cx - center[0], 0), formatNumber(cy - center[1], 0)));
				appendPropertyNote(panel, localize('sub.eccNote', "The cap is placed over its piles; the design carries the columns' eccentricity (P · e) into the pile loads, rigid cap: P/n ± M x/Σx² both ways."));
			}
		}

		appendPropertyHeading(panel, localize('sub.material', "Material and reinforcement"));
		this.propertyRow(panel, localize('sub.f.material', "Concrete"), this.materialInput(foundation.material, value => this.setField(foundation, 'material', value), path('material')));
		// A new reinforcement starts with the bar material and cover the backend needs.
		const reinforcement = () => foundation.reinforcement ??= { ...(this.context.barMaterial ? { material: this.context.barMaterial } : {}), cover: 75 };
		const bars = this.context.barMaterials ?? [];
		const barMaterial = foundation.reinforcement?.material;
		this.propertyRow(panel, localize('sub.f.barMaterial', "Bars"), this.selectInput(bars.map(m => ({ value: m, label: m })), barMaterial ?? '', value => {
			if (value) {
				reinforcement().material = value;
				this.changed(true);
			}
		}, path('reinforcement.material'), localize('sub.f.barMaterial', "Bars"), !barMaterial), undefined, localize('sub.f.barMaterialTitle', "The rebar material of the bars (03 Materials)"));
		this.fieldRow(panel, F.cover, foundation.reinforcement?.cover, value => {
			if (typeof value === 'number') {
				reinforcement().cover = value;
			} else if (foundation.reinforcement) {
				delete foundation.reinforcement.cover;
			}
			this.changed(false);
		}, path('reinforcement.cover'), '75');
		const meshLabels: Record<MeshKey, string> = {
			bottomX: localize('sub.f.bottomX', "Bottom x"), bottomY: localize('sub.f.bottomY', "Bottom y"),
			topX: localize('sub.f.topX', "Top x"), topY: localize('sub.f.topY', "Top y"),
		};
		for (const key of MESH_KEYS) {
			const input = $<HTMLInputElement>('input.sub-input', { type: 'text', spellcheck: 'false', 'aria-label': meshLabels[key], placeholder: key.startsWith('top') ? localize('sub.none', "none") : '' });
			input.value = formatMesh(foundation.reinforcement?.[key]);
			this.propertiesDisposables.add(addDisposableListener(input, EventType.INPUT, () => {
				const parsed = parseMesh(input.value);
				this.markInvalid(input, parsed.error);
				if (parsed.error) {
					return;
				}
				if (parsed.value) {
					reinforcement()[key] = parsed.value;
				} else if (foundation.reinforcement) {
					delete foundation.reinforcement[key];
				}
				this.changed(false);
			}));
			this.propertiesDisposables.add(addDisposableListener(input, EventType.BLUR, () => this.flush()));
			this.propertyInputs.set(path(`reinforcement.${key}`), input);
			this.propertyRow(panel, meshLabels[key], input, localize('sub.unit.meshUnit', "mm@mm"), localize('sub.meshTitle', "Bar diameter @ spacing in mm, e.g. 12@150"));
		}
		appendPropertyHeading(panel, localize('sub.notesHeading', "Notes"));
		this.fieldRow(panel, F.note, foundation.note, value => this.setField(foundation, 'note', value), path('note'));

		const result = this.resultOf(foundation);
		if (result) {
			appendPropertyHeading(panel, localize('sub.resultsHeading', "Design"));
			if (typeof result.utilisation === 'number') {
				const value = $(`span.sub-util-value.band-${utilisationBand(result.utilisation)}`, undefined, formatUtilisation(result.utilisation));
				appendPropertyRow(panel, localize('sub.f.utilisation', "Utilisation"), value);
			}
			const governing = governingCheck(result);
			if (governing) {
				appendPropertyRow(panel, localize('sub.governing', "Governing check"), governing.name);
			}
			if (typeof result.pressure?.max === 'number') {
				appendPropertyRow(panel, localize('sub.pressure', "Bearing pressure"), typeof result.pressure.allowable === 'number'
					? localize('sub.pressureQa', "{0} kPa (qa {1})", formatNumber(result.pressure.max, 0), formatNumber(result.pressure.allowable, 0))
					: localize('sub.kpaValue', "{0} kPa", formatNumber(result.pressure.max, 0)));
			}
		}
	}

	/**
	 * A rectangular raft's outline as its plan size and centre (edits rewrite the four corners);
	 * another outline as its points, edited in the text.
	 */
	private renderRaftOutline(panel: HTMLElement, foundation: IFoundation, path: (field: string) => string): void {
		const outline = foundation.outline ?? [];
		const xs = [...new Set(outline.map(p => p[0]))];
		const ys = [...new Set(outline.map(p => p[1]))];
		if (outline.length !== 4 || xs.length !== 2 || ys.length !== 2) {
			appendPropertyRow(panel, localize('sub.outline', "Outline"), localize('sub.outlinePoints', "{0} points", outline.length));
			appendPropertyNote(panel, localize('sub.outlineText', "Not a rectangle along the axes: edit its points with Open as Text (… menu)."));
			return;
		}
		const box = { x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys) };
		const write = () => {
			foundation.outline = [[box.x0, box.y0], [box.x1, box.y0], [box.x1, box.y1], [box.x0, box.y1]];
			this.changed(false);
		};
		const lengthX: IFieldSpec = { key: 'outlineX', label: localize('sub.f.raftX', "Length along X"), unit: MM, kind: 'number', min: 1000 };
		const lengthY: IFieldSpec = { key: 'outlineY', label: localize('sub.f.raftY', "Length along Y"), unit: MM, kind: 'number', min: 1000 };
		this.fieldRow(panel, lengthX, box.x1 - box.x0, value => {
			if (typeof value === 'number') {
				const middle = (box.x0 + box.x1) / 2;
				[box.x0, box.x1] = [middle - value / 2, middle + value / 2];
				write();
			}
		}, path('outline.x'));
		this.fieldRow(panel, lengthY, box.y1 - box.y0, value => {
			if (typeof value === 'number') {
				const middle = (box.y0 + box.y1) / 2;
				[box.y0, box.y1] = [middle - value / 2, middle + value / 2];
				write();
			}
		}, path('outline.y'));
		for (const [field, axis] of [[F.x, 0], [F.y, 1]] as const) {
			this.fieldRow(panel, field, axis === 0 ? (box.x0 + box.x1) / 2 : (box.y0 + box.y1) / 2, value => {
				if (typeof value !== 'number') {
					return;
				}
				if (axis === 0) {
					const half = (box.x1 - box.x0) / 2;
					[box.x0, box.x1] = [value - half, value + half];
				} else {
					const half = (box.y1 - box.y0) / 2;
					[box.y0, box.y1] = [value - half, value + half];
				}
				write();
			}, path(`outline.center.${axis}`));
		}
	}

	private renderTieProperties(panel: HTMLElement, document: ISubstructure, tie: ITieBeam): void {
		const index = this.selectedTieBeam!;
		const path = (field: string) => `tieBeams.${index}.${field}`;
		appendPropertyHeading(panel, localize('sub.tieHeading', "Tie beam {0}", tie.id));
		this.fieldRow(panel, F.id, tie.id, value => {
			tie.id = String(value ?? '');
			this.changed(false);
		}, path('id'));
		const options = document.foundations.map(f => ({ value: f.id, label: f.id }));
		for (const end of ['from', 'to'] as const) {
			const label = end === 'from' ? localize('sub.f.from', "From") : localize('sub.f.to', "To");
			this.propertyRow(panel, label, this.selectInput(options, tie[end], value => {
				tie[end] = value;
				this.changed(true);
			}, path(end), label));
		}
		this.propertyRow(panel, localize('sub.f.beamType', "Beam type"), this.beamTypeInput(tie, path('type')));
		this.fieldRow(panel, F.level, tie.level, value => this.setTieLevel(tie, value), path('level'), this.tieLevelPlaceholder(tie));
		const span = this.tieSpan(tie);
		if (span) {
			appendPropertyRow(panel, localize('sub.f.span', "Span"), localize('sub.mValue', "{0} m", span));
		}
	}

	private renderColumnProperties(panel: HTMLElement, document: ISubstructure): void {
		const columns = this.pickedColumns;
		appendPropertyHeading(panel, columns.length === 1 ? localize('sub.columnHeading', "Column {0}", columns[0].id) : localize('sub.columnsHeading', "{0} columns", columns.length));
		if (columns.length === 1) {
			const column = columns[0];
			appendPropertyRow(panel, localize('sub.f.section', "Section"), column.circle ? localize('sub.circleSection', "Ø{0} mm", formatNumber(column.xDim, 0)) : localize('sub.rectSection', "{0} × {1} mm", formatNumber(column.xDim, 0), formatNumber(column.yDim, 0)));
			appendPropertyRow(panel, localize('sub.f.position', "Position"), localize('sub.positionValue', "{0}, {1} m", formatNumber(column.x / 1000, 3), formatNumber(column.y / 1000, 3)));
			const on = document.foundations.find(f => f.columns?.includes(column.id));
			appendPropertyRow(panel, localize('sub.f.foundation', "Foundation"), on?.id ?? localize('sub.noneYet', "none yet"));
		} else {
			append(panel, $('.sub-selected-list', undefined, columns.map(c => c.id).join(', ')));
		}
		appendPropertyNote(panel, columns.length > 1
			? localize('sub.columnsHint', "Add a combined footing, one pile cap or a raft under them with the toolbar buttons.")
			: localize('sub.columnHint', "Add a footing or a pile cap under it with the toolbar buttons; Shift+click more columns for a combined footing."));
		appendPropertyHeading(panel, localize('sub.pileGroupHeading', "Pile group"));
		this.renderPileToolFields(panel, document);
		const place = this.propertiesDisposables.add(new Button(panel, { ...defaultButtonStyles, secondary: true }));
		place.label = columns.length > 1 ? localize('sub.placeGroups', "Place a Group under Each") : localize('sub.placeGroup', "Place Pile Group");
		place.element.classList.add('sub-prop-button');
		this.propertiesDisposables.add(place.onDidClick(() => this.placeGroups()));
		appendPropertyNote(panel, localize('sub.groupNote', "Standard groups of 2 to 6 piles at k · D centre to centre ({0} Part 6: at least 2.5 D and 750 mm), centred under the column and turned with the pile grid, each with its pile cap carrying the column (a column already on a foundation gets the piles only). Make Pile Cap forms a cap over other piles you select; a cap need not be centred on its column.", defaultCodeName()));
	}

	/** The pile tools' settings: the pile type placed, the group's pile count and the spacing factor k. */
	private renderPileToolFields(panel: HTMLElement, document: ISubstructure): void {
		const types = document.pileTypes.map(p => ({ value: p.id, label: `${p.id} · ${pileKindLabel(p.kind)} ${formatNumber(p.diameter, 0)} mm` }));
		this.propertyRow(panel, localize('sub.f.pileType', "Pile type"), this.selectInput(types, this.placeType ?? document.pileTypes[0]?.id ?? '', value => {
			this.placeType = value || undefined;
		}, 'tool.pileType', localize('sub.f.pileType', "Pile type"), !types.length), undefined, localize('sub.toolTypeTitle', "The pile type placed; a 500 mm bored pile type is added when there is none"));
		this.propertyRow(panel, localize('sub.f.groupCount', "Piles in a group"), this.selectInput(PILE_GROUPS.map(n => ({ value: String(n), label: String(n) })), String(this.groupCount), value => {
			this.groupCount = Number(value) || 4;
		}, 'tool.groupCount', localize('sub.f.groupCount', "Piles in a group")));
		this.fieldRow(panel, F.spacingFactor, this.spacingFactor, value => {
			if (typeof value === 'number' && value >= MIN_SPACING_FACTOR) {
				this.spacingFactor = value;
			}
		}, 'tool.spacingFactor', formatNumber(DEFAULT_SPACING_FACTOR, 1));
	}

	private renderPileToolProperties(panel: HTMLElement, document: ISubstructure): void {
		appendPropertyHeading(panel, localize('sub.pileToolHeading', "Placing piles"));
		this.renderPileToolFields(panel, document);
		appendPropertyNote(panel, localize('sub.pileToolNote', "Click a pile grid crossing (or a column, or any point: it snaps to 50 mm) to place a pile; drag a box to place one at every crossing inside it. Select piles (click, Shift+click or drag a box with the select tool), drag them to move, arrow keys nudge 50 mm."));
	}

	/** One pile, or several: mark, type, position, the cap it is under. */
	private renderPileProperties(panel: HTMLElement, document: ISubstructure): void {
		const piles = document.piles.filter(p => this.selectedPiles.has(p.id));
		const caps = pileCaps(document);
		const types = document.pileTypes.map(p => ({ value: p.id, label: `${p.id} · ${pileKindLabel(p.kind)} ${formatNumber(p.diameter, 0)} mm` }));
		if (piles.length === 1) {
			const pile = piles[0];
			const index = document.piles.indexOf(pile);
			const path = (field: string) => `piles.${index}.${field}`;
			appendPropertyHeading(panel, localize('sub.pileHeading', "Pile {0}", pile.id));
			this.fieldRow(panel, { ...F.id, label: localize('sub.f.mark', "Mark") }, pile.id, value => this.renamePile(pile, String(value ?? '')), path('id'));
			this.propertyRow(panel, localize('sub.f.pileType', "Pile type"), this.selectInput(types, pile.type, value => {
				pile.type = value;
				this.changed(true);
			}, path('type'), localize('sub.f.pileType', "Pile type")));
			this.fieldRow(panel, F.pileX, pile.position[0], value => this.setPilePosition(pile, 0, value), path('position.0'));
			this.fieldRow(panel, F.pileY, pile.position[1], value => this.setPilePosition(pile, 1, value), path('position.1'));
			appendPropertyRow(panel, localize('sub.f.cap', "Cap"), caps.get(pile.id) ?? localize('sub.noCap', "none"));
		} else {
			appendPropertyHeading(panel, localize('sub.pilesSelected', "{0} piles", piles.length));
			append(panel, $('.sub-selected-list', undefined, piles.map(p => p.id).join(', ')));
			const kinds = [...new Set(piles.map(p => p.type))];
			this.propertyRow(panel, localize('sub.f.pileType', "Pile type"), this.selectInput(types, kinds.length === 1 ? kinds[0] : '', value => {
				for (const pile of piles) {
					pile.type = value;
				}
				this.changed(true);
			}, 'piles.type', localize('sub.f.pileType', "Pile type"), kinds.length !== 1));
			const capped = [...new Set(piles.map(p => caps.get(p.id)).filter((c): c is string => !!c))];
			appendPropertyRow(panel, localize('sub.f.caps', "Caps"), capped.length ? capped.join(', ') : localize('sub.noCap', "none"));
		}
		if (this.selectedColumns.size) {
			appendPropertyRow(panel, localize('sub.f.columns', "Columns"), [...this.selectedColumns].join(', '));
		}
		appendPropertyNote(panel, piles.some(p => caps.has(p.id))
			? localize('sub.pilesCappedHint', "Drag the piles (or nudge them with the arrow keys) to move them: their cap fits round them again. Delete takes them out of their cap.")
			: localize('sub.pilesFreeHint', "Make Pile Cap forms a cap over them (Shift+click the column it carries, or it takes the free columns inside it). Its centre is the group's: it may be off the column, and the design carries that eccentricity."));
	}

	/** The pile grid: its origin, rotation and the spacings and labels of its lines. */
	private renderPileGridProperties(panel: HTMLElement, document: ISubstructure): void {
		appendPropertyHeading(panel, localize('sub.pileGridHeading', "Pile grid"));
		const grid = document.pileGrid;
		if (!grid) {
			appendPropertyNote(panel, localize('sub.noPileGrid', "No pile grid. Pile Grid in the toolbar adds one over the columns."));
			return;
		}
		const origin = () => grid.origin ??= [0, 0];
		this.fieldRow(panel, F.originX, grid.origin?.[0] ?? 0, value => {
			if (typeof value === 'number') {
				origin()[0] = value;
				this.changed(false);
			}
		}, 'pileGrid.origin.0');
		this.fieldRow(panel, F.originY, grid.origin?.[1] ?? 0, value => {
			if (typeof value === 'number') {
				origin()[1] = value;
				this.changed(false);
			}
		}, 'pileGrid.origin.1');
		this.fieldRow(panel, F.rotation, grid.rotation, value => {
			grid.rotation = typeof value === 'number' ? value : 0;
			this.changed(false);
		}, 'pileGrid.rotation', '0');
		for (const axis of ['x', 'y'] as const) {
			const label = axis === 'x' ? localize('sub.f.xSpacings', "X spacings") : localize('sub.f.ySpacings', "Y spacings");
			const input = $<HTMLInputElement>('input.sub-input', { type: 'text', spellcheck: 'false', 'aria-label': label });
			input.value = formatSpacings(grid[axis]);
			this.propertiesDisposables.add(addDisposableListener(input, EventType.INPUT, () => {
				const parsed = parseSpacings(input.value);
				this.markInvalid(input, parsed.error);
				if (parsed.value) {
					const start = Math.min(0, ...grid[axis].map(l => l.position));
					const labels = grid[axis].map(l => l.label);
					grid[axis] = gridLines(axis, parsed.value, start).map((line, i) => ({ ...line, label: labels[i] ?? line.label }));
					this.changed(false);
				}
			}));
			this.propertiesDisposables.add(addDisposableListener(input, EventType.BLUR, () => this.flush()));
			this.propertyInputs.set(`pileGrid.${axis}`, input);
			this.propertyRow(panel, label, input, MM, localize('sub.spacingsTitle', "The distances between the lines, e.g. 4@1500, 2000 (from the origin along the grid's own axis)"));
			const labels = $<HTMLInputElement>('input.sub-input', { type: 'text', spellcheck: 'false', 'aria-label': localize('sub.f.labels', "Labels") });
			labels.value = grid[axis].map(l => l.label).join(' ');
			this.propertiesDisposables.add(addDisposableListener(labels, EventType.INPUT, () => {
				const names = parseIdList(labels.value);
				grid[axis] = grid[axis].map((line, i) => ({ ...line, label: names[i] ?? line.label }));
				this.changed(false);
			}));
			this.propertiesDisposables.add(addDisposableListener(labels, EventType.BLUR, () => this.flush()));
			this.propertyInputs.set(`pileGrid.${axis}.labels`, labels);
			this.propertyRow(panel, axis === 'x' ? localize('sub.f.xLabels', "X labels") : localize('sub.f.yLabels', "Y labels"), labels);
		}
		appendPropertyRow(panel, localize('sub.f.crossings', "Crossings"), String(grid.x.length * grid.y.length));
		const remove = this.propertiesDisposables.add(new Button(panel, { ...defaultButtonStyles, secondary: true }));
		remove.label = localize('sub.removePileGrid', "Remove Pile Grid");
		remove.element.classList.add('sub-prop-button');
		this.propertiesDisposables.add(remove.onDidClick(() => {
			delete document.pileGrid;
			this.gridSelected = false;
			this.changed(true);
		}));
		appendPropertyNote(panel, localize('sub.pileGridNote', "The piles are set out on their own grid, independent of the building's: Place Piles snaps to its crossings. Removing the grid keeps the piles where they are."));
	}

	private renderDesignProperties(panel: HTMLElement, document: ISubstructure): void {
		appendPropertyHeading(panel, localize('sub.summaryHeading', "Substructure"));
		appendPropertyRow(panel, localize('sub.foundationsHeading', "Foundations"), String(document.foundations.length));
		appendPropertyRow(panel, localize('sub.pileTypes', "Pile types"), String(document.pileTypes.length));
		appendPropertyRow(panel, localize('sub.pilesHeading', "Piles"), String(document.piles.length));
		appendPropertyRow(panel, localize('sub.tieBeams', "Tie beams"), String(document.tieBeams.length));
		const uncovered = uncoveredBases(document, this.context);
		appendPropertyRow(panel, localize('sub.uncovered', "Columns and walls without one"), uncovered.length ? uncovered.join(', ') : localize('sub.noneShort', "none"));

		appendPropertyHeading(panel, localize('sub.designHeading', "Design"));
		const design = document.design;
		this.propertyRow(panel, localize('sub.f.pileCapacity', "Pile capacity"), this.selectInput([
			{ value: 'soilReport', label: localize('sub.capacity.soil', "Soil report (per layer)") },
			{ value: 'static', label: localize('sub.capacity.static', "Static method (code pack)") },
			{ value: 'spt', label: localize('sub.capacity.spt', "SPT relations (code pack)") },
		], design.pileCapacity ?? 'soilReport', value => {
			design.pileCapacity = value as ISubstructure['design']['pileCapacity'];
			this.changed(true);
		}, 'design.pileCapacity', localize('sub.f.pileCapacity', "Pile capacity")), undefined,
			localize('sub.capacityTitle', "Soil report: skin friction and end bearing per layer from 1 Soil Report. Static method: the code pack's α method in clay and β method in sand (drilled shafts by their own values). SPT relations: the code pack's relations from the SPT N values."));
		const fs = () => design.factorOfSafety ??= {};
		// The factors the design actually uses, updated as the fields are typed.
		let refreshUsed = () => { };
		// The pile settings only where there are piles; the bearing factor always.
		const piled = document.pileTypes.length > 0 || document.piles.length > 0 || document.foundations.some(f => f.type === 'pileCap');
		for (const field of piled ? [F.pileCompression, F.pileUplift, F.bearing] : [F.bearing]) {
			this.fieldRow(panel, field, design.factorOfSafety?.[field.key], value => {
				if (typeof value === 'number') {
					fs()[field.key] = value;
				} else if (design.factorOfSafety) {
					delete design.factorOfSafety[field.key];
				}
				this.changed(false);
				refreshUsed();
			}, `design.factorOfSafety.${field.key}`, field === F.bearing ? localize('sub.fromSoil', "soil report") : formatNumber(PILE_FACTOR_OF_SAFETY, 1));
		}
		if (!piled) {
			this.shallowRulesRows(panel, design);
			this.fieldRow(panel, F.raftMeshSize, design.raftMeshSize, value => this.setDesign('raftMeshSize', value), 'design.raftMeshSize', String(RAFT_MESH_SIZE));
			this.fieldRow(panel, F.springs, typeof design.springsFrom === 'number' ? design.springsFrom : undefined, value => this.setDesign('springsFrom', value), 'design.springsFrom', localize('sub.fromSoil', "soil report"));
			this.raftSpringsRow(panel, design);
			appendPropertyNote(panel, localize('sub.designNoteNoPiles', "Empty values use the soil report's bearing factor and subgrade modulus and a 500 mm raft mesh. The pile settings appear once there is a pile cap."));
			return;
		}
		const loadTestLabel = localize('sub.f.loadTest', "Pile load test at the site");
		this.propertyRow(panel, loadTestLabel, this.selectInput([
			{ value: 'no', label: localize('sub.loadTest.no', "No") },
			{ value: 'yes', label: localize('sub.loadTest.yes', "Yes") },
		], design.factorOfSafety?.pileLoadTest === true ? 'yes' : 'no', value => {
			if (value === 'yes') {
				fs().pileLoadTest = true;
			} else if (design.factorOfSafety) {
				delete design.factorOfSafety.pileLoadTest;
			}
			this.changed(true);
		}, 'design.factorOfSafety.pileLoadTest', loadTestLabel), undefined,
			localize('sub.loadTestTitle', "{0} Part 6 Sec 3.10.1.18 (bored piles: Sec 3.10.4.10): the overall factor of safety in compression is at least 3.0 unless the design rests on a load test at the site with good quality control, then at least 2.0.", defaultCodeName()));
		const usedValue = $('span');
		appendPropertyRow(panel, localize('sub.fsUsed', "FS used (compression / uplift)"), usedValue);
		const usedNote = appendPropertyNote(panel, '');
		refreshUsed = () => {
			const used = pileFactorsUsed(design);
			usedValue.textContent = `${formatNumber(used.compression, 1)} / ${formatNumber(used.uplift, 1)}`;
			usedNote.textContent = used.raised === 'loadTest'
				? localize('sub.fsRaisedLoadTest', "Compression FS raised from {0} to {1}: {2} Part 6 Sec 3.10.1.18 asks at least 3.0 unless the design rests on a load test at the site.", formatNumber(used.given, 1), formatNumber(used.compression, 1), defaultCodeName())
				: used.raised === 'spt' ? localize('sub.fsRaisedSpt', "FS raised to {0} with the SPT relations.", formatNumber(used.compression, 1)) : '';
			usedNote.hidden = !used.raised;
		};
		refreshUsed();
		this.pileGroundRows(panel, design);
		this.shallowRulesRows(panel, design);
		this.fieldRow(panel, F.raftMeshSize, design.raftMeshSize, value => this.setDesign('raftMeshSize', value), 'design.raftMeshSize', String(RAFT_MESH_SIZE));
		this.fieldRow(panel, F.springs, typeof design.springsFrom === 'number' ? design.springsFrom : undefined, value => this.setDesign('springsFrom', value), 'design.springsFrom', localize('sub.fromSoil', "soil report"));
		this.raftSpringsRow(panel, design);
		appendPropertyNote(panel, localize('sub.designNote', "Empty values use the defaults: pile factors of safety 2.5 ({0} Part 6 Table 6.3.10a, permanent structure, normal control; in compression raised to 3.0 without a load test at the site), the soil report's bearing factor and subgrade modulus, a 500 mm raft mesh.", defaultCodeName()));
	}

	/** The design choices of the code pack's rules of shallow foundations: the type of structure
	 * (permissible settlements), temporary structures (least depth) and the presumptive soil
	 * without a soil report. */
	private shallowRulesRows(panel: HTMLElement, design: ISubstructureDesign): void {
		const structureLabel = localize('sub.f.structureType', "Type of structure");
		this.propertyRow(panel, structureLabel, this.selectInput([
			{ value: 'rcc', label: localize('sub.structure.rcc', "RCC structure") },
			{ value: 'framed', label: localize('sub.structure.framed', "Multistoried framed building with panel walls") },
			{ value: 'steel', label: localize('sub.structure.steel', "Steel structure") },
			{ value: 'loadBearingWalls', label: localize('sub.structure.walls', "Load bearing walls") },
			{ value: 'silo', label: localize('sub.structure.silo', "Silo") },
			{ value: 'waterTank', label: localize('sub.structure.tank', "Water tank") },
		], design.structureType ?? 'rcc', value => {
			if (value === 'rcc') {
				delete design.structureType;
			} else {
				design.structureType = value;
			}
			this.changed(true);
		}, 'design.structureType', structureLabel), undefined,
			localize('sub.structureTypeTitle', "The row of the code pack's permissible total and differential settlement and angular distortion that the footings and rafts are checked against."));
		if (design.structureType === 'loadBearingWalls') {
			this.fieldRow(panel, F.wallLengthHeight, design.wallLengthHeight, value => this.setDesign('wallLengthHeight', value), 'design.wallLengthHeight', '2');
		}
		const temporaryLabel = localize('sub.f.temporary', "Temporary structure");
		this.propertyRow(panel, temporaryLabel, this.selectInput([
			{ value: 'no', label: localize('sub.temporary.no', "No") },
			{ value: 'yes', label: localize('sub.temporary.yes', "Yes") },
		], design.temporary === true ? 'yes' : 'no', value => {
			if (value === 'yes') {
				design.temporary = true;
			} else {
				delete design.temporary;
			}
			this.changed(false);
		}, 'design.temporary', temporaryLabel), undefined,
			localize('sub.temporaryTitle', "The code pack's least depth of exterior footings of temporary structures applies instead of that of permanent ones."));
		const presumptiveLabel = localize('sub.f.presumptive', "Presumptive soil (no soil report)");
		this.propertyRow(panel, presumptiveLabel, this.selectInput([
			{ value: '', label: localize('sub.presumptive.none', "None") },
			{ value: 'softRock', label: localize('sub.presumptive.softRock', "Soft rock or shale") },
			{ value: 'gravel', label: localize('sub.presumptive.gravel', "Gravel, very dense") },
			{ value: 'sand', label: localize('sub.presumptive.sand', "Sand (not fine), dry") },
			{ value: 'fineSand', label: localize('sub.presumptive.fineSand', "Fine sand, loose and dry") },
			{ value: 'silt', label: localize('sub.presumptive.silt', "Silt, clayey silt, clayey sand") },
			{ value: 'clay', label: localize('sub.presumptive.clay', "Clay, sandy clay (strong thumb)") },
			{ value: 'softClay', label: localize('sub.presumptive.softClay', "Soft clay (modest thumb)") },
			{ value: 'verySoftClay', label: localize('sub.presumptive.verySoftClay', "Very soft clay") },
		], design.presumptiveSoil ?? '', value => this.setDesign('presumptiveSoil', value || undefined), 'design.presumptiveSoil', presumptiveLabel), undefined,
			localize('sub.presumptiveTitle', "Without a soil report and without a qa override: the code pack's presumptive allowable bearing value for lightly loaded structures and preliminary design, reduced where the design water table is near the base."));
	}

	/** Vertical ground movement on the piles: negative skin friction and swelling uplift. */
	private pileGroundRows(panel: HTMLElement, design: ISubstructureDesign): void {
		const label = localize('sub.f.downdrag', "Negative skin friction");
		this.propertyRow(panel, label, this.selectInput([
			{ value: 'yes', label: localize('sub.downdrag.yes', "Check") },
			{ value: 'no', label: localize('sub.downdrag.no', "Do not check") },
		], design.downdrag === false ? 'no' : 'yes', value => {
			if (value === 'no') {
				design.downdrag = false;
			} else {
				delete design.downdrag;
			}
			this.changed(false);
		}, 'design.downdrag', label), undefined,
			localize('sub.downdragTitle', "Downdrag where the soil round the piles settles (fill, organic and soft soil by the code pack): the dragload to the neutral point is part of the design load."));
		if (design.downdrag !== false) {
			this.fieldRow(panel, F.downdragDepth, design.downdragDepth, value => this.setDesign('downdragDepth', value), 'design.downdragDepth', localize('sub.fromSoil', "soil report"));
		}
		this.fieldRow(panel, F.swellingDepth, design.swellingDepth, value => this.setDesign('swellingDepth', value), 'design.swellingDepth', localize('sub.fromSoil', "soil report"));
	}

	private raftSpringsRow(panel: HTMLElement, design: ISubstructureDesign): void {
		const label = localize('sub.f.raftSprings', "Raft springs");
		this.propertyRow(panel, label, this.selectInput([
			{ value: 'noTension', label: localize('sub.raftSprings.noTension', "No tension (iterative)") },
			{ value: 'linear', label: localize('sub.raftSprings.linear', "Linear") },
		], design.raftSprings ?? 'noTension', value => this.setDesign('raftSprings', value === 'noTension' ? undefined : value), 'design.raftSprings', label), undefined,
			localize('sub.raftSpringsTitle', "No tension: where the raft lifts off, the soil carries nothing (solved iteratively, in load steps if one step does not converge). Linear: the springs may pull."));
	}

	private setDesign(key: string, value: number | string | undefined): void {
		const design = this.document?.design;
		if (!design) {
			return;
		}
		if (value === undefined) {
			delete design[key];
		} else {
			design[key] = value;
		}
		this.changed(false);
	}

	// ───────────────────────────── status line ─────────────────────────────

	private renderStatus(): void {
		const frame = this.frame;
		if (!frame) {
			return;
		}
		const document = this.document;
		if (!document) {
			frame.setStatus(this.parseError ? { severity: 'warning', text: this.parseError } : undefined);
			return;
		}
		if (!document.foundations.length) {
			frame.setStatus({ text: this.context.columns.length ? localize('sub.statusEmpty', "No foundations yet · {0} columns on the base level", this.context.columns.length) : localize('sub.statusNoColumns', "No foundations yet.") });
			return;
		}
		const state = this.checkState;
		const parts = [substructureSummary(document, state ? this.report : undefined, state)];
		if (state?.stale && this.input?.isDirty()) {
			parts.push(localize('sub.statusUnsaved', "save to check the edits"));
		} else if (state?.stale && this.busy.has('report')) {
			parts.push(localize('sub.statusRechecking', "checking again…"));
		}
		if (this.reportState === 'missing') {
			parts.push(localize('sub.statusNoBackend', "checks need the backend"));
		} else if (this.reportState === 'error') {
			parts.push(localize('sub.statusFailed', "checks could not be computed"));
		}
		const uncovered = uncoveredBases(document, this.context).length;
		if (uncovered) {
			parts.push(uncovered === 1 ? localize('sub.statusUncoveredOne', "1 column or wall without a foundation") : localize('sub.statusUncovered', "{0} columns or walls without a foundation", uncovered));
		}
		const errors = this.problems.filter(p => p.severity === 'error').length;
		const failed = (state?.failed ?? 0) > 0;
		const incomplete = !!state && state.status !== 'pass';
		const status: IEditorFrameStatus = {
			text: parts.join(' · '),
			severity: errors || failed ? 'error' : this.problems.length || uncovered || incomplete || this.reportState === 'error' ? 'warning' : undefined,
			busy: this.reportState === 'computing' || this.busy.has('report'),
			link: this.problems.length ? {
				label: localize('sub.statusProblems', "{0} problem(s)", this.problems.length),
				run: () => this.revealFirstProblem(),
			} : this.reportState === 'ok' && this.view !== 'results' ? {
				label: localize('sub.statusShowResults', "Results"),
				run: () => this.showView('results'),
			} : undefined,
		};
		frame.setStatus(status);
	}

	private revealFirstProblem(): void {
		const problem = this.problems[0];
		if (!problem) {
			return;
		}
		const match = /^(?<list>foundations|tieBeams|pileTypes|piles|pileGrid)\.(?<index>\d+)?/.exec(problem.path);
		this.clearSelection();
		if (match?.groups?.list === 'piles') {
			const pile = this.document?.piles[Number(match.groups.index)];
			if (pile) {
				this.selectedPiles = new Set([pile.id]);
			}
			this.view = 'plan';
		} else if (match?.groups?.list === 'pileGrid') {
			this.gridSelected = true;
			this.view = 'plan';
		} else if (match?.groups?.list === 'foundations') {
			this.selectedFoundations = [Number(match.groups.index)];
		} else if (match?.groups?.list === 'tieBeams') {
			this.selectedTieBeam = Number(match.groups.index);
		} else {
			this.view = 'data';
		}
		this.frame.setPropertiesVisible(true);
		this.render();
		(this.propertyInputs.get(problem.path) ?? this.inputs.get(problem.path))?.focus();
	}
}

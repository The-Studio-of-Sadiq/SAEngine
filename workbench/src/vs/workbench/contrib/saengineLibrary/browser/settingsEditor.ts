/*---------------------------------------------------------------------------------------------
 *  Copyright (c) SAEngine contributors. All rights reserved.
 *  Licensed under the AGPL-3.0-only license. See LICENSE in the repository root for license information.
 *--------------------------------------------------------------------------------------------*/

import { $, addDisposableListener, append, clearNode, EventType, isHTMLElement } from '../../../../base/browser/dom.js';
import { StandardKeyboardEvent } from '../../../../base/browser/keyboardEvent.js';
import { Button } from '../../../../base/browser/ui/button/button.js';
import { InputBox, MessageType } from '../../../../base/browser/ui/inputbox/inputBox.js';
import { SelectBox } from '../../../../base/browser/ui/selectBox/selectBox.js';
import { Emitter } from '../../../../base/common/event.js';
import { RunOnceScheduler } from '../../../../base/common/async.js';
import { DisposableStore, IReference, MutableDisposable } from '../../../../base/common/lifecycle.js';
import { Codicon } from '../../../../base/common/codicons.js';
import { language as displayLanguage } from '../../../../base/common/platform.js';
import { IJSONSchema } from '../../../../base/common/jsonSchema.js';
import { KeyCode } from '../../../../base/common/keyCodes.js';
import { joinPath } from '../../../../base/common/resources.js';
import { ThemeIcon } from '../../../../base/common/themables.js';
import { IResolvedTextEditorModel, ITextModelService } from '../../../../editor/common/services/resolverService.js';
import { localize } from '../../../../nls.js';
import { CommandsRegistry, ICommandService } from '../../../../platform/commands/common/commands.js';
import { IConfigurationService } from '../../../../platform/configuration/common/configuration.js';
import { IContextViewService } from '../../../../platform/contextview/browser/contextView.js';
import { IDialogService } from '../../../../platform/dialogs/common/dialogs.js';
import { IHoverService } from '../../../../platform/hover/browser/hover.js';
import { IInstantiationService } from '../../../../platform/instantiation/common/instantiation.js';
import { IProgressService } from '../../../../platform/progress/common/progress.js';
import { IStorageService } from '../../../../platform/storage/common/storage.js';
import { ITelemetryService } from '../../../../platform/telemetry/common/telemetry.js';
import { defaultButtonStyles, defaultInputBoxStyles, defaultSelectBoxStyles } from '../../../../platform/theme/browser/defaultStyles.js';
import { IThemeService } from '../../../../platform/theme/common/themeService.js';
import { IEditorOptions } from '../../../../platform/editor/common/editor.js';
import { ISoilSources } from '../../../../platform/saengine/common/femSolver.js';
import { IEditorGroup } from '../../../services/editor/common/editorGroupsService.js';
import { IEditorService } from '../../../services/editor/common/editorService.js';
import { ITextFileService } from '../../../services/textfile/common/textfiles.js';
import { ILocaleService } from '../../../services/localization/common/locale.js';
import { CREEP_SHRINKAGE_COMBINATIONS, DEFAULT_CODE_TABLES, DEFAULT_SETTINGS, REDUCED_LIVE, SETTINGS_SCHEMA, SETTLEMENT_COMBINATIONS, TEMPLATES, THERMAL_COMBINATIONS } from '../../../services/saengineProject/common/projectLibraries.generated.js';
import { convertText, formatQuantity, isConverted, setActiveDisplayUnits } from '../../../services/saengineProject/common/displayUnits.js';
import { IPartSectionPane, sectionOption } from '../../../services/saengineProject/common/partSections.js';
import { IPartCheckItem, ISaenginePartStatusService } from '../../../services/saengineProject/common/partStatus.js';
import { ISaengineProjectService, partById, PROJECT_TYPES, ProjectType } from '../../../services/saengineProject/common/saengineProject.js';
import { appendPropertyRow, EditorFrame } from '../../saengineProject/browser/editorFrame.js';
import { RibbonSelectModel } from '../../saengineRibbon/browser/ribbonControls.js';
import { IReportTemplateInfo, IReportTemplates, REPORT_TEMPLATES_COMMAND_ID } from '../../saengineReport/browser/reportBuild.js';
import './media/codePacks.css';
import { changePackWarning, chosenPackId, CODES_AREA_LOADS_COMMAND, CODES_CHOICES_COMMAND, CODES_COMBINATIONS_COMMAND, CODES_LIST_COMMAND, coverageLabel, DEFAULT_CODE_PACK, ICodePackInfo, ICodePackOption, IPackCombinations, packOptionBlock, packOptions, readCodePacks, readPackAreaLoads, readPackCombinations, readPackLists } from './codePacksModel.js';
import { CODE_OVERRIDES_KEY, codeOverrides, CODES_VALUES_COMMAND, codeValueUnit, filterCodeValues, formatCodeValue, ICodeValueRow, ICodeValues, parseCodeValue, readCodeValues, setCodeOverride } from './codeValuesModel.js';
import { applyHazardValues, HAZARD_OFFERS_COMMAND, hazardOffers, hazardSourceSummary, IHazardOffers, lookUpHazardValues } from './hazardLookup.js';
import { clone, IDocumentFrameActions, IShapeError, isObject, JsonDocumentEditor } from './jsonDocumentEditor.js';
import { LibraryEditorInput } from './libraryEditorInput.js';
import { humanize, JsonObject, JsonValue, SchemaForm, titleCase } from './schemaForm.js';
import { BUILT_IN_PATTERNS, LoadPatternType, patternIdProblem, userPatterns } from '../../../services/saengineProject/common/loadPatterns.js';

const SETTINGS_SCHEMA_ID = 'saengine.projectSettings/1';
/** The fields that choose from a list of the code pack (field path → the list of `saengine.codes.choices`). */
const PACK_LIST_FIELDS: { readonly [path: string]: string } = {
	'site.location': 'locations',
	'site.siteClass': 'siteClasses',
	'seismic.system': 'systems',
	'seismic.systemY': 'systems',
	'areaLoads.use': 'areaUses',
	'wind.exposure': 'exposures',
	// Alpha 9 P4: the code pack's knowledge levels of an existing building.
	'analysis.existingBuilding.knowledgeLevel': 'knowledgeLevels',
};

/** Desktop command telling where the site class and qa come from (`saengine.soil.sources`). */
const SOIL_SOURCES_COMMAND = 'saengine.soil.sources';

/** The schema title of a settings field (`Site`, `siteClassSource`), as the form labels it. */
function fieldTitle(defName: string, key: string): string | undefined {
	return SETTINGS_SCHEMA.$defs?.[defName]?.properties?.[key]?.title;
}

function format(value: number): string {
	return `${Number(value.toFixed(3))}`;
}

/**
 * Whether the code pack's reduced live load factor applies to `settings`: chosen (Analysis model,
 * Reduced live load factor) and every area load within the pack's conditions.
 */
export function reducedLiveApplies(settings: JsonObject): boolean {
	const analysis = isObject(settings.analysis) ? settings.analysis : undefined;
	const rule = REDUCED_LIVE as JsonObject;
	if (analysis?.reducedLiveFactor !== true || !Array.isArray(rule.combinations)) {
		return false;
	}
	const liveMax = typeof rule.liveMax === 'number' ? rule.liveMax : Infinity;
	const excluded = Array.isArray(rule.excludedUses) ? rule.excludedUses : [];
	const loads = Array.isArray(settings.areaLoads) ? settings.areaLoads.filter(isObject) : [];
	return loads.every(a => (typeof a.live !== 'number' || a.live <= liveMax + 1e-9) && !excluded.includes(a.use as JsonValue));
}

/**
 * The drawing revision after `code`, as the drawings' register numbers them
 * (`saengine.drawings.sheets.revisions.next_revision`): 0 -> 1, A -> B, Z -> AA, P1 -> P2,
 * C09 -> C10; "0" for none.
 */
export function nextRevision(code: string): string {
	code = code.trim();
	if (!code) {
		return '0';
	}
	const numbered = /^(.*?)(\d+)$/.exec(code);
	if (numbered) {
		return `${numbered[1]}${String(Number(numbered[2]) + 1).padStart(numbered[2].length, '0')}`;
	}
	if (!/^[A-Za-z]+$/.test(code)) {
		return `${code}.1`;
	}
	const letters = [...code];
	for (let i = letters.length - 1; i >= 0; i--) {
		const c = letters[i];
		if (c === 'z' || c === 'Z') {
			letters[i] = c === 'z' ? 'a' : 'A';
			continue;
		}
		letters[i] = String.fromCharCode(c.charCodeAt(0) + 1);
		return letters.join('');
	}
	return (code[0] === code[0].toLowerCase() ? 'a' : 'A') + letters.join('');
}

/**
 * The code's strength combinations for `settings`: with the temperature case on (Analysis model →
 * Temperature), combination 2 also with ±T right after it; with the reduced live load factor
 * where the code pack permits it.
 */
export function codeCombinations(settings: JsonObject): JsonValue[] {
	const source = reducedLiveApplies(settings) ? (REDUCED_LIVE as JsonObject).combinations : (DEFAULT_SETTINGS as JsonObject).combinations;
	const combinations = clone(source as JsonValue) as JsonValue[];
	const analysis = isObject(settings.analysis) ? settings.analysis : undefined;
	const thermal = analysis && isObject(analysis.thermal) ? analysis.thermal : undefined;
	const settlement = analysis && isObject(analysis.settlement) ? analysis.settlement : undefined;
	const withT = thermal?.enabled === true;
	const withSt = settlement?.enabled === true;
	// Alpha 9 P2: the code pack's combinations with the creep and shrinkage forces case CS.
	const timeDependent = analysis && isObject(analysis.timeDependent) ? analysis.timeDependent : undefined;
	const withCs = timeDependent?.enabled === true && timeDependent.forcesCase === true;
	if (!withT && !withSt && !withCs) {
		return combinations;
	}
	const at = combinations.findIndex(c => isObject(c) && c.name === '1.2D + 1.6L + 0.5Lr');
	const added: JsonValue[] = withT ? clone(THERMAL_COMBINATIONS as JsonValue) as JsonValue[] : [];
	if (withSt) {
		// Settlement is a self-straining effect T (BNBC 2020 Part 6 Sec 2.7): 1.2ST alone, and
		// beside ±T when the temperature case is on too.
		added.push(...clone(SETTLEMENT_COMBINATIONS as JsonValue) as JsonValue[]);
		if (withT) {
			for (const t of THERMAL_COMBINATIONS as readonly JsonObject[]) {
				const name = String(t.name).replace(' + 1.6L', ' + 1.2ST + 1.6L');
				added.push({ ...(clone(t as JsonValue) as JsonObject), name, ST: 1.2 });
			}
		}
	}
	if (withCs) {
		added.push(...clone(CREEP_SHRINKAGE_COMBINATIONS as JsonValue) as JsonValue[]);
	}
	combinations.splice(at < 0 ? combinations.length : at + 1, 0, ...added);
	return combinations;
}

/** One derived code value: what it is, its value, and where it comes from. */
export interface ICodeValue {
	readonly label: string;
	readonly value: string;
	readonly source: string;
	readonly overridden?: boolean;
	/** What the short value stands for ("SD": its description), shown on hover. */
	readonly detail?: string;
	/** The value breaks a rule of the code (a system not permitted in the category). */
	readonly problem?: string;
}

/** Seismic detailing levels, lowest first (BNBC 2020 Part 6 Sec 8.3.2). */
const DETAILING = ['ordinary', 'intermediate', 'special'];

/** The seismic zone of a zone coefficient Z: the zone whose Z is nearest (Table 6.2.14). */
export function zoneOf(z: number): number {
	const zones = Object.entries(DEFAULT_CODE_TABLES.zoneCoefficient);
	return Number(zones.reduce((best, zone) => Math.abs(zone[1] - z) < Math.abs(best[1] - z) ? zone : best)[0]);
}

/** The Seismic Design Category of the site and what it asks of the structural system. */
export interface IDesignCategory {
	readonly sdc: string;
	readonly zone: number;
	readonly siteClass: string;
	/** False when the system is NP (not permitted) in the category (Table 6.2.19). */
	readonly permitted: boolean;
	/** The system's frame detailing and the least the category needs (Sec 8.3.2). */
	readonly detailing: string | null;
	readonly required: string | undefined;
	/** The system's frame detailing is below what the category needs. */
	readonly tooLittleDetailing: boolean;
	/** The permitted system of the same material to switch to (a special moment frame). */
	readonly alternative: string | undefined;
}

/**
 * BNBC 2020 Part 6 Sec 2.5.5.2, Table 6.2.18 (p. 617): the Seismic Design Category from the
 * zone (the location's, or the one nearest an entered Z), the site class the analysis uses and
 * the occupancy category; and Table 6.2.19 (pp. 619-624), Sec 8.3.2 (pp. 1088-1089): whether
 * the structural system is permitted and detailed enough in it. The same rules as
 * `saengine.library.settings.design_category`. Undefined without a zone.
 */
export function designCategory(settings: JsonObject, siteClass: string): IDesignCategory | undefined {
	const object = (key: string) => (isObject(settings[key]) ? settings[key] : {}) as JsonObject;
	const site = object('site');
	const z = typeof site.zoneCoefficient === 'number' ? site.zoneCoefficient : undefined;
	const zone = z !== undefined ? zoneOf(z) : DEFAULT_CODE_TABLES.locations[String(site.location)]?.zone;
	if (zone === undefined) {
		return undefined;
	}
	const table = DEFAULT_CODE_TABLES.designCategories;
	const rows = table.bySiteClass;
	const row = rows[table.aliases[siteClass] ?? siteClass] ?? Object.values(rows)[Object.keys(rows).length - 1];
	const group = table.occupancyGroups[String(object('occupancy').category)] ?? Object.keys(row)[0];
	const sdc = row[group][zone - 1];
	const systemId = String(object('seismic').system);
	const system = DEFAULT_CODE_TABLES.systems[systemId];
	const limit = system?.heightLimits[sdc];
	const permitted = !(limit !== null && limit !== undefined && limit <= 0);
	const required = DEFAULT_CODE_TABLES.requiredDetailing[sdc];
	const detailing = system?.frame ?? null;
	const tooLittleDetailing = !!detailing && !!required && DETAILING.indexOf(detailing) < DETAILING.indexOf(required);
	const alternative = !permitted || tooLittleDetailing ? (systemId.startsWith('steel') ? 'steelSmf' : 'rcSmf') : undefined;
	return { sdc, zone, siteClass, permitted, detailing, required, tooLittleDetailing, alternative: alternative !== systemId ? alternative : undefined };
}

/**
 * The code values the settings imply, from the BNBC 2020 tables (the same tables and rules as
 * `saengine.library.settings.derived`). `soilSiteClass` is the site class the soil report gives
 * (with its label, "SD (N̄ = 12 over 30 m, BH-2)"): the settings use it unless their site class
 * source is Entered.
 */
export function codeValues(settings: JsonObject, soilSiteClass?: { readonly class: string; readonly label: string }): ICodeValue[] {
	const object = (key: string) => (isObject(settings[key]) ? settings[key] : {}) as JsonObject;
	const site = object('site');
	const occupancy = object('occupancy');
	const seismic = object('seismic');
	const wind = object('wind');
	const location = DEFAULT_CODE_TABLES.locations[String(site.location)];
	const category = DEFAULT_CODE_TABLES.categories[String(occupancy.category)];
	const systemId = String(seismic.system);
	const system = DEFAULT_CODE_TABLES.systems[systemId];
	const override = (value: JsonValue | undefined) => typeof value === 'number' ? value : undefined;
	const values: ICodeValue[] = [];
	const push = (label: string, value: number | string | undefined, source: string, extra: { overridden?: boolean; detail?: string; problem?: string } = {}) => {
		values.push({ label, value: value === undefined ? '—' : typeof value === 'number' ? format(value) : value, source, ...extra });
	};
	const z = override(site.zoneCoefficient);
	if (z !== undefined && !location) {
		push(localize('code.zone', "Seismic zone"), zoneOf(z), localize('code.zoneOfZ', "Table 6.2.14: the zone whose Z is nearest the entered {0}", format(z)));
	} else {
		push(localize('code.zone', "Seismic zone"), location ? String(location.zone) : undefined, localize('code.zoneSource', "Seismic zoning map"));
	}
	push(localize('code.z', "Zone coefficient Z"), z ?? (location ? DEFAULT_CODE_TABLES.zoneCoefficient[String(location.zone)] : undefined), localize('code.zSource', "Table 6.2.14"), { overridden: z !== undefined });
	const v = override(site.windSpeed);
	push(localize('code.windSpeed', "Basic wind speed V (m/s)"), v ?? location?.windSpeed, localize('code.windSource', "Table 6.2.8"), { overridden: v !== undefined });
	push(localize('code.seismicImportance', "Seismic importance factor I"), category?.seismicImportance, localize('code.seismicImportanceSource', "Table 6.2.17"));
	push(localize('code.windImportance', "Wind importance factor I"), category?.windImportance, localize('code.windImportanceSource', "Table 6.2.9"));
	const fromSoil = !!soilSiteClass && site.siteClassSource !== 'entered';
	const siteClass = fromSoil ? soilSiteClass!.class : String(site.siteClass);
	// The class itself ("SD"); its description on hover keeps the narrow panel from overflowing.
	push(localize('code.siteClass', "Site class"), siteClass, fromSoil
		? localize('code.siteClassFromSoil', "Table 6.2.13, from 1 Soil Report: {0}", soilSiteClass!.label)
		: localize('code.siteClassSource', "Table 6.2.13"), { detail: DEFAULT_CODE_TABLES.siteClasses[siteClass] });
	const sdc = designCategory(settings, siteClass);
	push(localize('code.sdc', "Seismic Design Category"), sdc?.sdc, sdc
		? localize('code.sdcSource', "Table 6.2.18 (p. 617): zone {0}, site class {1}, occupancy category {2}", sdc.zone, sdc.siteClass, String(occupancy.category))
		: localize('code.sdcNone', "Table 6.2.18: needs the zone (a location, or Z)"));
	const row = system?.row ? localize('code.systemRow', "Table 6.2.19 row {0}", system.row) : localize('code.systemSource', "Table 6.2.19");
	for (const [key, label] of [['r', localize('code.r', "Response reduction factor R")], ['omega', localize('code.omega', "Overstrength factor Ω0")], ['cd', localize('code.cd', "Deflection amplification Cd")]] as const) {
		const own = override(seismic[key]);
		push(label, own ?? system?.[key], row, { overridden: own !== undefined });
	}
	// One system gives R, Ω0, Cd and the members' seismic detailing.
	const problem = sdc && !sdc.permitted
		? localize('code.systemNotPermitted', "{0} is not permitted in Seismic Design Category {1} ({2}). Category {1} needs {3} seismic detailing (Sec 8.3.2).", system?.name ?? systemId, sdc.sdc, row, sdc.required ?? '')
		: sdc?.tooLittleDetailing
			? localize('code.systemDetailing', "{0} has {1} detailing; Seismic Design Category {2} needs {3} detailing (Sec 8.3.2).", system?.name ?? systemId, sdc.detailing ?? '', sdc.sdc, sdc.required ?? '')
			: undefined;
	push(localize('code.detailing', "Seismic detailing"), system ? (system.frame ?? localize('code.detailingWalls', "per the system")) : undefined,
		localize('code.detailingSource', "Sec 8.3.2 (pp. 1088-1089), from the structural system {0}", system?.name ?? systemId), { problem });
	push(localize('code.exposure', "Wind exposure"), String(wind.exposure), localize('code.exposureSource', "6.2.9.3"), { detail: DEFAULT_CODE_TABLES.exposures[String(wind.exposure)] });
	const kd = override(wind.directionality);
	push(localize('code.kd', "Directionality factor Kd"), kd ?? DEFAULT_CODE_TABLES.wind.directionality, localize('code.kdSource', "Table 6.2.12"), { overridden: kd !== undefined });
	const kzt = override(wind.topographic);
	push(localize('code.kzt', "Topographic factor Kzt"), kzt ?? DEFAULT_CODE_TABLES.wind.topographic, localize('code.kztSource', "Sec 2.4.7, flat terrain"), { overridden: kzt !== undefined });
	const gust = override(wind.gust);
	push(localize('code.gust', "Gust effect factor G"), gust ?? DEFAULT_CODE_TABLES.wind.gust, localize('code.gustSource', "Sec 2.4.8.1, rigid building; a flexible building (natural frequency below 1 Hz) needs Gf of Sec 2.4.8.2 entered in Wind"), { overridden: gust !== undefined });
	return values;
}

/** The floors' area use (Table 6.2.3) for each building use, offered when the building use changes. */
const FLOOR_USE: { readonly [use: string]: string } = {
	residential: 'residential',
	office: 'office',
	educational: 'classroom',
	healthcare: 'hospitalWard',
	assembly: 'assemblyMovable',
	retail: 'retailUpper',
	industrial: 'storageLight',
	storage: 'storageLight',
	parking: 'parking',
};

/** The Code Values panel starts closed below this editor width, so the forms keep their tables. */
const NARROW_WIDTH = 1500;

/** A section of the settings: one page of the form, listed on the left. */
export interface ISettingsSection {
	readonly id: string;
	readonly title: string;
	/** The top-level settings the section edits, in schema order. */
	readonly keys: readonly string[];
}

/** Settings shown in another setting's section: the floor and roof loads pick an area load. */
const SECTION_OF: { readonly [key: string]: string } = {
	floorLoad: 'areaLoads',
	roofLoad: 'areaLoads',
};

/** The Code Values page lists at most this many values of a table at once (the filter finds the rest). */
const MAX_CODE_VALUE_ROWS = 300;

/** A pattern type's readable label, as the schema's enum descriptions write them. */
const PATTERN_TYPE_LABELS: { readonly [type in LoadPatternType]: string } = {
	Dead: localize('settings.patternType.dead', "Dead"),
	SuperDead: localize('settings.patternType.superDead', "Superimposed dead"),
	Live: localize('settings.patternType.live', "Live"),
	RoofLive: localize('settings.patternType.roofLive', "Roof live"),
	Wind: localize('settings.patternType.wind', "Wind"),
	Seismic: localize('settings.patternType.seismic', "Seismic"),
	Other: localize('settings.patternType.other', "Other"),
};

/** Settings edited in the toolbar rather than in a section: the design code (code pack). */
const TOOLBAR_KEYS: ReadonlySet<string> = new Set(['codePack']);

/**
 * The sections of the settings form: one per top-level setting of the schema (an object, a
 * list), in schema order; plain values join the section named in {@link SECTION_OF}. Deprecated
 * settings (the old `codes`, replaced by the code pack) have none.
 */
export function settingsSections(schema: IJSONSchema): ISettingsSection[] {
	const sections: { id: string; title: string; keys: string[] }[] = [];
	for (const [key, property] of Object.entries(schema.properties ?? {})) {
		if (property.const !== undefined || property.deprecated || TOOLBAR_KEYS.has(key)) {
			continue;
		}
		const owner = SECTION_OF[key];
		if (owner) {
			sections.find(s => s.id === owner)?.keys.push(key);
			continue;
		}
		const ref = property.$ref?.startsWith('#/$defs/') ? schema.$defs?.[property.$ref.slice('#/$defs/'.length)] : undefined;
		sections.push({ id: key, title: titleCase(property.title ?? ref?.title ?? humanize(key)), keys: [key] });
		if (key === 'drawings') {
			// How the bars are detailed is an engineering choice, not part of the title block.
			sections.push({ id: DETAILING_SECTION, title: localize('settings.detailingSection', "Detailing"), keys: [key] });
		}
	}
	return sections;
}

/** The section of the drawings' detailing choices (development length, bar cut-off). */
const DETAILING_SECTION = 'detailing';
const DETAILING_FIELDS: ReadonlySet<string> = new Set(['developmentLength', 'curtail']);

/** The title block fields of Drawings whose home is Project: [drawings field, project field]. */
const PROJECT_FIELDS: readonly (readonly [string, string])[] = [['projectNumber', 'number'], ['engineer', 'engineer']];

const SECTIONS = settingsSections(SETTINGS_SCHEMA);

/**
 * The project settings (`02 Project Settings/project-settings.json`): codes, occupancy, site and
 * loads. Part 2 is upstream of the floor plan, the building model and the analysis, which read
 * these settings.
 *
 * In the shared editor frame: the project type in the toolbar, the sections listed on the left,
 * the selected section's form in the middle, and the code values the settings imply (BNBC
 * tables, refreshed as fields are typed) in the properties panel.
 */
export class SettingsEditor extends JsonDocumentEditor implements IPartSectionPane {

	static readonly ID = LibraryEditorInput.SETTINGS_EDITOR_ID;

	private nav!: HTMLElement;
	private page!: HTMLElement;
	private typeControl: RibbonSelectModel | undefined;
	/** The design code (code pack) the project uses, in the ribbon after the project type. */
	private packControl: RibbonSelectModel | undefined;
	/** The packs installed (from `saengine.codes.list`); undefined until the backend answers. */
	private packs: ICodePackInfo[] | undefined;
	private packChoices: ICodePackOption[] = [];
	private packsVersion = 0;
	/** The chosen pack's entries of the lists (towns, area uses, systems, site classes) from `saengine.codes.choices`; undefined: the schema's (the default pack's). */
	/** The report templates the project can print (built-in and its own), for Design report → Template. */
	private reportTemplates: readonly IReportTemplateInfo[] | undefined;
	private packLists: { readonly packId: string; readonly lists: { readonly [list: string]: readonly { readonly id: string; readonly label: string }[] } } | undefined;
	private packListsVersion = 0;
	/** The pack whose lists were last asked for (asked once per pack and input). */
	private packListsFor: string | undefined;
	private sectionId = SECTIONS[0]?.id;
	private readonly _onDidChangePartSection = this._register(new Emitter<void>());
	readonly onDidChangePartSection = this._onDidChangePartSection.event;
	private problemBox: HTMLElement | undefined;
	private readonly form: SchemaForm;
	/** The Code Values panel was closed for a narrow editor (and opens again when it is wide). */
	private autoCollapsed = false;

	/** The Code Values page: the backend's answer for the settings as they are (`saengine.codes.values`), the table and the filter shown. */
	private codeValues: ICodeValues | undefined;
	private codeValuesFor: string | undefined;
	private codeValuesVersion = 0;
	private codeValuesTable: string | undefined;
	private codeValuesFilter = '';
	/** The override typed last, until the backend has checked it (SL-3). */
	private pendingOverride: { readonly path: string; readonly value: JsonValue; readonly label: string; readonly unit?: string } | undefined;
	/** Why a value typed on the Code Values page was not kept (SL-2, SL-3). */
	private codeValuesNotice: string | undefined;
	/** Text typed in a code value field that was not kept (R1-12: it vanished when the page was drawn again). */
	private codeValuesDraft: { readonly path: string; readonly text: string } | undefined;
	private readonly codeValueRows = this._register(new DisposableStore());

	private readonly navDisposables = this._register(new DisposableStore());
	private readonly pageDisposables = this._register(new DisposableStore());
	private readonly valuesDisposables = this._register(new DisposableStore());

	/** The soil report (unsaved edits included): where the site class and qa come from. */
	private readonly soilReference = this._register(new MutableDisposable<IReference<IResolvedTextEditorModel>>());
	private readonly soilListener = this._register(new MutableDisposable());
	private readonly sourcesScheduler = this._register(new RunOnceScheduler(() => void this.refreshSources(), 400));
	private sources: ISoilSources | undefined;
	private sourcesVersion = 0;
	/** The read-only rows of the Site and Foundation sections telling where the values come from. */
	private siteSourceCell: HTMLElement | undefined;
	private bearingSourceCell: HTMLElement | undefined;
	/** The Seismic section's read-only design category row (see renderSeismicSummary). */
	private seismicCell: HTMLElement | undefined;
	/** Issue #301: the ids of the project's load patterns as last rendered (to follow a renamed id). */
	private patternIdsShown: string[] = [];
	/** Issue #301: member loads (05 Floor Plan/loads.json) per load case, read when Load Patterns shows. */
	private memberLoadCases = new Map<string, number>();
	private readonly seismicDisposables = this._register(new DisposableStore());

	constructor(
		group: IEditorGroup,
		@ITelemetryService telemetryService: ITelemetryService,
		@IThemeService themeService: IThemeService,
		@IStorageService storageService: IStorageService,
		@IInstantiationService private readonly instantiationService: IInstantiationService,
		@ICommandService private readonly commands: ICommandService,
		@IEditorService editorService: IEditorService,
		@ITextModelService private readonly textModels: ITextModelService,
		@ISaengineProjectService private readonly project: ISaengineProjectService,
		@IDialogService private readonly dialogService: IDialogService,
		@IContextViewService private readonly contextViewService: IContextViewService,
		@IHoverService private readonly hoverService: IHoverService,
		@IConfigurationService private readonly configurationService: IConfigurationService,
		@ITextFileService private readonly textFiles: ITextFileService,
		@ISaenginePartStatusService private readonly partStatus: ISaenginePartStatusService,
		@ILocaleService private readonly localeService: ILocaleService,
		@IProgressService private readonly progressService: IProgressService,
	) {
		super(SettingsEditor.ID, group, telemetryService, themeService, storageService, commands, editorService, textModels, project);
		this.trackDeveloperMode(configurationService);
		this.form = instantiationService.createInstance(SchemaForm, {
			root: SETTINGS_SCHEMA,
			template: defName => clone((TEMPLATES[defName] ?? {}) as JsonObject),
			references: path => this.references(path),
			validate: (path, value) => this.validate(path, value),
			changed: (path, structural) => this.onChanged(path, structural),
			mode: path => this.fieldMode(path),
			newItem: (path, list) => this.newItem(path, list),
			placeholder: path => this.placeholder(path),
			note: path => this.note(path),
			referenceLabel: (path, id) => this.referenceLabel(path, id),
			editing: active => this.fieldEditing(active),
			confirmRemove: (path, index, entry) => this.confirmRemove(path, index, entry),
		});
		this._register({ dispose: () => this.form.dispose() });
		// Unsaved settings show a Save link in the status line.
		this._register(this.textFiles.files.onDidChangeDirty(model => {
			if (this.resource && model.resource.toString() === this.resource.toString()) {
				this.renderStatus();
			}
		}));
		// The backend's commands are registered by the desktop contributions, possibly after this editor.
		this._register(CommandsRegistry.onDidRegisterCommand(id => {
			if (id === SOIL_SOURCES_COMMAND) {
				this.sourcesScheduler.schedule(0);
			}
			if (id === CODES_LIST_COMMAND) {
				void this.refreshPacks();
			}
			if (id === HAZARD_OFFERS_COMMAND) {
				this.hazardOffersFor = undefined; // C22: ask again now that the backend answers
				void this.refreshHazardOffers();
			}
			if (id === REPORT_TEMPLATES_COMMAND_ID) {
				void this.refreshReportTemplates();
			}
			if (id === CODES_CHOICES_COMMAND) {
				void this.refreshPackLists();
			}
			if (id === CODES_VALUES_COMMAND && this.section?.id === CODE_OVERRIDES_KEY) {
				this.renderPage();
			}
		}));
	}

	// ───────────────────────────── values from the soil report ─────────────────────────────

	/** Integration glue: packs made or installed on the Code Packs page meanwhile are offered when the settings are shown again. */
	protected override setEditorVisible(visible: boolean): void {
		super.setEditorVisible(visible);
		if (visible && this.input) {
			void this.refreshPacks();
		}
	}

	/** The section shown, for the sidebar's entries under Project Settings. */
	get partSection(): string | undefined {
		return this.sectionId;
	}

	/** `section` (from the sidebar) shows that section. */
	protected override applyOptions(options: IEditorOptions | undefined): void {
		const section = sectionOption(options);
		if (section && SECTIONS.some(s => s.id === section)) {
			this.selectSection(section);
		}
	}

	/** Old files' deprecated `codes` (the design code is the code pack) is dropped when they are saved. */
	protected override commit(): void {
		if (this.document) {
			delete this.document.codes;
		}
		super.commit();
	}

	protected override onWillLoadInput(): void {
		this.sources = undefined;
		this.packLists = undefined; // another project may have other packs
		this.packListsFor = undefined;
		this.codeValues = undefined;
		this.codeValuesFor = undefined;
		this.reportTemplates = undefined;
		void this.trackSoil();
		void this.refreshPacks();
		void this.refreshReportTemplates();
	}

	// ───────────────────────────── the design code (code pack) ─────────────────────────────

	/** Asks the backend which code packs are installed (built-in, the user's, the project's). */
	/** The report templates for Design report → Template (built-in and the project's own). */
	private async refreshReportTemplates(): Promise<void> {
		const root = this.project.project?.root;
		if (!root || !CommandsRegistry.getCommand(REPORT_TEMPLATES_COMMAND_ID)) {
			return; // without the backend the field stays a text box
		}
		try {
			const listed = await this.commands.executeCommand<IReportTemplates>(REPORT_TEMPLATES_COMMAND_ID, { projectRoot: root.fsPath });
			this.reportTemplates = listed?.templates ?? undefined;
		} catch {
			this.reportTemplates = undefined;
		}
		if (this.reportTemplates?.length && this.document && this.section?.keys.includes('report')) {
			this.render();
		}
	}

	private async refreshPacks(): Promise<void> {
		if (!CommandsRegistry.getCommand(CODES_LIST_COMMAND)) {
			return; // until the backend offers code packs, the built-in default pack alone is shown
		}
		const version = ++this.packsVersion;
		let packs: ICodePackInfo[] | undefined;
		try {
			packs = readCodePacks(await this.commands.executeCommand<unknown>(CODES_LIST_COMMAND, { root: this.project.project?.root.fsPath }));
		} catch {
			packs = undefined;
		}
		if (version === this.packsVersion) {
			this.packs = packs;
			this.renderCodePack();
			this.renderValues();
			this.renderStatus();
		}
		void this.refreshPackLists();
	}

	/** Asks the backend for the chosen pack's entries of the towns, area uses, structural systems and site classes lists; without an answer the lists are the schema's (the default pack's). */
	private async refreshPackLists(): Promise<void> {
		if (!CommandsRegistry.getCommand(CODES_CHOICES_COMMAND) || !this.document) {
			return;
		}
		const packId = chosenPackId(this.document);
		if (this.packListsFor === packId) {
			return;
		}
		this.packListsFor = packId;
		const version = ++this.packListsVersion;
		let lists: { [list: string]: { id: string; label: string }[] } | undefined;
		try {
			lists = readPackLists(await this.commands.executeCommand<unknown>(CODES_CHOICES_COMMAND, { id: packId, root: this.project.project?.root.fsPath }));
		} catch {
			lists = undefined;
		}
		if (version === this.packListsVersion && this.document && chosenPackId(this.document) === packId) {
			this.packLists = lists ? { packId, lists } : undefined;
			this.renderPage();
		}
	}

	/** The chosen pack as installed here (undefined when the settings name one not installed). */
	private get chosenPack(): ICodePackInfo | undefined {
		const id = chosenPackId(this.document);
		const scopes = ['project', 'user', 'builtin'];
		return [...(this.packs ?? [])].sort((a, b) => scopes.indexOf(a.scope) - scopes.indexOf(b.scope)).find(p => p.id === id);
	}

	/** The governing code's name ("BNBC 2020"), for the help, the status and the values panel. */
	private get codeName(): string {
		const id = chosenPackId(this.document);
		return id === DEFAULT_CODE_PACK ? (this.chosenPack?.name ?? DEFAULT_CODE_TABLES.edition) : (this.chosenPack?.name ?? id);
	}

	private createCodePack(frame: EditorFrame): void {
		const control = this.packControl = this._register(new RibbonSelectModel({
			id: 'saengine.settings.codePack',
			label: localize('settings.designCode', "Design code"),
			ariaLabel: localize('settings.designCode', "Design code"),
			width: 'wide',
		}));
		this._register(frame.addViewControl(control));
		this._register(control.onDidSelect(({ id }) => {
			if (id === '__extra_browse__') {
				this.renderCodePack();
				void this.commands.executeCommand('saengine.packages.show', { tab: 'browse', kind: 'designCode' });
				return;
			}
			if (id === '__extra_installed__') {
				this.renderCodePack();
				void this.commands.executeCommand('saengine.packages.show', { tab: 'installed', kind: 'designCode' });
				return;
			}
			if (id === '__extra_install__') {
				this.renderCodePack();
				void this.commands.executeCommand('saengine.codePacks.install');
				return;
			}
			const option = this.packChoices.find(o => o.id === id);
			if (option) {
				void this.changeCodePack(option);
			}
		}));
	}

	/** The selector follows the settings' `codePack` and the packs installed. */
	private renderCodePack(): void {
		const control = this.packControl;
		if (!control) {
			return;
		}
		control.setVisible(!!this.document);
		const chosen = chosenPackId(this.document);
		this.packChoices = packOptions(this.packs ?? [], chosen);
		const selected = this.packChoices.find(o => o.id === chosen) ?? this.packChoices[0];
		// A pack with errors cannot be loaded by analysis or design, so it cannot be chosen.
		control.setItems([
			...this.packChoices.map(o => ({ id: o.id, label: o.label, description: o.description, disabled: o.unusable && o.id !== chosen })),
			{ id: '__extra_browse__', label: localize('settings.getMorePacks', "Get More Design Codes..."), description: localize('settings.getMorePacksDescription', "Browses the design codes published for SAEngine (Packages page).") },
			{ id: '__extra_installed__', label: localize('settings.managePacks', "Manage Packages..."), description: localize('settings.managePacksDescription', "Lists the design codes installed and makes new ones (Packages page).") },
			{ id: '__extra_install__', label: localize('settings.installPack', "Install from File..."), description: localize('settings.installPackDescription', "Installs a design code from a folder or .zip.") },
		], selected?.id);
		control.setTooltip(this.packs === undefined
			? localize('settings.designCodeStandIn', "{0}. Other code packs become available when SAEngine offers them (Manage Packages... in this list).", selected?.label ?? DEFAULT_CODE_TABLES.edition)
			: selected?.description || selected?.label || '');
	}

	/** Switches the project to another pack after warning that the design results change. */
	private async changeCodePack(option: ICodePackOption | undefined): Promise<void> {
		const document = this.document;
		const from = chosenPackId(document);
		if (!document || !option || option.id === from) {
			return;
		}
		const block = packOptionBlock(option);
		if (block) {
			await this.dialogService.error(block.message, block.detail);
			this.renderCodePack();
			return;
		}
		const fromLabel = this.packChoices.find(o => o.id === from)?.label ?? from;
		const { confirmed } = await this.dialogService.confirm({ type: 'warning', ...changePackWarning(fromLabel, option), primaryButton: localize('settings.changeCodeButton', "&&Change Design Code") });
		if (confirmed && this.document === document) {
			document.codePack = option.id;
			this.changed(true);
			void this.refreshPackLists();
			await this.offerPackCombinations(document, fromLabel);
			await this.offerPackAreaLoads(document, fromLabel);
		} else {
			this.renderCodePack();
		}
	}

	/** Follows the soil report (Part 1), whose boreholes give the site class and qa. */
	private async trackSoil(): Promise<void> {
		this.soilListener.clear();
		this.soilReference.clear();
		const root = this.project.project?.root;
		const part = partById('soil');
		if (root && part?.mainFile) {
			try {
				const reference = await this.textModels.createModelReference(joinPath(root, part.folder, part.mainFile));
				this.soilReference.value = reference;
				this.soilListener.value = reference.object.textEditorModel.onDidChangeContent(() => this.sourcesScheduler.schedule());
			} catch {
				// No soil report: the entered site class and the override qa apply.
			}
		}
		this.sourcesScheduler.schedule(0);
	}

	/** Asks the backend where the site class and qa come from (after edits to either file). */
	private async refreshSources(): Promise<void> {
		if (!this.document || !CommandsRegistry.getCommand(SOIL_SOURCES_COMMAND)) {
			return;
		}
		const version = ++this.sourcesVersion;
		let sources: ISoilSources | undefined;
		try {
			sources = await this.commands.executeCommand<ISoilSources>(SOIL_SOURCES_COMMAND, {
				soilText: this.soilReference.value?.object.textEditorModel.getValue(),
				settingsText: JSON.stringify(this.document),
			});
		} catch {
			sources = undefined; // no Python backend: the settings' own values are shown
		}
		if (version !== this.sourcesVersion || !this.document) {
			return;
		}
		const hidden = this.siteClassFromSoil;
		this.sources = sources;
		if (hidden !== this.siteClassFromSoil && this.section?.id === 'site') {
			this.renderPage(); // the entered site class field shows or hides
		} else {
			this.renderSources();
		}
		this.renderValues();
	}

	/** The site class comes from the soil report: the source is not Entered and the boreholes give one. */
	private get siteClassFromSoil(): boolean {
		const site = isObject(this.document?.site) ? this.document.site : {};
		return site.siteClassSource !== 'entered' && !!this.sources?.soil.class;
	}

	/**
	 * Adds a read-only row after the field titled `after` (or at the top of the form): what the
	 * analysis uses and where it comes from. Returns its value cell.
	 */
	private sourceRow(form: HTMLElement, after: string | undefined, label: string): HTMLElement {
		// A flat section's fields are the form's own rows: label cell first, its label first in it.
		const anchor = Array.from(form.children).find(row => row.classList.contains('form-field') && row.firstElementChild?.firstElementChild?.textContent === after);
		const row = $('.form-field.settings-source-field');
		append(append(row, $('.form-label-cell')), $('span.form-label', undefined, label));
		const cell = append(row, $('.form-control', { 'aria-live': 'polite' }));
		if (anchor) {
			anchor.after(row);
		} else {
			form.prepend(row);
		}
		return cell;
	}

	/** Fills the read-only source rows of the Site and Foundation sections. */
	private renderSources(): void {
		const soil = this.sources?.soil;
		const site = this.siteSourceCell;
		if (site) {
			clearNode(site);
			const entered = isObject(this.document?.site) && this.document.site.siteClassSource === 'entered';
			const row = site.parentElement!;
			let text: string | undefined;
			if (this.siteClassFromSoil && soil) {
				text = localize('settings.siteFromSoil', "from 1 Soil Report: {0}", soil.label);
			} else if (!entered && this.sources) {
				text = soil?.note
					? localize('settings.siteNoSoilClass', "the entered class below: 1 Soil Report gives none yet ({0})", soil.note.replace(/\.$/, ''))
					: localize('settings.siteEnteredFallback', "the entered class below");
			} else if (entered && soil?.class) {
				text = localize('settings.siteEntered', "the entered class below; 1 Soil Report gives {0}", soil.label);
			}
			row.classList.toggle('hidden', text === undefined);
			if (text !== undefined) {
				append(site, $('span.settings-source-value', undefined, text));
			}
			// S1 and S2 (soft clays, liquefiable soils) need a site-specific study.
			const flags = ((soil as { readonly flags?: readonly string[] } | undefined)?.flags ?? []).filter(f => f === 'S1' || f === 'S2');
			if (flags.length) {
				row.classList.remove('hidden');
				const warning = append(site, $('span.settings-source-warning'));
				append(warning, $(`span${ThemeIcon.asCSSSelector(Codicon.warning)}`));
				append(warning, $('span', undefined, localize('settings.siteSpecific', "1 Soil Report flags site class {0} (Table 6.2.13): {1} Sec 2.5.3.1 asks for a site-specific study. The analysis meanwhile uses the class shown above.", flags.join(', '), DEFAULT_CODE_TABLES.edition)));
			}
		}
		const bearing = this.bearingSourceCell;
		if (bearing) {
			clearNode(bearing);
			const foundation = isObject(this.document?.foundation) ? this.document.foundation : {};
			const override = typeof foundation.allowableBearing === 'number' ? foundation.allowableBearing : undefined;
			const boreholes = soil?.boreholes ?? 0;
			let text: string;
			if (override !== undefined) {
				text = boreholes
					? localize('settings.qaOverrideSoil', "the override, {0} kPa, for every footing; clear it to take qa per footing from 1 Soil Report ({1} boreholes)", override, boreholes)
					: localize('settings.qaOverride', "the override, {0} kPa, for every footing", override);
			} else if (boreholes) {
				text = localize('settings.qaFromSoil', "per footing from 1 Soil Report ({0} boreholes), at each footing's position, founding level and size", boreholes);
				const levels = this.sources?.bearing.levels;
				if (levels) {
					text = localize('settings.qaFromSoilLevels', "{0}. {1}", text, levels);
				}
			} else if (this.sources) {
				text = localize('settings.qaNone', "none: 1 Soil Report has no boreholes and no override is given, so the footings are designed without the bearing check");
			} else {
				text = override === undefined
					? localize('settings.qaUnknown', "from 1 Soil Report when it has boreholes, else the override")
					: localize('settings.qaOverride', "the override, {0} kPa, for every footing", override);
			}
			append(bearing, $('span.settings-source-value', undefined, text));
		}
		this.renderSeismicSummary();
	}

	protected override createDocumentFrame(parent: HTMLElement): EditorFrame {
		return this._register(this.instantiationService.createInstance(EditorFrame, parent, {
			id: SettingsEditor.ID,
			ariaLabel: localize('settings.toolbar', "Project Settings"),
			properties: { title: localize('settings.codeValues', "Code Values"), defaultWidth: 320 },
		}));
	}

	protected createBody(body: HTMLElement): void {
		const frame = this.documentFrame!;
		frame.element.classList.add('saengine-settings-editor');
		frame.setTitle(localize('settings.title', "Project Settings"));
		frame.setHelp(localize('settings.intro', "Codes, occupancy, site and loads of the project. The design code (a code pack, {0} by default) is chosen in the toolbar: its tables give the code values in the panel on the right, and every one can be overridden. The floor plan, the building model and the analysis read these settings. Get More Design Codes... and Manage Packages... at the end of the design code list open the Packages page.", DEFAULT_CODE_TABLES.edition));
		this.createProjectType(frame);
		this.createCodePack(frame);

		body.classList.add('sa-sections');
		this.nav = append(body, $('.sa-section-list', { role: 'listbox', tabIndex: 0, 'aria-label': localize('settings.sections', "Sections") }));
		this.page = append(body, $('.sa-form-page'));
		this._register(addDisposableListener(this.nav, EventType.KEY_DOWN, e => this.onNavKey(new StandardKeyboardEvent(e))));
		// A field's help does not linger over other fields while the page scrolls.
		this._register(addDisposableListener(this.page, EventType.SCROLL, () => this.hoverService.hideHover(true)));
	}

	/**
	 * What the project designs (Building / Special Structure), which decides how Part 5 models it;
	 * kept in the project manifest. A selector in the toolbar, its description in the hover.
	 */
	private createProjectType(frame: EditorFrame): void {
		const control = this.typeControl = this._register(new RibbonSelectModel({
			id: 'saengine.settings.projectType',
			label: localize('settings.projectType', "Project type"),
			ariaLabel: localize('settings.projectType', "Project type"),
			items: PROJECT_TYPES.map(t => ({ id: t.type, label: t.label, description: t.description })),
			width: 'normal',
		}));
		this._register(frame.addViewControl(control));
		this._register(control.onDidSelect(({ id }) => {
			const match = PROJECT_TYPES.find(t => t.type === id);
			if (match) {
				void this.changeProjectType(match.type);
			}
		}));
	}

	override layout(dimension: Parameters<JsonDocumentEditor['layout']>[0]): void {
		super.layout(dimension);
		const frame = this.documentFrame;
		if (!frame) {
			return;
		}
		// Below about 1500 px the panel would squeeze the combination and area load tables into
		// stacked cards: it starts closed there (the toolbar button opens it) and opens again wider.
		if (dimension.width < NARROW_WIDTH && frame.isPropertiesVisible && !this.autoCollapsed) {
			this.autoCollapsed = true;
			frame.setPropertiesVisible(false);
		} else if (dimension.width >= NARROW_WIDTH && this.autoCollapsed) {
			this.autoCollapsed = false;
			if (!frame.isPropertiesVisible) {
				frame.setPropertiesVisible(true);
			}
		}
	}

	protected override documentFrameActions(): IDocumentFrameActions {
		return {
			primary: this.document && this.documentFrame ? [this.documentFrame.togglePropertiesAction] : [],
		};
	}

	protected shapeError(value: JsonObject): IShapeError | undefined {
		if (value.schema === SETTINGS_SCHEMA_ID) {
			return undefined;
		}
		if (value.part === 'settings') {
			// The placeholder of projects created before Part 2 existed.
			return {
				message: localize('settings.empty', "This project has no settings yet."),
				fix: {
					label: localize('settings.create', "Create Project Settings"),
					run: () => this.replaceDocument({ ...clone(DEFAULT_SETTINGS as JsonObject), project: { name: this.project.project?.name ?? 'Project' } }),
				},
			};
		}
		return { message: localize('settings.unexpected', "This file is not SAEngine project settings ({0}).", SETTINGS_SCHEMA_ID) };
	}

	// ───────────────────────────── form rules ─────────────────────────────

	private get areaLoads(): JsonObject[] {
		const list = this.document?.areaLoads;
		return Array.isArray(list) ? list.filter(isObject) : [];
	}

	/** The floor and roof loads are picked from the area loads. */
	private references(path: string): readonly string[] | undefined {
		if (path === 'areaLoads.otherPattern') {
			return userPatterns(this.document).map(p => p.id); // issue #301
		}
		if (path === 'floorLoad' || path === 'roofLoad') {
			return this.areaLoads.map(a => String(a.id));
		}
		if (path === 'report.template' && this.reportTemplates?.length) {
			// The built-in and the project's templates, not a free-text id (OI-15).
			return this.reportTemplates.map(t => t.id);
		}
		return this.packList(path)?.map(entry => entry.id);
	}

	/** The chosen pack's entries of the list a field chooses from (towns, area uses, systems, site classes); undefined: the schema's. */
	private packList(path: string): readonly { readonly id: string; readonly label: string }[] | undefined {
		const list = PACK_LIST_FIELDS[path];
		return list && this.packLists?.packId === chosenPackId(this.document) ? this.packLists.lists[list] : undefined;
	}

	/** The floor and roof selectors name each area load with its loads: "FL: Floors (L 2, finish 1.2, partitions 1 kN/m²)". */
	private referenceLabel(path: string, id: string): string | undefined {
		if (path === 'report.template') {
			const template = this.reportTemplates?.find(t => t.id === id);
			return template ? localize('settings.templateOption', "{0} ({1})", template.name || id, template.source === 'builtIn' ? localize('settings.templateBuiltIn', "built in") : localize('settings.templateProject', "11 Exports/report-templates")) : undefined;
		}
		if (path !== 'floorLoad' && path !== 'roofLoad') {
			return this.packList(path)?.find(entry => entry.id === id)?.label;
		}
		const load = this.areaLoads.find(a => a.id === id);
		if (!load) {
			return undefined;
		}
		const number = (value: JsonValue | undefined) => typeof value === 'number' ? format(value) : '0';
		if (isConverted('kN/m²')) {
			// W4A-20: each load in the display units ("L 50 psf, finish 25 psf, partitions 15 psf").
			const shown = (value: JsonValue | undefined) => formatQuantity(typeof value === 'number' ? value : 0, 'kN/m²');
			return localize('settings.loadOptionUnits', "{0}: {1} (L {2}, finish {3}, partitions {4})", id, String(load.name ?? ''), shown(load.live), shown(load.finish), shown(load.partitions));
		}
		return localize('settings.loadOption', "{0}: {1} (L {2}, finish {3}, partitions {4} kN/m²)", id, String(load.name ?? ''), number(load.live), number(load.finish), number(load.partitions));
	}

	private get location() {
		const site = isObject(this.document?.site) ? this.document.site : {};
		return DEFAULT_CODE_TABLES.locations[String(site.location)];
	}

	private get system() {
		const seismic = isObject(this.document?.seismic) ? this.document.seismic : {};
		return DEFAULT_CODE_TABLES.systems[String(seismic.system)];
	}

	/**
	 * Fields the section or the data leave out: the entered site class while the soil report gives
	 * one; the detailing choices on the Detailing page only (and the rest of Drawings off it); the
	 * drawings' own project number and engineer, whose home is Project, unless an old file holds
	 * one that differs from Project's (shown so that it can be cleared).
	 */
	private fieldMode(path: string): 'hidden' | undefined {
		if (path === 'site.siteClass' && this.siteClassFromSoil) {
			return 'hidden';
		}
		// C22: the lookup's record is shown as the Hazard values row (renderHazardSource), not edited.
		if (path === 'site.hazardSource' || path.startsWith('site.hazardSource.')) {
			return 'hidden';
		}
		if (path === 'project.language' && !this.languageShown()) {
			return 'hidden';
		}
		// W4A-19: a field the chosen pack has no use for (its `hiddenSettings`, Z without zone coefficients).
		if (this.packHidden(path)) {
			return 'hidden';
		}
		const [group, field] = path.split('.');
		if (group !== 'drawings' || field === undefined || path.split('.').length !== 2) {
			return undefined;
		}
		if ((this.section?.id === DETAILING_SECTION) !== DETAILING_FIELDS.has(field)) {
			return 'hidden';
		}
		const own = PROJECT_FIELDS.find(([drawing]) => drawing === field);
		return own && this.titleBlockOverride(own[0], own[1]) === undefined ? 'hidden' : undefined;
	}

	/** Whether the chosen pack hides the field at `path` or the group it belongs to. */
	private packHidden(path: string): boolean {
		const hidden = this.packLists?.packId === chosenPackId(this.document) ? this.packLists.lists.hiddenFields : undefined;
		return !!hidden?.some(entry => path === entry.id || path.startsWith(`${entry.id}.`));
	}

	/**
	 * SL-22: Bangla reports and screens come after the features are complete (owner decision), so
	 * the language choice is offered only where a project already chose Bangla (to switch back).
	 */
	private languageShown(): boolean {
		const project = isObject(this.document?.project) ? this.document.project : {};
		return project.language === 'bn';
	}

	/** A drawings field (`projectNumber`) that holds a value other than Project's (`number`). */
	private titleBlockOverride(drawingField: string, projectField: string): string | undefined {
		const drawings = isObject(this.document?.drawings) ? this.document.drawings : {};
		const project = isObject(this.document?.project) ? this.document.project : {};
		const value = drawings[drawingField];
		return typeof value === 'string' && value !== '' && value !== project[projectField] ? value : undefined;
	}

	/** A quiet line under an entered override: the code value it replaces (clear the field to use it). */
	private note(path: string): string | undefined {
		const windWords = this.packWind(path);
		if (windWords !== undefined) {
			return localize('settings.windPackNote', "Under the chosen code pack: {0}", windWords);
		}
		const document = this.document;
		const object = (key: string) => (isObject(document?.[key]) ? document![key] : {}) as JsonObject;
		const site = object('site');
		const location = this.location;
		const system = this.system;
		switch (path) {
			case 'site.zoneCoefficient':
				return typeof site.zoneCoefficient === 'number' && location
					? localize('settings.zOverrideNote', "Override: {0} Table 6.2.14 gives {1} for {2} (zone {3}). Clear the field to use it.", DEFAULT_CODE_TABLES.edition, format(DEFAULT_CODE_TABLES.zoneCoefficient[String(location.zone)]), location.name, location.zone)
					: typeof site.zoneCoefficient === 'number'
						? localize('settings.zCustomNote', "Seismic zone {0} (Table 6.2.14: the zone whose Z is nearest).", zoneOf(site.zoneCoefficient))
						: undefined;
			case 'site.windSpeed':
				return typeof site.windSpeed === 'number' && location
					? localize('settings.vOverrideNote', "Override: {0} Table 6.2.8 gives {1} m/s for {2}. Clear the field to use it.", DEFAULT_CODE_TABLES.edition, format(location.windSpeed), location.name)
					: undefined;
			case 'seismic.r':
			case 'seismic.omega':
			case 'seismic.cd': {
				const key = path.slice('seismic.'.length) as 'r' | 'omega' | 'cd';
				return typeof object('seismic')[key] === 'number' && system
					? localize('settings.factorOverrideNote', "Override: {0} Table 6.2.19 row {1} gives {2} for {3}.", DEFAULT_CODE_TABLES.edition, system.row, format(system[key]), system.name)
					: undefined;
			}
			case 'analysis.massSource.partitionShare':
				return this.partitionWeightNote();
		}
		const own = PROJECT_FIELDS.find(([drawing]) => path === `drawings.${drawing}`);
		if (own) {
			const project = object('project')[own[1]];
			return this.titleBlockOverride(own[0], own[1]) !== undefined
				? typeof project === 'string' && project
					? localize('settings.titleBlockDiffers', "Differs from Project's \"{0}\". Clear it so that the drawings print Project's.", project)
					: localize('settings.titleBlockMove', "Project has none: enter it in Project and clear it here, so that it is kept in one place.")
				: undefined;
		}
		return undefined;
	}

	/**
	 * Under the partition factor: how the partition allowance counts in the seismic weight W with
	 * the choice made (Partition allowance in W), and what the code pack says, with its clause.
	 */
	private partitionWeightNote(): string {
		const analysis = isObject(this.document?.analysis) ? this.document.analysis : {};
		const source = isObject(analysis.massSource) ? analysis.massSource : {};
		const mode = typeof source.partitions === 'string' ? source.partitions : 'pack';
		const share = typeof source.partitionShare === 'number' ? source.partitionShare : undefined;
		const pack = DEFAULT_CODE_TABLES.seismicWeight;
		const packWords = pack.partitions === 'withLiveShare'
			? localize('settings.partitionWithLive', "{0}: the partition allowance counts with the live load share in W.", pack.source)
			: localize('settings.partitionFull', "{0}: the partition allowance counts in full in W (partition walls are dead load); the live share is judged without it.", pack.source);
		if (mode === 'factor') {
			return share !== undefined
				? localize('settings.partitionFactorUsed', "W takes {0} × the partition allowance. {1}", format(share), packWords)
				: localize('settings.partitionFactorMissing', "Enter the factor (0 to 1); until then W follows the code pack. {0}", packWords);
		}
		if (share !== undefined) {
			return localize('settings.partitionFactorUnused', "Used only when Partition allowance in W is a factor of my own. {0}", packWords);
		}
		return packWords;
	}

	/**
	 * W4A-23: what a Wind field sets under the chosen pack when the pack has its own wind
	 * method (its wind table's source, e.g. cdir of EN 1991-1-4 for the directionality field);
	 * undefined under the default pack or before the pack's lists arrive.
	 */
	private packWind(path: string): string | undefined {
		if (!path.startsWith('wind.') || !this.packLists || this.packLists.packId !== chosenPackId(this.document)) {
			return undefined;
		}
		return this.packLists.lists.windFields?.find(entry => entry.id === path)?.label;
	}

	/** An empty override shows the value it would replace, with its table. */
	private placeholder(path: string): string | undefined {
		const windWords = this.packWind(path);
		if (windWords !== undefined && path !== 'wind.exposure') {
			return localize('settings.windPackPlaceholder', "the code pack's: {0}", windWords);
		}
		const location = this.location;
		const system = this.system;
		const row = system?.row ? localize('settings.rowShort', "Table 6.2.19 row {0}", system.row) : localize('settings.tableSystems', "Table 6.2.19");
		switch (path) {
			case 'site.zoneCoefficient': return location ? localize('settings.zPlaceholder', "{0} ({1}, Table 6.2.14)", format(DEFAULT_CODE_TABLES.zoneCoefficient[String(location.zone)]), location.name) : localize('settings.zRequired', "required for a custom location");
			case 'site.windSpeed': return location ? localize('settings.vPlaceholder', "{0} ({1}, Table 6.2.8)", format(location.windSpeed), location.name) : localize('settings.vRequired', "required for a custom location");
			case 'seismic.r': return system ? `${format(system.r)} (${row})` : undefined;
			case 'seismic.omega': return system ? `${format(system.omega)} (${row})` : undefined;
			case 'seismic.cd': return system ? `${format(system.cd)} (${row})` : undefined;
			case 'wind.directionality': return localize('settings.kdPlaceholder', "{0} (Table 6.2.12)", format(DEFAULT_CODE_TABLES.wind.directionality));
			case 'wind.topographic': return localize('settings.kztPlaceholder', "{0} (flat terrain)", format(DEFAULT_CODE_TABLES.wind.topographic));
			case 'wind.gust': return localize('settings.gustPlaceholder', "{0} (rigid, Sec 2.4.8.1)", format(DEFAULT_CODE_TABLES.wind.gust));
			case 'foundation.allowableBearing': return localize('settings.qaPlaceholder', "from 1 Soil Report");
			case 'analysis.seismicLiveFactor': {
				const live = this.earthquakeLiveFactor();
				return live !== undefined
					? localize('settings.seismicLivePlaceholder', "{0} (the 1.2D + 1.0E combination's; Sec 2.7.3.1)", format(live))
					: localize('settings.seismicLiveNone', "the earthquake combination's (Sec 2.7.3.1)");
			}
			case 'analysis.massSource.liveShare': return localize('settings.liveSharePlaceholder', "0.25; 0.5 above 3 kN/m² (Sec 2.5.7.3)");
			case 'analysis.massSource.partitionShare': return localize('settings.partitionSharePlaceholder', "e.g. 0.5; 1 = in full");
			case 'analysis.slenderness.driftFactor': return localize('settings.driftFactorPlaceholder', "automatic: 1.0 on cracked sections");
			case 'analysis.ssiShearModulusRatio': return localize('settings.gRatioPlaceholder', "from (2/3)·Z·S (ASCE 7-05 Table 19.2-1)");
		}
		if (/^combinations\.\d+\.F$/.test(path)) {
			return localize('settings.fPlaceholder', "as D");
		}
		return undefined;
	}

	/** L's factor in the project's 1.2D + 1.0E + L combination (the first with E and D 1.2). */
	private earthquakeLiveFactor(): number | undefined {
		const combinations = Array.isArray(this.document?.combinations) ? this.document.combinations.filter(isObject) : [];
		const quake = combinations.find(c => c.D === 1.2 && (typeof c.EX === 'number' && c.EX !== 0 || typeof c.EY === 'number' && c.EY !== 0));
		return typeof quake?.L === 'number' ? quake.L : undefined;
	}

	private validate(path: string, value: string): string | undefined {
		const number = value === '' ? undefined : Number(value);
		if (number !== undefined && isFinite(number)) {
			const system = this.system;
			const symbol = { 'seismic.r': 'R', 'seismic.omega': 'Ω0', 'seismic.cd': 'Cd' }[path];
			if (symbol && number <= 0) {
				return system
					? localize('settings.factorPositive', "{0} must be above 0. {1} Table 6.2.19 gives {2} for {3}; clear the field to use it.", symbol, DEFAULT_CODE_TABLES.edition, format(system[path === 'seismic.r' ? 'r' : path === 'seismic.omega' ? 'omega' : 'cd']), system.name)
					: localize('settings.factorPositiveNoSystem', "{0} must be above 0.", symbol);
			}
			if (path === 'site.zoneCoefficient' && (number <= 0 || number >= 1)) {
				return localize('settings.zRange', "Z is a fraction of g between 0 and 1: {0} Table 6.2.14 gives 0.12, 0.20, 0.28 or 0.36 by zone.", DEFAULT_CODE_TABLES.edition);
			}
			if (path === 'site.windSpeed' && number <= 0) {
				return localize('settings.vRange', "Enter the basic wind speed in m/s (3-second gust at 10 m, {0} Table 6.2.8).", DEFAULT_CODE_TABLES.edition);
			}
			return undefined;
		}
		const match = /^areaLoads\.(?<index>\d+)\.id$/.exec(path);
		if (match) {
			const own = this.areaLoads[Number(match.groups!.index)];
			if (this.areaLoads.some(a => a !== own && a.id === value)) {
				return localize('settings.duplicateLoad', "Another area load already uses the id {0}.", value);
			}
		}
		const pattern = /^loadPatterns\.(?<index>\d+)\.id$/.exec(path);
		if (pattern) {
			// Issue #301: an id of its own, not a code the program uses; not renamed while loads use it.
			const index = Number(pattern.groups!.index);
			const others = userPatterns(this.document).filter((_, i) => i !== index).map(p => p.id);
			const old = this.patternIdsShown[index];
			const used = old !== undefined && old !== value ? this.memberLoadCases.get(old) ?? 0 : 0;
			return patternIdProblem(value, others) ?? (used
				? localize('settings.patternIdUsed', "{0} member load(s) on the floor plan are in {1}: move them to another pattern before changing its id (the name can change freely).", used, old)
				: undefined);
		}
		return undefined;
	}

	/** Issue #301: member loads per load case (05 Floor Plan/loads.json); empty without the file. */
	private async readMemberLoadCases(): Promise<Map<string, number>> {
		const counts = new Map<string, number>();
		const root = this.project.project?.root;
		if (!root) {
			return counts;
		}
		try {
			const text = (await this.textFiles.read(joinPath(root, '05 Floor Plan', 'loads.json'))).value;
			const loads = (JSON.parse(text) as { loads?: unknown }).loads;
			for (const load of Array.isArray(loads) ? loads : []) {
				const kase = isObject(load) && typeof load.case === 'string' ? load.case : 'SD';
				counts.set(kase, (counts.get(kase) ?? 0) + 1);
			}
		} catch {
			// No loads file (or one that does not read): no member loads.
		}
		return counts;
	}

	/**
	 * Issue #301: deleting a load pattern. Refused while member loads or area loads are in it (they
	 * would be lost from the analysis); its factors in the combinations go with it, once confirmed.
	 */
	private async confirmRemove(path: string, _index: number, entry: JsonValue): Promise<boolean> {
		if (path !== 'loadPatterns' || !isObject(entry) || typeof entry.id !== 'string') {
			return true;
		}
		const id = entry.id;
		this.memberLoadCases = await this.readMemberLoadCases();
		const members = this.memberLoadCases.get(id) ?? 0;
		const areas = this.areaLoads.filter(a => a.otherPattern === id).map(a => String(a.id));
		if (members || areas.length) {
			const where = [
				...(members ? [localize('settings.patternMembers', "{0} member load(s) on the floor plan", members)] : []),
				...(areas.length ? [localize('settings.patternAreas', "area load(s) {0}", areas.join(', '))] : []),
			].join('; ');
			await this.dialogService.error(
				localize('settings.patternInUse', "Load pattern {0} cannot be deleted", id),
				localize('settings.patternInUseDetail', "It has loads ({0}). Move them to another load pattern or delete them first, then delete the pattern.", where));
			return false;
		}
		const combinations = Array.isArray(this.document?.combinations) ? this.document.combinations.filter(isObject) : [];
		const factored = combinations.filter(c => isObject(c.patterns) && typeof c.patterns[id] === 'number' && c.patterns[id] !== 0);
		if (factored.length) {
			const { confirmed } = await this.dialogService.confirm({
				message: localize('settings.patternDelete', "Delete load pattern {0}?", id),
				detail: localize('settings.patternDeleteDetail', "Its factors in {0} load combination(s) are removed with it. Edit > Undo brings them back.", factored.length),
				primaryButton: localize('settings.patternDeleteButton', "&&Delete"),
			});
			if (!confirmed) {
				return false;
			}
		}
		for (const c of combinations) {
			if (isObject(c.patterns)) {
				delete c.patterns[id];
				if (!Object.keys(c.patterns).length) {
					delete c.patterns;
				}
			}
		}
		return true;
	}

	/** Issue #301: a load pattern's id changed: the combinations' factors and the area loads follow it. */
	private renamePattern(index: number): void {
		const old = this.patternIdsShown[index];
		const now = userPatterns(this.document)[index]?.id;
		if (!old || !now || old === now || patternIdProblem(now, this.patternIdsShown.filter((_, i) => i !== index))) {
			return;
		}
		for (const c of Array.isArray(this.document?.combinations) ? this.document.combinations.filter(isObject) : []) {
			if (isObject(c.patterns) && c.patterns[old] !== undefined) {
				c.patterns[now] = c.patterns[old];
				delete c.patterns[old];
			}
		}
		for (const a of this.areaLoads) {
			if (a.otherPattern === old) {
				a.otherPattern = now;
			}
		}
		this.patternIdsShown[index] = now;
	}

	/** Choosing an area's use sets its live load to the code minimum for that use. */
	private onChanged(path: string, structural: boolean): void {
		this.sourcesScheduler.schedule();
		const renamed = /^loadPatterns\.(?<index>\d+)\.id$/.exec(path);
		if (renamed) {
			this.renamePattern(Number(renamed.groups!.index));
		}
		if (path === 'site.siteClassSource') {
			this.changed(true); // the entered site class field shows or hides
			return;
		}
		if (path.startsWith('units.')) {
			// C13: every field shows its value in the units just chosen (the stored values stay SI).
			setActiveDisplayUnits(this.document?.units);
			this.changed(true);
			return;
		}
		const match = /^areaLoads\.(?<index>\d+)\.use$/.exec(path);
		const load = match ? this.areaLoads[Number(match.groups!.index)] : undefined;
		const use = load ? DEFAULT_CODE_TABLES.areaUses[String(load.use)] : undefined;
		if (load && use) {
			load.live = use.live;
			this.changed(true);
			return;
		}
		this.changed(structural);
		if (!structural) {
			this.form.refreshPlaceholders();
			this.renderValues();
			this.renderSources();
		}
		if (path === 'occupancy.use') {
			void this.offerFloorUse();
		}
		if (path === 'site.location') {
			const from = this.shownLocation;
			this.shownLocation = this.siteLocation;
			if (from === 'custom' && this.shownLocation !== 'custom') {
				void this.offerCodeSiteValues();
			}
		}
	}

	/** The location the form showed last, to tell when the site leaves Custom. */
	private shownLocation: string | undefined;

	private get siteLocation(): string | undefined {
		const site = isObject(this.document?.site) ? this.document.site : undefined;
		return site ? String(site.location ?? 'dhaka') : undefined;
	}

	/**
	 * Leaving Custom for a town: the Z and V entered for the custom site would silently override
	 * the town's code values, so the engineer is asked (the code values are the default answer).
	 */
	private async offerCodeSiteValues(): Promise<void> {
		const document = this.document;
		const site = isObject(document?.site) ? document.site : undefined;
		const location = this.location;
		const entered = (['zoneCoefficient', 'windSpeed'] as const).filter(k => typeof site?.[k] === 'number');
		if (!document || !site || !location || !entered.length) {
			return;
		}
		const z = DEFAULT_CODE_TABLES.zoneCoefficient[String(location.zone)];
		const values = [
			typeof site.zoneCoefficient === 'number' ? localize('settings.siteZ', "Z {0} (the code gives {1})", format(site.zoneCoefficient), format(z)) : undefined,
			typeof site.windSpeed === 'number' ? localize('settings.siteV', "V {0} m/s (the code gives {1})", format(site.windSpeed), format(location.windSpeed)) : undefined,
		].filter(Boolean).join(', ');
		const useCode = await this.dialogService.prompt<boolean>({
			type: 'question',
			message: localize('settings.leaveCustomConfirm', "Use the code values of {0}?", location.name),
			detail: localize('settings.leaveCustomDetail', "The custom site had {0}. Kept, they override {1}'s values from {2} Tables 6.2.14 and 6.2.8.", values, location.name, DEFAULT_CODE_TABLES.edition),
			buttons: [
				{ label: localize('settings.useCodeValues', "&&Use the Code Values"), run: () => true },
				{ label: localize('settings.keepOverrides', "&&Keep as Overrides"), run: () => false },
			],
			cancelButton: { label: localize('settings.keepOverridesCancel', "Keep as Overrides"), run: () => false },
		});
		if (useCode.result && this.document === document) {
			for (const key of entered) {
				delete site[key];
			}
			this.changed(true);
		}
	}

	/** After the building use changes: offers the floors' area load the code gives for that use. */
	private async offerFloorUse(): Promise<void> {
		const document = this.document;
		const occupancy = isObject(document?.occupancy) ? document.occupancy : {};
		const useId = FLOOR_USE[String(occupancy.use)];
		const use = useId ? DEFAULT_CODE_TABLES.areaUses[useId] : undefined;
		const floor = this.areaLoads.find(a => a.id === document?.floorLoad);
		if (!document || !use || !floor || floor.use === useId) {
			return;
		}
		const { confirmed } = await this.dialogService.confirm({
			message: localize('settings.floorUseConfirm', "Update the floor load {0} to {1}?", String(floor.id), use.name),
			detail: localize('settings.floorUseDetail', "The floors ({0}) are loaded as {1} at {2} kN/m². {3} Table 6.2.3 gives {4} kN/m² for {5}.", String(floor.name ?? floor.id), String(DEFAULT_CODE_TABLES.areaUses[String(floor.use)]?.name ?? floor.use), format(Number(floor.live)), DEFAULT_CODE_TABLES.edition, format(use.live), use.name),
			primaryButton: localize('settings.floorUseButton', "&&Update Floor Load"),
			cancelButton: localize('settings.floorUseKeep', "Keep"),
		});
		if (confirmed && this.document === document && this.areaLoads.includes(floor)) {
			floor.use = useId;
			floor.live = use.live;
			this.changed(true);
		}
	}

	/** Switches the structural system to one the Seismic Design Category permits (after asking). */
	private async switchSystem(target: string): Promise<void> {
		const document = this.document;
		const system = DEFAULT_CODE_TABLES.systems[target];
		if (!document || !system) {
			return;
		}
		const seismic = isObject(document.seismic) ? document.seismic : (document.seismic = {});
		const overrides = ['r', 'omega', 'cd'].filter(k => seismic[k] !== undefined);
		const { confirmed } = await this.dialogService.confirm({
			message: localize('settings.switchSystemConfirm', "Switch the structural system to {0}?", system.name),
			detail: [
				localize('settings.switchSystemDetail', "R, Ω0 and Cd become {0}, {1} and {2} ({3} Table 6.2.19 row {4}), and the members are designed and detailed as {5} (Sec 8.3).", format(system.r), format(system.omega), format(system.cd), DEFAULT_CODE_TABLES.edition, system.row, system.name),
				...(overrides.length ? [localize('settings.switchSystemOverrides', "The overrides of R, Ω0 and Cd, which belonged to the old system, are cleared.")] : []),
				localize('settings.switchSystemUndo', "Edit > Undo brings the old system back."),
			].join(' '),
			primaryButton: localize('settings.switchSystemButton', "&&Switch System"),
		});
		if (confirmed && this.document === document) {
			seismic.system = target;
			for (const key of overrides) {
				delete seismic[key];
			}
			this.changed(true);
		}
	}

	private newItem(path: string, list: readonly JsonValue[]): JsonObject | undefined {
		if (path === 'drawings.revisions') {
			// The next revision after the last row, dated today (OI-12: "Add" gave an empty row).
			const last = [...list].reverse().find(isObject);
			return { code: nextRevision(typeof last?.code === 'string' ? last.code : ''), date: new Date().toISOString().slice(0, 10), description: '', by: '' };
		}
		if (path === 'loadPatterns') {
			// Issue #301: the next free id P1, P2, ... of type Other.
			const used = new Set(list.filter(isObject).map(p => String(p.id)));
			let k = 1;
			while (used.has(`P${k}`)) {
				k++;
			}
			return { id: `P${k}`, name: localize('settings.newPattern', "Load pattern {0}", k), type: 'Other', selfWeight: 0 };
		}
		if (path !== 'areaLoads') {
			return undefined;
		}
		const used = new Set(list.filter(isObject).map(a => String(a.id)));
		let n = 1;
		while (used.has(`AL${n}`)) {
			n++;
		}
		return { ...clone(TEMPLATES.AreaLoad as JsonObject), id: `AL${n}` };
	}

	/**
	 * W4A-2: the strength combinations the pack the settings choose generates for the project
	 * (`saengine.codes.combinations`); the default pack's tables of this build without a backend.
	 * Throws when the backend refuses (a pack that cannot be loaded).
	 */
	private async packCombinations(document: JsonObject): Promise<IPackCombinations | undefined> {
		// Issue #301: the project's own load patterns get their factors by type from the backend
		// (saengine.library.load_patterns.pattern_factors), the default pack's included.
		const isDefault = chosenPackId(document) === DEFAULT_CODE_PACK && !userPatterns(document).length;
		if (isDefault || !CommandsRegistry.getCommand(CODES_COMBINATIONS_COMMAND)) {
			// The default pack's combinations as this build lists them (unchanged); another pack needs the backend.
			if (!isDefault) {
				return undefined;
			}
			const combinations = codeCombinations(document);
			return { name: this.codeName, combinations: combinations as unknown as object[], fromPack: JSON.stringify(combinations) === JSON.stringify(document.combinations ?? []) };
		}
		const answer = await this.commands.executeCommand<unknown>(CODES_COMBINATIONS_COMMAND, { settingsText: JSON.stringify(document), root: this.project.project?.root.fsPath });
		const read = readPackCombinations(answer);
		if (!read) {
			const message = answer && typeof answer === 'object' && typeof (answer as { message?: unknown }).message === 'string' ? (answer as { message: string }).message : undefined;
			throw new Error(message ?? localize('settings.combinationsNoAnswer', "The backend gave no combinations."));
		}
		return { ...read, name: read.name || this.codeName };
	}

	/** Replaces every load combination with the active pack's, after asking (it can also be undone). */
	async resetCombinations(): Promise<void> {
		const document = this.document;
		if (!document) {
			return;
		}
		let generated: IPackCombinations | undefined;
		try {
			generated = await this.packCombinations(document);
		} catch (error) {
			await this.dialogService.error(localize('settings.combinationsFailed', "The {0} combinations could not be generated.", this.codeName), error instanceof Error ? error.message : String(error));
			return;
		}
		if (!generated) {
			await this.dialogService.error(localize('settings.combinationsNoBackend', "The {0} combinations could not be generated.", this.codeName), localize('settings.combinationsNoBackendDetail', "Generating the combinations of this design code needs the SAEngine Python backend, which is not running."));
			return;
		}
		const name = generated.name;
		const current = Array.isArray(document.combinations) ? document.combinations.length : 0;
		const { confirmed } = await this.dialogService.confirm({
			message: localize('settings.resetConfirm', "Replace the load combinations with the {0} combinations?", name),
			detail: current === 1
				? localize('settings.resetDetailOne', "The 1 load combination of this project is replaced by the {0} strength design combinations. Edit > Undo brings it back.", name)
				: localize('settings.resetDetail', "All {0} load combinations of this project are replaced by the {1} strength design combinations. Edit > Undo brings them back.", current, name),
			primaryButton: localize('settings.resetButton', "&&Replace Combinations"),
		});
		if (confirmed && this.document === document) {
			this.applyCombinations(document, generated);
		}
	}

	private applyCombinations(document: JsonObject, generated: IPackCombinations): void {
		document.combinations = clone(generated.combinations as unknown as JsonValue) as JsonValue[];
		this.sectionId = 'combinations';
		this._onDidChangePartSection.fire();
		this.changed(true);
	}

	/**
	 * W4A-2: after a pack change, offers to replace the combinations kept from the previous pack
	 * with the new pack's (nothing to offer when they are the new pack's already).
	 */
	private async offerPackCombinations(document: JsonObject, fromLabel: string): Promise<void> {
		let generated: IPackCombinations | undefined;
		try {
			generated = await this.packCombinations(document);
		} catch (error) {
			await this.dialogService.error(localize('settings.combinationsFailed', "The {0} combinations could not be generated.", this.codeName), error instanceof Error ? error.message : String(error));
			return;
		}
		if (!generated || generated.fromPack || this.document !== document) {
			return;
		}
		const { confirmed } = await this.dialogService.confirm({
			type: 'question',
			message: localize('settings.packCombinationsMessage', "Replace the load combinations with those of {0}?", generated.name),
			detail: localize('settings.packCombinationsDetail', "The project's load combinations are still those of {0} (or edited). Analysis, design and the report use the project's combinations, so the factors of {1} only apply once they are replaced. Edit > Undo brings the old ones back.", fromLabel, generated.name),
			primaryButton: localize('settings.packCombinationsButton', "&&Replace Combinations"),
			cancelButton: localize('settings.packCombinationsKeep', "Keep the Current Ones"),
		});
		if (confirmed && this.document === document) {
			this.applyCombinations(document, generated);
		}
	}

	/**
	 * W4A-22: after a pack change, offers to set the live loads of the area loads to the new
	 * pack's for their uses (nothing to offer without the backend or when they are already).
	 * Finishes and partitions stay the project's.
	 */
	private async offerPackAreaLoads(document: JsonObject, fromLabel: string): Promise<void> {
		if (!CommandsRegistry.getCommand(CODES_AREA_LOADS_COMMAND) || this.document !== document) {
			return;
		}
		let answer: unknown;
		try {
			answer = await this.commands.executeCommand<unknown>(CODES_AREA_LOADS_COMMAND, { settingsText: JSON.stringify(document), root: this.project.project?.root.fsPath });
		} catch (error) {
			await this.dialogService.error(localize('settings.areaLoadsFailed', "The {0} area loads could not be read.", this.codeName), error instanceof Error ? error.message : String(error));
			return;
		}
		const read = readPackAreaLoads(answer);
		if (!read || read.fromPack || this.document !== document) {
			return;
		}
		const name = read.name || this.codeName;
		const { confirmed } = await this.dialogService.confirm({
			type: 'question',
			message: localize('settings.packAreaLoadsMessage', "Set the live loads of the area loads to those of {0}?", name),
			detail: localize('settings.packAreaLoadsDetail', "The live loads of {0} are still those of {1} (or edited) for their uses. The finishes and partitions stay as they are. Edit > Undo brings the old values back.", read.changed.join(', '), fromLabel),
			primaryButton: localize('settings.packAreaLoadsButton', "&&Set Live Loads"),
			cancelButton: localize('settings.packAreaLoadsKeep', "Keep the Current Ones"),
		});
		if (confirmed && this.document === document) {
			document.areaLoads = clone(read.areaLoads as unknown as JsonValue) as JsonValue[];
			this._onDidChangePartSection.fire();
			this.changed(true);
		}
	}

	private async changeProjectType(type: ProjectType): Promise<void> {
		if (this.project.project?.type === type) {
			return;
		}
		const label = PROJECT_TYPES.find(t => t.type === type)!.label;
		const { confirmed } = await this.dialogService.confirm({
			message: localize('settings.changeType', "Make this project a {0}?", label),
			detail: type === 'structure'
				? localize('settings.toStructure', "Part 5 becomes the Structural Model (05 Structural Model/structure.json), drawn in 3D. The Floor Plan folder stays with its files but is no longer used. Rebuild the Building Model from the Structural Model afterwards.")
				: localize('settings.toBuilding', "Part 5 becomes the Floor Plan (05 Floor Plan/floor-plan.json), story by story. The Structural Model folder stays with its files but is no longer used. Rebuild the Building Model from the Floor Plan afterwards."),
			primaryButton: localize('settings.changeTypeButton', "&&Change Project Type"),
		});
		if (confirmed) {
			await this.project.setProjectType(type);
		}
		this.renderProjectType();
	}

	// ───────────────────────────── rendering ─────────────────────────────

	private get section(): ISettingsSection | undefined {
		return SECTIONS.find(s => s.id === this.sectionId) ?? SECTIONS[0];
	}

	protected render(): void {
		this.problemBox = undefined;
		this.shownLocation = this.siteLocation;
		this.renderProjectType();
		this.renderCodePack();
		this.renderNav();
		this.renderPage();
		this.renderValues();
		this.renderStatus();
	}

	/** The toolbar's project type follows the manifest (shown only for a project). */
	private renderProjectType(): void {
		const current = this.project.project?.type;
		this.typeControl?.setVisible(!!current && !!this.document);
		const match = PROJECT_TYPES.find(t => t.type === current);
		if (match) {
			this.typeControl?.select(match.type, false);
			this.typeControl?.setTooltip(match.description);
		}
	}

	private renderNav(): void {
		this.navDisposables.clear();
		clearNode(this.nav);
		if (!this.document) {
			return;
		}
		const current = this.section;
		for (const section of SECTIONS) {
			const selected = section === current;
			const row = append(this.nav, $('.sa-section-item', { role: 'option', 'aria-selected': String(selected), id: `settings-section-${section.id}` }));
			row.classList.toggle('selected', selected);
			append(row, $('span.sa-section-title', undefined, section.title));
			const problems = this.problemsIn(section);
			if (problems.length) {
				const icon = append(row, $(`span.sa-section-warning${ThemeIcon.asCSSSelector(Codicon.warning)}`));
				this.navDisposables.add(this.hoverService.setupDelayedHover(icon, { content: problems.map(p => p.message).join('\n') }));
			}
			this.navDisposables.add(addDisposableListener(row, EventType.CLICK, () => this.selectSection(section.id)));
		}
		if (current) {
			this.nav.setAttribute('aria-activedescendant', `settings-section-${current.id}`);
		}
	}

	private renderPage(): void {
		this.pageDisposables.clear();
		this.codeValueRows.clear();
		this.seismicCell = undefined;
		clearNode(this.page);
		const section = this.section;
		if (!this.document || !section) {
			return;
		}
		void this.refreshPackLists(); // once per pack: the chosen pack's lists
		const title = append(this.page, $('.sa-form-page-title', undefined, section.title));
		if (section.id === 'combinations') {
			// The code's combinations, one click from the section (also in the ... menu).
			const resetTitle = localize('settings.resetTitle', "Replace the load combinations with the {0} strength design combinations", this.codeName);
			const button = this.pageDisposables.add(new Button(append(title, $('span.settings-generate')), { ...defaultButtonStyles, secondary: true, supportIcons: true, title: resetTitle }));
			button.label = `$(${Codicon.sync.id}) ${localize('settings.generateCombinations', "Generate from {0}", this.codeName)}`;
			this.pageDisposables.add(button.onDidClick(() => void this.resetCombinations()));
			append(this.page, $('.sa-props-note.settings-section-note', undefined, localize('settings.combinationsNote', "Factors on the load cases. D includes the superimposed dead load SD (the finishes). The partition allowance is in L or in SD, as set in Analysis Model › Partition allowance as. T applies to the temperature case (Analysis Model › Temperature) and is 0 elsewhere; F, on the fluid loads of 07 MEP, follows D when empty. These are the base combinations: the analysis expands those with earthquake or wind into more (both signs of each direction, the 100 % + 30 % orthogonal pairs, the accidental eccentricities, and the vertical earthquake on D, so 1.2D shows as 1.29D, say), so the analysis lists more combinations than this table. Hover a column heading for its meaning.")));
		}
		this.patternIdsShown = userPatterns(this.document).map(p => p.id);
		if (section.id === 'loadPatterns') {
			append(this.page, $('.sa-props-note.settings-section-note', undefined, localize('settings.loadPatternsNote', "The project's own load cases beside the built-in D (dead, with the self-weight), SD (superimposed dead), L (live) and Lr (roof live): equipment, construction or special loads. Member and point loads (Floor Plan › Loads) and an area load's other load go to them. The type sets how a pattern combines: generated combinations give it the factor of its type (Dead: D's, Live: L's, Roof live: Lr's, Wind and Seismic: the wind's and earthquake's as entered); Other only gets the factors you enter under Load Combinations. Deleting a pattern with loads is refused.")));
			void this.readMemberLoadCases().then(counts => this.memberLoadCases = counts);
		}
		this.problemBox = append(this.page, $('.library-problems'));
		this.renderSectionProblems();
		if (section.id === CODE_OVERRIDES_KEY) {
			this.renderCodeValues();
			return;
		}
		const skip = Object.keys(SETTINGS_SCHEMA.properties ?? {}).filter(key => !section.keys.includes(key));
		const form = append(this.page, $('.library-form'));
		this.form.render(form, SETTINGS_SCHEMA, this.document, skip, { flat: true });
		if (section.id === 'loadPatterns') {
			this.renderBuiltInPatterns(form);
		}
		// Where the site class and qa come from: read-only rows below their own fields.
		this.siteSourceCell = section.keys.includes('site')
			? this.sourceRow(form, fieldTitle('Site', 'siteClassSource'), this.siteClassFromSoil ? localize('settings.siteClass', "Site class") : localize('settings.siteClassUsed', "Site class used"))
			: undefined;
		this.bearingSourceCell = section.keys.includes('foundation')
			? this.sourceRow(form, fieldTitle('Foundation', 'allowableBearing'), localize('settings.qaUsed', "Allowable bearing qa used"))
			: undefined;
		// The category the site, occupancy and system give, also when the Code Values panel is closed.
		this.seismicCell = section.keys.includes('seismic')
			? this.sourceRow(form, undefined, localize('settings.designCategoryRow', "Design category"))
			: undefined;
		if (section.id === 'project' && this.languageShown()) {
			this.renderDisplayLanguage(this.sourceRow(form, fieldTitle('ProjectInfo', 'language'), localize('settings.displayLanguageRow', "SAEngine screens")));
		}
		if (section.id === 'combinations') {
			this.renderPatternFactors(form);
		}
		if (section.id === 'drawings') {
			this.renderTitleBlockSource(this.sourceRow(form, undefined, localize('settings.titleBlockRow', "Project number and engineer")));
		}
		if (section.keys.includes('site')) {
			this.renderHazardSource(this.sourceRow(form, fieldTitle('Site', 'spectral'), localize('settings.hazardRow', "Hazard values")));
		}
		this.renderSources();
	}

	/**
	 * Issue #403: the built-in D, SD, L and Lr as read-only rows at the top of the Load Patterns
	 * table, so it is never empty; the project's own patterns follow (the Add button appends them).
	 */
	private renderBuiltInPatterns(form: HTMLElement): void {
		// The schema form's patterns table (rendered just above), found by walking its elements.
		const stack: Element[] = [form];
		let table: HTMLElement | undefined;
		while (stack.length && !table) {
			const element = stack.pop()!;
			if (isHTMLElement(element) && element.classList.contains('form-table')) {
				table = element;
			} else {
				stack.push(...Array.from(element.children).reverse());
			}
		}
		if (!table) {
			return;
		}
		const headers = Array.from(table.children).filter(child => child.classList.contains('form-table-header'));
		const anchor = headers.length ? headers[headers.length - 1] : null;
		const headings = headers.map(header => header.textContent ?? '');
		let cursor = anchor;
		for (const pattern of BUILT_IN_PATTERNS) {
			const row = $('.settings-built-in-row');
			const values = [pattern.id, pattern.name, PATTERN_TYPE_LABELS[pattern.type], String(pattern.selfWeight)];
			values.forEach((value, i) => {
				const cell = append(row, $('.form-control.form-cell'));
				if (headings[i]) {
					append(cell, $('span.form-cell-label', { 'aria-hidden': 'true' }, headings[i]));
				}
				append(cell, $('span', undefined, value));
			});
			append(row, $('.form-table-actions'));
			if (cursor) {
				cursor = cursor.insertAdjacentElement('afterend', row) ?? cursor;
			} else {
				table.prepend(row);
				cursor = row;
			}
		}
	}

	/**
	 * Issue #301: the combinations' factors on the project's own load patterns, a column per
	 * pattern (the schema table has the built-in cases). Empty or 0: the pattern is not in it.
	 */
	private renderPatternFactors(form: HTMLElement): void {
		const patterns = userPatterns(this.document);
		const combinations = Array.isArray(this.document?.combinations) ? this.document.combinations.filter(isObject) : [];
		const group = append(form, $('.form-group'));
		const header = append(group, $('.form-group-header'));
		append(header, $('span.form-group-title', undefined, localize('settings.patternFactors', "Factors on the Load Patterns")));
		if (!patterns.length) {
			append(group, $('.sa-props-note', undefined, localize('settings.noPatterns', "The project has no load patterns of its own (Load Patterns... adds them).")));
			return;
		}
		if (!combinations.length) {
			return;
		}
		append(group, $('.sa-props-note', undefined, localize('settings.patternFactorsNote', "Empty: the pattern is not in that combination. Generate from {0} fills them by each pattern's type (a Live pattern takes L's factors); or type them here.", this.codeName)));
		const table = append(group, $('.form-table'));
		table.style.gridTemplateColumns = `minmax(120px, 260px) ${patterns.map(() => 'minmax(56px, 72px)').join(' ')}`;
		append(table, $('.form-table-header', undefined, localize('settings.patternCombination', "Combination")));
		for (const p of patterns) {
			const cell = append(table, $('.form-table-header', undefined, p.id));
			this.pageDisposables.add(this.hoverService.setupDelayedHover(cell, { content: `${p.id}: ${p.name}` }));
		}
		for (const c of combinations) {
			append(table, $('.form-table-cell', undefined, String(c.name ?? '')));
			for (const p of patterns) {
				const factors = isObject(c.patterns) ? c.patterns : undefined;
				const value = factors && typeof factors[p.id] === 'number' ? String(factors[p.id]) : '';
				const box = this.pageDisposables.add(new InputBox(append(table, $('.form-table-cell')), this.contextViewService, {
					inputBoxStyles: defaultInputBoxStyles,
					ariaLabel: localize('settings.patternFactorOf', "Factor on {0} in {1}", p.id, String(c.name ?? '')),
					validationOptions: { validation: text => text.trim() === '' || isFinite(Number(text)) ? null : { content: localize('settings.patternFactorNumber', "A number"), type: MessageType.ERROR } },
				}));
				box.value = value;
				this.pageDisposables.add(box.onDidChange(text => {
					const number = Number(text);
					if (text.trim() !== '' && !isFinite(number)) {
						return;
					}
					const own: JsonObject = isObject(c.patterns) ? c.patterns : {};
					if (text.trim() === '' || number === 0) {
						delete own[p.id];
					} else {
						own[p.id] = number;
					}
					if (Object.keys(own).length) {
						c.patterns = own;
					} else {
						delete c.patterns;
					}
					this.changed(false);
				}));
			}
		}
	}

	/** C22: the code pack's online hazard services (`saengine.hazard.offers`, no network), by pack. */
	private hazardOffers: IHazardOffers | undefined;
	private hazardOffersFor: string | undefined;

	private async refreshHazardOffers(): Promise<void> {
		const document = this.document;
		const key = chosenPackId(document);
		if (!document || key === this.hazardOffersFor || !CommandsRegistry.getCommand(HAZARD_OFFERS_COMMAND)) {
			return;
		}
		this.hazardOffersFor = key;
		const offers = await hazardOffers(this.commands, { settingsText: JSON.stringify(document), soilText: this.soilReference.value?.object.textEditorModel.getValue(), root: this.project.project?.root.fsPath });
		if (this.document !== document || this.hazardOffersFor !== key) {
			return;
		}
		this.hazardOffers = offers;
		if (this.section?.keys.includes('site')) {
			this.renderPage();
		}
	}

	/**
	 * C22, Site: where the hazard values come from (typed by hand, or the online lookup's service,
	 * date and query, and the values edited since), with Look Up Hazard Values... where the code
	 * pack names a service, else "enter values by hand"; and Restore when values were edited since.
	 */
	private renderHazardSource(cell: HTMLElement): void {
		const document = this.document;
		if (!document) {
			return;
		}
		if (this.hazardOffersFor !== chosenPackId(document)) {
			void this.refreshHazardOffers();
		}
		const summary = hazardSourceSummary(document);
		const offers = this.hazardOffersFor === chosenPackId(document) ? this.hazardOffers : undefined;
		const words = summary
			? (summary.edited.length ? localize('settings.hazardEdited', "{0}; edited since: {1}", summary.line, summary.edited.join(', ')) : summary.line)
			: offers && !offers.providers.length
				? localize('settings.hazardByHand', "entered by hand: {0} names no online hazard service", offers.codeName)
				: localize('settings.hazardTyped', "entered by hand");
		append(cell, $('span.settings-source-value', undefined, words));
		if (offers?.providers.length) {
			const button = this.pageDisposables.add(new Button(append(cell, $('span.settings-source-action')), { ...defaultButtonStyles, secondary: true }));
			button.label = localize('settings.hazardLookUp', "Look Up Hazard Values...");
			button.setTitle(localize('settings.hazardLookUpHint', "Asks {0} for the site's values by the site's coordinates (01 Soil Report > Site). Asks first; only the coordinates and the code parameters are sent.", offers.providers.map(p => p.service).join(', ')));
			this.pageDisposables.add(button.onDidClick(() => void this.lookUpHazard()));
		}
		const restore = summary?.restore;
		if (restore) {
			const button = this.pageDisposables.add(new Button(append(cell, $('span.settings-source-action')), { ...defaultButtonStyles, secondary: true }));
			button.label = localize('settings.hazardRestore', "Restore Looked-Up Values");
			button.setTitle(localize('settings.hazardRestoreHint', "Puts the values the service gave back into their fields (kept in the project: no network)."));
			this.pageDisposables.add(button.onDidClick(() => {
				if (this.document === document) {
					applyHazardValues(document, restore);
					this.changed(true);
				}
			}));
		}
	}

	/** C22: the lookup (setting, consent, progress, the values shown), then the values applied. */
	private async lookUpHazard(): Promise<void> {
		const document = this.document;
		if (!document) {
			return;
		}
		const applied = await lookUpHazardValues(
			{ commands: this.commands, dialogs: this.dialogService, configuration: this.configurationService, progress: this.progressService },
			{ settingsText: JSON.stringify(document), soilText: this.soilReference.value?.object.textEditorModel.getValue(), root: this.project.project?.root.fsPath },
		);
		if (applied && this.document === document) {
			applyHazardValues(document, applied);
			this.changed(true);
		}
	}

	/**
	 * The project language picks the reports' and drawings' language (Python side); the screens
	 * follow Code-OSS's display language (argv.json `locale`, the built-in Bangla language pack).
	 * Shown under Language with a button that switches the display language to match (restarts).
	 */
	private renderDisplayLanguage(cell: HTMLElement): void {
		const project = isObject(this.document?.project) ? this.document.project : {};
		const wanted = project.language === 'bn' ? 'bn' : 'en';
		const shown = displayLanguage.toLowerCase().startsWith('bn') ? 'bn' : 'en';
		const names: Record<string, string> = { en: 'English', bn: 'বাংলা' };
		append(cell, $('span.settings-source-value', undefined, wanted === shown
			? localize('settings.displayLanguageSame', "{0}, like the reports and drawings.", names[shown])
			: localize('settings.displayLanguageDiffers', "{0}. The reports and drawings are in {1}.", names[shown], names[wanted])));
		if (wanted === shown) {
			return;
		}
		const button = this.pageDisposables.add(new Button(append(cell, $('span.settings-source-action')), { ...defaultButtonStyles, secondary: true }));
		button.label = localize('settings.useDisplayLanguage', "Show Screens in {0}", names[wanted]);
		button.setTitle(localize('settings.useDisplayLanguageHint', "Sets SAEngine's display language and restarts it. Every window of SAEngine uses it; strings not yet translated stay in English."));
		this.pageDisposables.add(button.onDidClick(() => void this.localeService.setLocale({ id: wanted, label: names[wanted] })));
	}

	/** Drawings: the title block's project number and engineer come from Project (one home). */
	private renderTitleBlockSource(cell: HTMLElement): void {
		const project = isObject(this.document?.project) ? this.document.project : {};
		const drawings = isObject(this.document?.drawings) ? this.document.drawings : {};
		// R3-6: what the sheets print (`drawing_settings`: this page's own field first, as older
		// projects kept it here, else Project's), never "not entered" beside a number in its field.
		const given = (value: JsonValue | undefined) => typeof value === 'string' && value ? value : undefined;
		const text = (own: JsonValue | undefined, fromProject: JsonValue | undefined) => given(own) ?? given(fromProject) ?? localize('settings.notEntered', "not entered");
		append(cell, $('span.settings-source-value', undefined, localize('settings.titleBlockFromProject2', "the sheets print project number {0} and engineer {1} (this page's field first, else Project's). Edit them in Project; every sheet prints them.", text(drawings.projectNumber, project.number), text(drawings.engineer, project.engineer))));
		const button = this.pageDisposables.add(new Button(append(cell, $('span.settings-source-action')), { ...defaultButtonStyles, secondary: true }));
		button.label = localize('settings.showProject', "Show Project");
		this.pageDisposables.add(button.onDidClick(() => this.selectSection('project')));
	}

	// ───────────────────────────── code values (overrides of the pack's values) ─────────────────────────────

	/** What the Code Values answer depends on: the pack, the overrides and the table shown. */
	private codeValuesKey(): string {
		return JSON.stringify([chosenPackId(this.document), codeOverrides(this.document), this.codeValuesTable ?? '']);
	}

	/** Asks the backend for the pack's values with the overrides as they are (unsaved edits included); the page follows. */
	private async refreshCodeValues(): Promise<void> {
		const document = this.document;
		if (!document || !CommandsRegistry.getCommand(CODES_VALUES_COMMAND)) {
			return;
		}
		const key = this.codeValuesKey();
		if (key === this.codeValuesFor) {
			return;
		}
		this.codeValuesFor = key;
		const version = ++this.codeValuesVersion;
		let answer: ICodeValues | undefined;
		try {
			answer = readCodeValues(await this.commands.executeCommand<unknown>(CODES_VALUES_COMMAND, {
				settingsText: JSON.stringify(document),
				root: this.project.project?.root.fsPath,
				table: this.codeValuesTable ?? '',
			}));
		} catch {
			answer = undefined;
		}
		if (version !== this.codeValuesVersion || this.document !== document) {
			return;
		}
		this.codeValues = answer;
		// SL-3: a value just typed that the pack refuses (out of range) is not kept: taken out
		// again, and the page says why and which value applies.
		const pending = this.pendingOverride;
		this.pendingOverride = undefined;
		const refused = pending && answer?.problems.find(p => p.path === pending.path);
		if (refused && this.document === document && setCodeOverride(document, pending.path, undefined)) {
			this.codeValuesNotice = localize('settings.codeValuesRefused', "{0} for {1} was not kept: {2}. The code pack's value {3} applies.", formatCodeValue(pending.value, pending.unit), pending.label, convertText(refused.message), formatCodeValue(refused.packValue, pending.unit));
			this.changed(true);
			return;
		}
		const tables = answer?.tables ?? [];
		if (tables.length && !tables.some(t => t.name === this.codeValuesTable)) {
			// First, or after a switch to a pack without the table: one with an override, else the first.
			this.codeValuesTable = (tables.find(t => t.overridden) ?? tables[0]).name;
			void this.refreshCodeValues();
			return;
		}
		if (this.section?.id === CODE_OVERRIDES_KEY) {
			this.renderPage();
		}
	}

	/**
	 * The Code Values page: the overrides of this project first (each with its reset), then the
	 * values of one table of the pack, read-only, each with a field for the project's value. An
	 * override the pack does not accept is marked with why, and is not used.
	 */
	private renderCodeValues(): void {
		void this.refreshCodeValues();
		const page = this.page;
		const values = this.codeValues;
		append(page, $('.sa-props-note.settings-section-note', undefined, localize('settings.codeValuesNote', "The values of the design code {0}. Type a project value to override one; leave the field empty and the code pack's value applies. Every run uses the overrides, and the design report lists them. Each value shows its clause where the pack gives one; values marked generic default are not given by the code pack (SAEngine practice; hover the mark for its source). Grey text in a field is the code pack's value, not an entry.", values?.name ?? this.codeName)));
		if (!CommandsRegistry.getCommand(CODES_VALUES_COMMAND)) {
			append(page, $('.sa-props-note', undefined, localize('settings.codeValuesNoBackend', "The code values are listed when SAEngine's engine runs.")));
			return;
		}
		if (!values) {
			append(page, $('.sa-props-note', undefined, localize('settings.codeValuesLoading', "Reading the code pack...")));
			return;
		}
		if (values.missing) {
			const warning = append(page, $('.settings-source-warning'));
			append(warning, $(`span${ThemeIcon.asCSSSelector(Codicon.warning)}`));
			append(warning, $('span', undefined, localize('settings.codeValuesMissing', "The project's code pack {0} is not installed here: {1} is used until it is.", values.missing, values.name)));
		}
		if (this.codeValuesNotice) {
			const warning = append(page, $('.settings-source-warning', { role: 'alert' }));
			append(warning, $(`span${ThemeIcon.asCSSSelector(Codicon.warning)}`));
			append(warning, $('span', undefined, this.codeValuesNotice));
		}
		const own = codeOverrides(this.document);
		const paths = Object.keys(own).sort();
		const bar = append(page, $('.settings-code-values-bar'));
		append(bar, $('span.sa-frame-label', undefined, localize('settings.codeValuesTable', "Table")));
		// SL-1: the tables by section (structural first), each section's name a heading in the list.
		const tables = values.tables;
		const options: { text: string; description?: string; isDisabled?: boolean }[] = [];
		const optionTable: (string | undefined)[] = [];
		let section: string | undefined;
		for (const t of tables) {
			if (t.section && t.section !== section) {
				section = t.section;
				options.push({ text: `— ${t.section} —`, isDisabled: true });
				optionTable.push(undefined);
			}
			options.push({ text: t.overridden ? `${t.title} •` : t.title, description: t.overridden ? localize('settings.codeValuesTableOverridden', "Has values overridden in this project.") : t.name });
			optionTable.push(t.name);
		}
		const select = this.pageDisposables.add(new SelectBox(
			options, Math.max(0, optionTable.indexOf(this.codeValuesTable)), this.contextViewService, defaultSelectBoxStyles, { ariaLabel: localize('settings.codeValuesTable', "Table") }));
		select.render(append(bar, $('.settings-code-values-table')));
		this.pageDisposables.add(select.onDidSelect(e => {
			const name = optionTable[e.index];
			if (!name) {
				return;
			}
			this.codeValuesTable = name;
			this.codeValuesFilter = '';
			void this.refreshCodeValues();
		}));
		const filter = this.pageDisposables.add(new InputBox(append(bar, $('.settings-code-values-filter')), this.contextViewService, {
			inputBoxStyles: defaultInputBoxStyles,
			placeholder: localize('settings.codeValuesFilter', "Filter by name"),
			ariaLabel: localize('settings.codeValuesFilter', "Filter by name"),
		}));
		filter.value = this.codeValuesFilter;
		const grid = append(page, $('.settings-code-values', { role: 'table', 'aria-label': this.codeValuesTable ?? '' }));
		const fill = () => {
			this.codeValueRows.clear();
			clearNode(grid);
			this.codeValuesHeader(grid);
			const rows = filterCodeValues(values.rows.filter(r => r.table === this.codeValuesTable), this.codeValuesFilter);
			const shown = rows.slice(0, MAX_CODE_VALUE_ROWS);
			let group: string | undefined;
			for (const row of shown) {
				if (row.group && row.group !== group) {
					append(grid, $('.settings-code-values-group', { role: 'row' }, row.group));
				}
				group = row.group;
				this.codeValueRow(grid, row, values.problems.find(p => p.path === row.path)?.message, false, this.codeValueRows);
			}
			if (rows.length > shown.length) {
				append(grid, $('.sa-props-note', undefined, localize('settings.codeValuesMore', "{0} more values: type in the filter to find one.", rows.length - shown.length)));
			} else if (!rows.length) {
				append(grid, $('.sa-props-note', undefined, localize('settings.codeValuesNone', "No values.")));
			}
		};
		this.pageDisposables.add(filter.onDidChange(text => {
			this.codeValuesFilter = text;
			fill();
		}));
		fill();
		// B10-10: the project's overrides below the table, so adding one does not move the row
		// being typed in.
		if (paths.length) {
			append(page, $('.settings-code-values-heading', undefined, localize('settings.codeValuesOverridden', "Overridden in this project")));
			const overridden = append(page, $('.settings-code-values', { role: 'table', 'aria-label': localize('settings.codeValuesOverridden', "Overridden in this project") }));
			this.codeValuesHeader(overridden);
			for (const path of paths) {
				const applied = values.overrides.find(o => o.path === path);
				const problem = values.problems.find(p => p.path === path);
				const listed = values.rows.find(r => r.path === path);
				// SL-3: the pack's value even when the override was refused.
				const packValue = applied?.packValue ?? problem?.packValue ?? listed?.packValue ?? null;
				const row: ICodeValueRow = {
					path, table: path.split(/[.[]/)[0], value: own[path], packValue, overridden: true, generic: false, note: '',
					// R1-16: the name in words whatever table is shown (the backend gives each override's).
					label: applied?.title ?? listed?.label ?? '', description: listed?.description ?? applied?.description ?? '', unit: listed?.unit ?? applied?.unit ?? '', clause: listed?.clause ?? applied?.clause ?? '', group: '',
				};
				this.codeValueRow(overridden, row, problem?.message, true, this.pageDisposables);
			}
		}
	}

	private codeValuesHeader(grid: HTMLElement): void {
		const head = append(grid, $('.settings-code-values-row.header', { role: 'row' }));
		append(head, $('span', { role: 'columnheader' }, localize('settings.codeValuesValue', "Value")));
		append(head, $('span', { role: 'columnheader' }, localize('settings.codeValuesPack', "Code pack")));
		append(head, $('span', { role: 'columnheader' }, localize('settings.codeValuesProject', "This project")));
		append(head, $('span', { role: 'columnheader' }));
	}

	/** One value: its path, the pack's value, a field for the project's (empty: the pack's) and, when overridden, Reset. */
	private codeValueRow(grid: HTMLElement, row: ICodeValueRow, problem: string | undefined, fullPath: boolean, store: DisposableStore): void {
		const document = this.document;
		if (!document) {
			return;
		}
		const own = codeOverrides(document)[row.path];
		const line = append(grid, $('.settings-code-values-row', { role: 'row' }));
		line.classList.toggle('overridden', own !== undefined);
		line.classList.toggle('invalid', !!problem);
		// SL-1: the value's name in words with its unit, the description and the clause under it,
		// the path small (it is what the report and the settings file name).
		const name = append(line, $('span.settings-code-values-path', { role: 'cell' }));
		const path = fullPath ? row.path : row.path.slice(row.table.length + 1);
		if (row.label) {
			append(name, $('span.settings-code-values-label', undefined, row.unit ? `${row.label} (${codeValueUnit(row.unit)})` : row.label));
			append(name, $('span.settings-code-values-key', undefined, path));
		} else {
			name.textContent = path;
		}
		if (row.description || row.clause) {
			const words = [row.description, row.clause ? localize('settings.codeValuesClause', "Clause: {0}", row.clause) : ''].filter(Boolean).join(' ');
			append(name, $('span.settings-code-values-desc', undefined, words));
		}
		if (row.generic && own === undefined) {
			const tag = append(name, $('span.settings-code-values-tag', undefined, localize('settings.codeValuesGeneric', "generic default")));
			store.add(this.hoverService.setupDelayedHover(tag, { content: localize('settings.codeValuesGenericHover', "Not given by {0}: a generic default (SAEngine practice). {1}", this.codeValues?.name ?? this.codeName, row.note) }));
		}
		append(line, $('span.settings-code-values-pack', { role: 'cell' }, formatCodeValue(row.packValue, row.unit)));
		const like: JsonValue = row.packValue ?? own ?? null;
		const cell = append(line, $('.settings-code-values-input', { role: 'cell' }));
		const box = store.add(new InputBox(cell, this.contextViewService, {
			inputBoxStyles: defaultInputBoxStyles,
			ariaLabel: localize('settings.codeValuesInput', "Project value of {0}", row.path),
			placeholder: formatCodeValue(row.packValue, row.unit),
			validationOptions: { validation: text => { const error = parseCodeValue(text, like, row.unit).error; return error ? { content: error, type: MessageType.ERROR } : null; } },
		}));
		// R1-12: text that was not kept stays in its field (with the notice) to be corrected.
		const draft = this.codeValuesDraft?.path === row.path ? this.codeValuesDraft.text : undefined;
		box.value = draft ?? (own === undefined ? '' : formatCodeValue(own, row.unit));
		// No browser autofill list under the field (R1-12).
		box.inputElement.autocomplete = 'off';
		store.add(addDisposableListener(box.inputElement, EventType.CHANGE, () => {
			const parsed = parseCodeValue(box.value, like, row.unit);
			const label = row.label ? `${row.label} (${row.path})` : row.path;
			if (parsed.error) {
				// SL-2: not saved, and said so (not only a red box).
				this.codeValuesNotice = localize('settings.codeValuesNotTyped', "\"{0}\" for {1} was not kept: {2} The code pack's value {3} applies.", box.value.trim(), label, parsed.error, formatCodeValue(row.packValue, row.unit));
				this.codeValuesDraft = { path: row.path, text: box.value };
				this.renderPage();
				return;
			}
			const hadNotice = this.codeValuesNotice !== undefined || this.codeValuesDraft !== undefined;
			this.codeValuesNotice = undefined;
			this.codeValuesDraft = undefined;
			if (this.document === document && setCodeOverride(document, row.path, parsed.value)) {
				this.pendingOverride = parsed.value === undefined ? undefined : { path: row.path, value: parsed.value, label, unit: row.unit };
				this.changed(true);
			} else if (hadNotice) {
				// Cleared after a refused entry: nothing to save, and the notice goes (R1-12).
				this.renderPage();
			}
		}));
		const actions = append(line, $('span.settings-code-values-actions', { role: 'cell' }));
		if (own !== undefined) {
			const reset = store.add(new Button(actions, { ...defaultButtonStyles, secondary: true, title: localize('settings.codeValuesResetHover', "Use the code pack's value again") }));
			reset.label = localize('settings.codeValuesReset', "Reset");
			store.add(reset.onDidClick(() => {
				if (this.document === document && setCodeOverride(document, row.path, undefined)) {
					this.changed(true);
				}
			}));
		}
		if (problem) {
			append(line, $('.settings-code-values-problem', { role: 'alert' }, localize('settings.codeValuesNotUsed', "{0} Not used: the code pack's value applies.", convertText(problem))));
		}
	}

	/**
	 * The Seismic section's read-only summary: "SDC D (zone 2, Z 0.20, SD, occupancy II), I = 1,
	 * special detailing", and when the system is not permitted, why and a switch to one that is.
	 */
	private renderSeismicSummary(): void {
		const cell = this.seismicCell;
		const document = this.document;
		if (!cell || !document) {
			return;
		}
		this.seismicDisposables.clear();
		clearNode(cell);
		const soil = this.sources?.soil;
		const site = isObject(document.site) ? document.site : {};
		const siteClass = soil?.class && site.siteClassSource !== 'entered' ? soil.class : String(site.siteClass);
		// Alpha 9 C5c: another pack than the default sets its own category of the seismic action
		// and detailing when the project is analysed; this editor's preview tables are the default
		// pack's, so it does not show their category, warning or switch here.
		if (chosenPackId(document) !== DEFAULT_CODE_PACK) {
			append(cell, $('span.settings-source-value', undefined, localize('settings.designCategoryOtherPack', "The category of the seismic action, the detailing it asks for and the systems it permits come from {0} when the project is analysed; the design report states them.", this.codeName)));
			return;
		}
		const values = codeValues(document, soil?.class ? { class: soil.class, label: soil.label } : undefined);
		const value = (label: string) => values.find(v => v.label === label);
		const category = designCategory(document, siteClass);
		const occupancy = isObject(document.occupancy) ? document.occupancy : {};
		const detailing = value(localize('code.detailing', "Seismic detailing"));
		append(cell, $('span.settings-source-value', undefined, category
			? localize('settings.designCategorySummary', "SDC {0} (zone {1}, Z {2}, site class {3}, occupancy category {4}), I = {5}; {6} detailing",
				category.sdc, category.zone, value(localize('code.z', "Zone coefficient Z"))?.value ?? '—', siteClass, String(occupancy.category),
				value(localize('code.seismicImportance', "Seismic importance factor I"))?.value ?? '—', detailing?.value ?? '—')
			: localize('settings.designCategoryNone', "needs the zone: choose a location, or enter Z for a custom site")));
		if (detailing?.problem) {
			const warning = append(cell, $('span.settings-source-warning'));
			append(warning, $(`span${ThemeIcon.asCSSSelector(Codicon.warning)}`));
			append(warning, $('span', undefined, detailing.problem));
		}
		if (category?.alternative) {
			const target = DEFAULT_CODE_TABLES.systems[category.alternative];
			const button = this.seismicDisposables.add(new Button(append(cell, $('span.settings-source-action')), { ...defaultButtonStyles, supportIcons: true }));
			button.label = localize('settings.useSystem', "Use {0}", target?.name ?? category.alternative);
			this.seismicDisposables.add(button.onDidClick(() => void this.switchSystem(category.alternative!)));
		}
	}

	private selectSection(id: string): void {
		if (id === this.sectionId && this.page.childElementCount) {
			return;
		}
		this.flush();
		this.sectionId = id;
		this._onDidChangePartSection.fire();
		this.renderNav();
		this.renderPage();
		this.page.scrollTop = 0;
		this.nav.focus();
	}

	private onNavKey(e: StandardKeyboardEvent): void {
		const index = SECTIONS.indexOf(this.section!);
		const next = e.keyCode === KeyCode.DownArrow ? SECTIONS[index + 1] : e.keyCode === KeyCode.UpArrow ? SECTIONS[index - 1]
			: e.keyCode === KeyCode.Home ? SECTIONS[0] : e.keyCode === KeyCode.End ? SECTIONS[SECTIONS.length - 1] : undefined;
		if (next) {
			e.preventDefault();
			this.selectSection(next.id);
		}
	}

	/** Problems whose field lies in `section` (or, for the first section, the file's own). */
	private problemsIn(section: ISettingsSection) {
		return this.problems.filter(p => {
			const key = p.path.split('.')[0];
			return section.keys.includes(key) || (!key && section === SECTIONS[0]);
		});
	}

	/** Code values derived from the settings, in the properties panel; refreshed as fields are typed. */
	private renderValues(): void {
		const panel = this.documentFrame?.properties;
		if (!panel) {
			return;
		}
		this.valuesDisposables.clear();
		clearNode(panel);
		if (!this.document) {
			return;
		}
		// The design code first: which pack, its edition and what it provides itself.
		const pack = this.chosenPack;
		appendPropertyRow(panel, localize('settings.designCode', "Design code"), this.packChoices.find(o => o.id === chosenPackId(this.document))?.label ?? this.codeName);
		if (pack?.edition && pack.edition !== pack.name) {
			appendPropertyRow(panel, localize('settings.edition', "Edition"), pack.edition);
		}
		if (pack?.covers.length) {
			// What the pack provides; each opens the pack on the Packages page, where its tables are.
			const chips = append(panel, $('.settings-code-pack-chips', { 'aria-label': localize('settings.packProvides', "Provides") }));
			for (const label of new Set(pack.covers.map(coverageLabel))) {
				const chip = append(chips, $<HTMLButtonElement>('button.settings-code-pack-chip', { type: 'button' }, label));
				this.valuesDisposables.add(this.hoverService.setupDelayedHover(chip, { content: localize('settings.chipHover', "{0} of {1}: show the pack's tables on the Packages page", label, pack.name) }));
				this.valuesDisposables.add(addDisposableListener(chip, EventType.CLICK, () => void this.commands.executeCommand('saengine.codePacks.show')));
			}
		}
		// Alpha 9 C26: a pack whose values were not checked against the printed code says so.
		if (pack?.verification?.status === 'unverified') {
			append(panel, $('.sa-props-note.settings-values-problem', undefined, localize('settings.packUnverified', "{0}: values not yet verified against the printed code (see its VERIFY.md on the Packages page).", pack.name)));
		}
		const soil = this.sources?.soil;
		// Alpha 9 C26: the preview rows below are the default pack's tables (BNBC 2020 table
		// numbers); under another pack its own values apply when the project is analysed.
		if (chosenPackId(this.document) !== DEFAULT_CODE_PACK) {
			append(panel, $('.sa-props-note', undefined, localize('settings.valuesOwnPack', "The site, seismic and wind values of {0} are worked out from its own tables when the project is analysed; the analysis summary and the design report state them.", this.codeName)));
			return;
		}
		const table = append(panel, $('.settings-values', { role: 'table', 'aria-label': localize('settings.codeValues', "Code Values") }));
		const problems: string[] = [];
		for (const value of codeValues(this.document, soil?.class ? { class: soil.class, label: soil.label } : undefined)) {
			const row = append(table, $('.sa-props-row', { role: 'row' }));
			append(row, $('span.name', { role: 'cell' }, value.label));
			const cell = append(row, $('span.value', { role: 'cell' }));
			if (value.problem) {
				row.classList.add('problem');
				append(cell, $(`span${ThemeIcon.asCSSSelector(Codicon.warning)}`));
				problems.push(value.problem);
			}
			append(cell, $('span', undefined, value.value));
			if (value.overridden) {
				row.classList.add('overridden');
			}
			// Where the value comes from, on hover: what it stands for, the table, or that it was overridden.
			const source = value.overridden ? localize('settings.overriddenSource', "Overridden in the settings ({0} gives it in {1}).", DEFAULT_CODE_TABLES.edition, value.source) : localize('settings.source', "{0}, {1}", DEFAULT_CODE_TABLES.edition, value.source);
			const content = [value.detail ? `${value.value}: ${value.detail}` : undefined, source, value.problem].filter(Boolean).join('\n');
			this.valuesDisposables.add(this.hoverService.setupDelayedHover(row, { content }));
			if (value.overridden) {
				append(cell, $('span.settings-overridden', { 'aria-label': localize('settings.overridden', "overridden") }, '*'));
			}
		}
		// A system the Seismic Design Category does not permit: say so and offer the switch.
		const site = isObject(this.document.site) ? this.document.site : {};
		const category = designCategory(this.document, soil?.class && site.siteClassSource !== 'entered' ? soil.class : String(site.siteClass));
		// Alpha 9 C5c: the default pack's category warnings and system switch only under it.
		const defaultPack = chosenPackId(this.document) === DEFAULT_CODE_PACK;
		if (problems.length && defaultPack) {
			append(panel, $('.sa-props-note.settings-values-problem', { role: 'alert' }, problems.join(' ')));
		}
		if (category?.alternative && defaultPack) {
			const target = DEFAULT_CODE_TABLES.systems[category.alternative];
			const button = this.valuesDisposables.add(new Button(append(panel, $('.settings-values-action')), { ...defaultButtonStyles, supportIcons: true }));
			button.label = localize('settings.switchSystem', "Switch to {0}", target?.name ?? category.alternative);
			this.valuesDisposables.add(button.onDidClick(() => void this.switchSystem(category.alternative!)));
		}
		append(panel, $('.sa-props-note', undefined, localize('settings.valuesNote', "From the {0} tables for the site, occupancy and structural system. * overridden in the settings. Hover a value for its source.", DEFAULT_CODE_TABLES.edition)));
	}

	protected renderProblems(): void {
		this.renderSectionProblems();
		this.renderNav();
		this.renderValues();
		this.renderStatus();
	}

	/** The selected section's problems, quietly above its form (without rebuilding it). */
	private renderSectionProblems(): void {
		const box = this.problemBox;
		const section = this.section;
		if (!box || !section) {
			return;
		}
		clearNode(box);
		const problems = this.problemsIn(section);
		box.classList.toggle('visible', problems.length > 0);
		for (const problem of problems) {
			const row = append(box, $('.library-problem'));
			append(row, $(`span${ThemeIcon.asCSSSelector(Codicon.warning)}`));
			const field = problem.path ? `${problem.path.split('.').filter(p => !/^\d+$/.test(p)).map(humanize).join(' › ')}: ` : '';
			append(row, $('span', undefined, `${field}${problem.message}`));
		}
	}

	private readonly checksScheduler = this._register(new RunOnceScheduler(() => void this.reportChecks(), 500));

	/**
	 * The settings' problems for the part list (`02 Project Settings/checks.json`): the checks of
	 * the saved file and a structural system the Seismic Design Category does not permit, so the
	 * part is not "done" while any is open. Unsaved edits are not reported (the counts must match
	 * the saved file the stamps are taken from).
	 */
	private async reportChecks(): Promise<void> {
		const document = this.document;
		const resource = this.resource;
		if (!document || !resource || this.textFiles.isDirty(resource)) {
			return;
		}
		const items: IPartCheckItem[] = this.problems.map(p => ({ severity: 'error', message: p.message, ...(p.path ? { where: p.path } : {}) }));
		const soil = this.sources?.soil;
		// Alpha 9 C26: the default pack's system check only under it (its tables, its categories).
		const system = chosenPackId(document) === DEFAULT_CODE_PACK ? codeValues(document, soil?.class ? { class: soil.class, label: soil.label } : undefined).find(v => v.problem) : undefined;
		if (system?.problem && !this.problems.some(p => p.path.startsWith('seismic'))) {
			items.push({ severity: 'error', message: system.problem, where: 'seismic.system' });
		}
		await this.partStatus.reportChecks('settings', { problems: items.length, items }, ['settings', 'soil']);
	}

	/** The status line: problems when there are any, otherwise what the settings are for. */
	private renderStatus(): void {
		const frame = this.documentFrame;
		if (!frame || !this.document) {
			return;
		}
		this.checksScheduler.schedule();
		if (this.problems.length) {
			const first = this.problems[0];
			const section = SECTIONS.find(s => this.problemsIn(s).includes(first));
			frame.setStatus({
				severity: 'warning',
				text: this.problems.length === 1
					? localize('settings.oneProblem', "1 problem: {0}", first.message)
					: localize('settings.problems', "{0} problems. {1}", this.problems.length, first.message),
				link: section && section !== this.section ? { label: localize('settings.showProblem', "Show"), run: () => this.selectSection(section.id) } : undefined,
			});
			return;
		}
		const resource = this.resource;
		if (resource && this.textFiles.isDirty(resource)) {
			// Run All and the other parts read the saved file: make the unsaved edits hard to miss.
			frame.setStatus({
				severity: 'warning',
				text: localize('settings.unsaved', "Unsaved changes: the analysis and the other parts read the saved settings."),
				link: { label: localize('settings.save', "Save"), run: () => void this.textFiles.save(resource) },
			});
			return;
		}
		frame.setStatus({ text: localize('settings.status', "{0} governs; every code value can be overridden. Read by the floor plan, the building model and the analysis.", this.codeName) });
	}
}

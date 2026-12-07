/*---------------------------------------------------------------------------------------------
 *  Copyright (c) SAEngine contributors. All rights reserved.
 *  Licensed under the AGPL-3.0-only license. See LICENSE in the repository root for license information.
 *--------------------------------------------------------------------------------------------*/

import { $, addDisposableListener, append, EventType } from '../../../../base/browser/dom.js';
import { DisposableStore } from '../../../../base/common/lifecycle.js';
import { localize } from '../../../../nls.js';
import { ICommandService } from '../../../../platform/commands/common/commands.js';
import { formatNumber, ISoilReport } from './soilDocument.js';
import { niceStep, svg } from './soilLog.js';

/** The engine's equivalent-linear 1D site response (`soil/siteResponse`), registered in electron-browser. */
export const SOIL_SITE_RESPONSE_COMMAND = 'saengine.soil.runSiteResponse';

interface ISiteResponseCheck {
	readonly id: string;
	readonly label: string;
	readonly value: string;
	readonly limit: string;
	readonly status: 'pass' | 'warn' | 'fail';
	readonly detail: string;
}

interface ISiteResponseRow {
	readonly midM: number;
	readonly soilType: string;
	readonly vsInitial: number;
	readonly vsSource: string;
	readonly gRatio: number;
	readonly dampingPct: number;
	readonly peakStrainPct: number;
	readonly pgaG: number;
	readonly maxStressKpa: number;
}

/** What `soil/siteResponse` returns (see `saengine.soil.site_response.run_site_response`). */
export interface ISiteResponseResult {
	readonly problems?: readonly string[];
	readonly borehole: string;
	readonly boreholes: readonly string[];
	readonly curveSet: string;
	readonly curveSets: readonly { readonly id: string; readonly label: string }[];
	readonly motionSource: string;
	readonly columnDepthM: number;
	readonly vs30: number;
	readonly fundamentalPeriodS: number;
	readonly bedrock: { readonly vs: number; readonly unitWeight: number; readonly dampingPct: number };
	readonly summary: {
		readonly inputPgaG: number;
		readonly surfacePgaG: number;
		readonly pgaAmplification: number;
		readonly shortPeriodAmplification: number;
		readonly longPeriodAmplification: number;
		readonly shortPeriodRange: readonly number[];
		readonly longPeriodRange: readonly number[];
		readonly maxPeakStrainPct: number;
		readonly maxShearStressKpa: number;
		readonly motionCount: number;
		readonly iterations: number;
		readonly converged: boolean;
	};
	readonly periods: readonly number[];
	readonly meanSurfaceSpectrum: readonly number[];
	readonly meanInputSpectrum: readonly number[];
	readonly amplification: readonly number[];
	readonly codeSiteClass: string | null;
	readonly codeSpectrum: readonly number[] | null;
	readonly transferFunction: { readonly frequenciesHz: readonly number[]; readonly amplitude: readonly number[] };
	readonly profile: readonly ISiteResponseRow[];
	readonly checks: readonly ISiteResponseCheck[];
	readonly clause: string;
	readonly notes: readonly string[];
}

/** The inputs and the last answer of the site response section, kept by the editor across renders. */
export interface ISiteResponseState {
	borehole: string;
	curveSet: string;
	bedrockVs: number | undefined;
	motionSource: 'auto' | 'project' | 'synthetic';
	maxIterations: number;
	running: boolean;
	result: ISiteResponseResult | undefined;
	error: string | undefined;
}

export function newSiteResponseState(): ISiteResponseState {
	return { borehole: '', curveSet: '', bedrockVs: undefined, motionSource: 'auto', maxIterations: 15, running: false, result: undefined, error: undefined };
}

export interface ISiteResponseOptions {
	readonly report: ISoilReport;
	readonly state: ISiteResponseState;
	readonly width: number;
	readonly disposables: DisposableStore;
	readonly commandService: ICommandService;
	/** The soil report and the project settings as text, for the engine. */
	request(): { soilText: string; settingsText: string | undefined };
	rerender(): void;
}

/** Runs the analysis with the section's inputs and re-renders with the answer. */
export async function runSiteResponse(options: Pick<ISiteResponseOptions, 'state' | 'commandService' | 'request' | 'rerender'>): Promise<void> {
	const { state } = options;
	if (state.running) {
		return;
	}
	state.running = true;
	state.error = undefined;
	options.rerender();
	try {
		const answer = await options.commandService.executeCommand<ISiteResponseResult>(SOIL_SITE_RESPONSE_COMMAND, {
			...options.request(),
			borehole: state.borehole || undefined,
			curveSet: state.curveSet || undefined,
			bedrockVs: state.bedrockVs,
			motionSource: state.motionSource,
			maxIterations: state.maxIterations,
		});
		if (!answer) {
			state.error = localize('soil.sr.noAnswer', "The backend gave no answer.");
		} else if (answer.problems?.length) {
			state.error = answer.problems.join(' ');
		} else {
			state.result = answer;
		}
	} catch (e) {
		state.error = e instanceof Error ? e.message : String(e);
	} finally {
		state.running = false;
		options.rerender();
	}
}

/** The "Site response" section of the Strata view: inputs, Run, and the spectra and profiles. */
export function renderSiteResponse(container: HTMLElement, options: ISiteResponseOptions): void {
	const { state, disposables, report } = options;
	const section = append(container, $('.soil-section.soil-site-response'));
	const heading = append(section, $('.soil-section-heading'));
	append(heading, $('span.soil-section-title', undefined, localize('soil.sr.title', "Site response")));
	append(section, $('p.soil-note', undefined, localize('soil.sr.about', "Equivalent-linear 1D analysis of the soil column of a borehole on elastic rock, in the frequency domain: the surface spectrum, the amplification and the profiles of strain, acceleration and shear stress, for site classes that need a site-specific study.")));

	const inputs = append(section, $('.soil-sr-inputs'));
	const field = (label: string) => {
		const row = append(inputs, $('label.soil-prop-row'));
		append(row, $('span.label', undefined, label));
		return row;
	};

	const boreholes = report.boreholes.map(b => b.id);
	const bhSelect = append(field(localize('soil.sr.borehole', "Borehole")), $<HTMLSelectElement>('select'));
	append(bhSelect, $<HTMLOptionElement>('option', { value: '' }, localize('soil.sr.governing', "Governing (softest)")));
	for (const id of boreholes) {
		const option = append(bhSelect, $<HTMLOptionElement>('option', { value: id }, id));
		option.selected = id === state.borehole;
	}
	disposables.add(addDisposableListener(bhSelect, EventType.CHANGE, () => { state.borehole = bhSelect.value; }));

	const curveSelect = append(field(localize('soil.sr.curves', "Modulus reduction and damping curves")), $<HTMLSelectElement>('select'));
	const curveSets = state.result?.curveSets ?? [];
	append(curveSelect, $<HTMLOptionElement>('option', { value: '' }, localize('soil.sr.packCurves', "The code pack's default")));
	for (const set of curveSets.length ? curveSets : [{ id: 'darendeli', label: 'Darendeli' }, { id: 'vuceticDobry', label: 'Vucetic-Dobry' }]) {
		const option = append(curveSelect, $<HTMLOptionElement>('option', { value: set.id }, set.label));
		option.selected = set.id === state.curveSet;
	}
	disposables.add(addDisposableListener(curveSelect, EventType.CHANGE, () => { state.curveSet = curveSelect.value; }));

	const vsInput = append(field(localize('soil.sr.rockVs', "Bedrock Vs [m/s] (empty: the pack's)")), $<HTMLInputElement>('input', { type: 'number', min: '300', step: '10' }));
	vsInput.value = state.bedrockVs !== undefined ? String(state.bedrockVs) : '';
	disposables.add(addDisposableListener(vsInput, EventType.CHANGE, () => {
		const v = Number(vsInput.value);
		state.bedrockVs = vsInput.value.trim() && v > 0 ? v : undefined;
	}));

	const motionSelect = append(field(localize('soil.sr.motions', "Input motions (rock outcrop)")), $<HTMLSelectElement>('select'));
	const motionChoices: [ISiteResponseState['motionSource'], string][] = [
		['auto', localize('soil.sr.auto', "Project time histories, else spectrum-compatible")],
		['project', localize('soil.sr.project', "Project time histories")],
		['synthetic', localize('soil.sr.synthetic', "Spectrum-compatible (matched to the rock spectrum)")],
	];
	for (const [value, label] of motionChoices) {
		const option = append(motionSelect, $<HTMLOptionElement>('option', { value }, label));
		option.selected = value === state.motionSource;
	}
	disposables.add(addDisposableListener(motionSelect, EventType.CHANGE, () => { state.motionSource = motionSelect.value as ISiteResponseState['motionSource']; }));

	const iterInput = append(field(localize('soil.sr.iterations', "Maximum iterations")), $<HTMLInputElement>('input', { type: 'number', min: '1', max: '100', step: '1' }));
	iterInput.value = String(state.maxIterations);
	disposables.add(addDisposableListener(iterInput, EventType.CHANGE, () => { state.maxIterations = Math.max(1, Math.round(Number(iterInput.value) || 15)); }));

	const run = append(section, $<HTMLButtonElement>('button.soil-link', { type: 'button', disabled: state.running || !boreholes.length ? 'true' : undefined }, state.running
		? localize('soil.sr.running', "Running the site response...")
		: localize('soil.sr.run', "Run Site Response")));
	disposables.add(addDisposableListener(run, EventType.CLICK, () => { void runSiteResponse(options); }));

	if (state.error) {
		append(section, $('p.soil-note.warning', undefined, state.error));
	}
	const result = state.result;
	if (!result) {
		return;
	}
	renderResult(section, result, options.width);
}

function renderResult(section: HTMLElement, r: ISiteResponseResult, width: number): void {
	const s = r.summary;
	const rows = append(section, $('.soil-sr-summary'));
	const row = (label: string, value: string) => {
		const line = append(rows, $('.soil-prop-row'));
		append(line, $('span.label', undefined, label));
		append(line, $('span.value', undefined, value));
	};
	row(localize('soil.sr.column', "Column"), localize('soil.sr.columnValue', "{0}: {1} m, Vs30 {2} m/s, T0 = 4ΣH/Vs = {3} s; rock Vs {4} m/s", r.borehole, formatNumber(r.columnDepthM, 1), formatNumber(r.vs30, 0), formatNumber(r.fundamentalPeriodS, 2), formatNumber(r.bedrock.vs, 0)));
	row(localize('soil.sr.pga', "PGA, input to surface"), localize('soil.sr.pgaValue', "{0} g to {1} g (× {2})", formatNumber(s.inputPgaG, 3), formatNumber(s.surfacePgaG, 3), formatNumber(s.pgaAmplification, 2)));
	row(localize('soil.sr.amp', "Mean amplification"), localize('soil.sr.ampValue', "{0} at {1}-{2} s, {3} at {4}-{5} s", formatNumber(s.shortPeriodAmplification, 2), s.shortPeriodRange[0], s.shortPeriodRange[1], formatNumber(s.longPeriodAmplification, 2), s.longPeriodRange[0], s.longPeriodRange[1]));
	row(localize('soil.sr.motionsUsed', "Motions"), localize('soil.sr.motionsValue', "{0} ({1}); {2} iterations, {3}", s.motionCount, r.motionSource === 'project' ? localize('soil.sr.fromProject', "project time histories") : localize('soil.sr.fromSynthetic', "spectrum-compatible"), s.iterations, s.converged ? localize('soil.sr.converged', "converged") : localize('soil.sr.notConverged', "not converged")));

	for (const check of r.checks) {
		const line = append(rows, $(`.soil-prop-row.soil-sr-check.${check.status}`));
		append(line, $('span.label', undefined, check.label));
		append(line, $('span.value', undefined, `${check.value} (${check.limit})`));
		line.title = check.detail;
	}

	const chartWidth = Math.max(320, Math.min(640, width - 48));
	const spectra = append(section, $('.soil-sr-chart'));
	append(spectra, $('.soil-sr-chart-title', undefined, localize('soil.sr.spectra', "Response spectra, 5 % damping [g]")));
	const series: ISeries[] = [
		{ name: localize('soil.sr.surface', "Surface (mean)"), xs: r.periods, ys: r.meanSurfaceSpectrum, cls: 'surface' },
		{ name: localize('soil.sr.input', "Rock outcrop (mean)"), xs: r.periods, ys: r.meanInputSpectrum, cls: 'input' },
	];
	if (r.codeSpectrum) {
		series.push({ name: localize('soil.sr.code', "Design spectrum, class {0}", r.codeSiteClass ?? ''), xs: r.periods, ys: r.codeSpectrum, cls: 'code' });
	}
	lineChart(spectra, chartWidth, series, localize('soil.sr.period', "Period [s]"), true);

	const amp = append(section, $('.soil-sr-chart'));
	append(amp, $('.soil-sr-chart-title', undefined, localize('soil.sr.ampTitle', "Amplification: surface / rock outcrop spectrum")));
	lineChart(amp, chartWidth, [{ name: localize('soil.sr.ampSeries', "Amplification"), xs: r.periods, ys: r.amplification, cls: 'surface' }], localize('soil.sr.period', "Period [s]"), true);

	const tf = append(section, $('.soil-sr-chart'));
	append(tf, $('.soil-sr-chart-title', undefined, localize('soil.sr.tfTitle', "Transfer function |H(f)|, surface / rock outcrop")));
	lineChart(tf, chartWidth, [{ name: '|H|', xs: r.transferFunction.frequenciesHz, ys: r.transferFunction.amplitude, cls: 'surface' }], localize('soil.sr.frequency', "Frequency [Hz]"), false);

	const profiles = append(section, $('.soil-sr-profiles'));
	const depths = r.profile.map(p => p.midM);
	const profileWidth = Math.max(150, Math.min(220, (chartWidth - 16) / 3));
	profileChart(profiles, profileWidth, depths, r.profile.map(p => p.peakStrainPct), localize('soil.sr.strain', "Peak shear strain [%]"));
	profileChart(profiles, profileWidth, depths, r.profile.map(p => p.pgaG), localize('soil.sr.pgaProfile', "PGA [g]"));
	profileChart(profiles, profileWidth, depths, r.profile.map(p => p.maxStressKpa), localize('soil.sr.stress', "Max shear stress [kPa]"));

	const table = append(section, $('table.soil-sr-table'));
	const head = append(table, $('tr'));
	for (const label of [
		localize('soil.sr.depth', "Depth [m]"), localize('soil.sr.type', "Soil"), localize('soil.sr.vs', "Vs [m/s]"),
		localize('soil.sr.g', "G/Gmax"), localize('soil.sr.xi', "ξ [%]"), localize('soil.sr.gamma', "γ [%]"),
		localize('soil.sr.a', "PGA [g]"), localize('soil.sr.tau', "τ [kPa]"),
	]) {
		append(head, $('th', undefined, label));
	}
	for (const p of r.profile) {
		const line = append(table, $('tr'));
		line.title = p.vsSource;
		for (const text of [formatNumber(p.midM, 2), p.soilType, formatNumber(p.vsInitial, 0), formatNumber(p.gRatio, 3), formatNumber(p.dampingPct, 1), formatNumber(p.peakStrainPct, 4), formatNumber(p.pgaG, 3), formatNumber(p.maxStressKpa, 1)]) {
			append(line, $('td', undefined, text));
		}
	}
	for (const note of r.notes) {
		append(section, $('p.soil-note', undefined, note));
	}
	if (r.clause) {
		append(section, $('p.soil-note', undefined, localize('soil.sr.clause', "Basis: {0}", r.clause)));
	}
}

interface ISeries {
	readonly name: string;
	readonly xs: readonly number[];
	readonly ys: readonly number[];
	readonly cls: string;
}

/** A line chart, the x axis logarithmic when `logX`. */
function lineChart(parent: HTMLElement, width: number, series: readonly ISeries[], xLabel: string, logX: boolean): void {
	const height = 200, left = 44, right = 12, top = 10, bottom = 34;
	const root = svg(parent, 'svg', { width, height, class: 'soil-sr-svg' });
	const allX = series.flatMap(s => s.xs).filter(x => x > 0);
	const allY = series.flatMap(s => s.ys).filter(y => Number.isFinite(y));
	if (!allX.length || !allY.length) {
		return;
	}
	const fx = logX ? Math.log10 : (x: number) => x;
	const x0 = fx(Math.min(...allX)), x1 = fx(Math.max(...allX));
	const yMax = Math.max(...allY) * 1.05 || 1;
	const px = (x: number) => left + (fx(x) - x0) / Math.max(x1 - x0, 1e-9) * (width - left - right);
	const py = (y: number) => top + (1 - y / yMax) * (height - top - bottom);
	const step = niceStep(yMax, 4);
	for (let y = 0; y <= yMax + 1e-9; y += step) {
		svg(root, 'line', { x1: left, x2: width - right, y1: py(y), y2: py(y), class: 'soil-sr-grid' });
		svg(root, 'text', { x: left - 4, y: py(y) + 4, 'text-anchor': 'end', class: 'soil-sr-tick' }, formatNumber(y, step < 1 ? 2 : 0));
	}
	const ticks = logX ? [0.02, 0.05, 0.1, 0.2, 0.5, 1, 2, 4].filter(t => t >= Math.min(...allX) && t <= Math.max(...allX)) : niceTicks(Math.min(...allX), Math.max(...allX));
	for (const t of ticks) {
		svg(root, 'text', { x: px(t), y: height - bottom + 14, 'text-anchor': 'middle', class: 'soil-sr-tick' }, String(t));
	}
	svg(root, 'text', { x: (left + width - right) / 2, y: height - 4, 'text-anchor': 'middle', class: 'soil-sr-tick' }, xLabel);
	for (const s of series) {
		const d = s.xs.map((x, i) => `${i ? 'L' : 'M'}${px(x).toFixed(1)} ${py(s.ys[i]).toFixed(1)}`).join('');
		svg(root, 'path', { d, class: `soil-sr-line ${s.cls}` });
	}
	const legend = append(parent, $('.soil-sr-legend'));
	for (const s of series) {
		append(legend, $(`span.soil-sr-key.${s.cls}`, undefined, s.name));
	}
}

function niceTicks(lo: number, hi: number): number[] {
	const step = niceStep(hi - lo, 5);
	const out: number[] = [];
	for (let t = Math.ceil(lo / step) * step; t <= hi + 1e-9; t += step) {
		out.push(Number(t.toFixed(6)));
	}
	return out;
}

/** A profile against depth (down), as steps through the sublayer midpoints. */
function profileChart(parent: HTMLElement, width: number, depths: readonly number[], values: readonly number[], title: string): void {
	const box = append(parent, $('.soil-sr-profile'));
	append(box, $('.soil-sr-chart-title', undefined, title));
	const height = 240, left = 34, right = 8, top = 8, bottom = 22;
	const root = svg(box, 'svg', { width, height, class: 'soil-sr-svg' });
	if (!depths.length) {
		return;
	}
	const zMax = Math.max(...depths) * 1.05 || 1;
	const vMax = Math.max(...values) * 1.1 || 1;
	const px = (v: number) => left + v / vMax * (width - left - right);
	const pz = (z: number) => top + z / zMax * (height - top - bottom);
	const zStep = niceStep(zMax, 5);
	for (let z = 0; z <= zMax + 1e-9; z += zStep) {
		svg(root, 'line', { x1: left, x2: width - right, y1: pz(z), y2: pz(z), class: 'soil-sr-grid' });
		svg(root, 'text', { x: left - 4, y: pz(z) + 4, 'text-anchor': 'end', class: 'soil-sr-tick' }, formatNumber(z, 0));
	}
	const vStep = niceStep(vMax, 3);
	for (let v = 0; v <= vMax + 1e-9; v += vStep) {
		svg(root, 'text', { x: px(v), y: height - 6, 'text-anchor': 'middle', class: 'soil-sr-tick' }, formatNumber(v, vStep < 0.01 ? 3 : vStep < 1 ? 2 : 0));
	}
	const d = depths.map((z, i) => `${i ? 'L' : 'M'}${px(values[i]).toFixed(1)} ${pz(z).toFixed(1)}`).join('');
	svg(root, 'path', { d, class: 'soil-sr-line surface' });
}

/*---------------------------------------------------------------------------------------------
 *  Copyright (c) SAEngine contributors. All rights reserved.
 *  Licensed under the AGPL-3.0-only license. See LICENSE in the repository root for license information.
 *--------------------------------------------------------------------------------------------*/

/*
 * Post-tensioned slab time-step long-term losses and automatic tendon layout:
 * command ids, RPC payloads and plain formatting helpers (no DOM, no design code names).
 */

import { localize } from '../../../../nls.js';

/** Propose banded and distributed tendon groups for a slab from the building model. */
export const FEM_PT_PROPOSE_LAYOUT_COMMAND = 'saengine.fem.ptProposeLayout';
/** Apply proposed tendon groups into 06 BIM/bim.json. */
export const FEM_PT_APPLY_LAYOUT_COMMAND = 'saengine.fem.ptApplyLayout';
/** Update Project Settings PT loss method and time-dependent inputs. */
export const FEM_PT_UPDATE_SETTINGS_COMMAND = 'saengine.fem.ptUpdateSettings';

export interface IFemPrestressLossBreakdown {
	readonly creep: number;
	readonly shrinkage: number;
	readonly relaxation: number;
	readonly total: number;
}

export interface IFemPrestressTimeStepAge {
	readonly ageDays: number;
	readonly label: string;
	readonly creep: number;
	readonly shrinkage: number;
	readonly relaxation: number;
	readonly total: number;
}

export interface IFemPrestressGroup {
	readonly id: string;
	readonly direction: string;
	readonly layout: string;
	readonly strands: number;
	readonly entered: number | null;
	readonly used: number;
	readonly lump: IFemPrestressLossBreakdown | null;
	readonly lumpTotal: number | null;
	readonly timeStep: {
		readonly chi: number;
		readonly steps: number;
		readonly stages: readonly (readonly [number, number])[];
		readonly finalTotal: number;
		readonly diffVsLump: number | null;
		readonly ages: readonly IFemPrestressTimeStepAge[];
	} | null;
}

export interface IFemSlabPrestress {
	readonly lossMethod: 'lump' | 'timeStep';
	readonly relativeHumidity: number;
	readonly volumeSurfaceRatio: number;
	readonly relaxationClass: 'low' | 'normal';
	readonly groups: readonly IFemPrestressGroup[];
}

export interface IFemPtSpanProposal {
	readonly group: string;
	readonly layout: string;
	readonly direction: string;
	readonly stripWidth: number;
	readonly bandWidth: number | null;
	readonly spanIndex: number;
	readonly start: number;
	readonly end: number;
	readonly length: number;
	readonly drape: number;
	readonly wBal: number;
	readonly forceReq: number;
	readonly forceEff: number;
	readonly strands: number;
	readonly precompression: number;
	readonly utilisation: number;
	readonly ok: boolean;
	readonly note: string;
}

export interface IFemPtLayoutProposal {
	readonly error?: string;
	readonly slabId?: string;
	readonly thickness?: number;
	readonly bandedDirection?: string;
	readonly bandWidth?: number;
	readonly minPrecompression?: number;
	readonly maxPrecompression?: number;
	readonly groups?: number;
	readonly totalStrands?: number;
	readonly ok?: boolean;
	readonly minFpc?: number;
	readonly maxFpc?: number;
	readonly tendons?: readonly object[];
	readonly spans?: readonly IFemPtSpanProposal[];
	readonly notes?: readonly string[];
}

export interface IFemPtLayoutInputs {
	balancedShare: string;
	targetPrecompression: string;
	cover: string;
}

export interface IFemPtApplyResult {
	readonly error?: string;
	readonly bimText?: string;
	readonly count?: number;
}

export interface IFemPtUpdateSettingsResult {
	readonly error?: string;
	readonly settingsText?: string;
}

export function formatLossDiff(diff: number | null | undefined): string {
	if (diff === null || diff === undefined) {
		return '—';
	}
	const sign = diff > 0 ? '+' : '';
	return `${sign}${diff.toFixed(0)}`;
}

export function describeLayoutSummary(proposal: IFemPtLayoutProposal): string {
	if (proposal.error) {
		return proposal.error;
	}
	return localize(
		'femPt.proposalSummary',
		"{0} groups, {1} strands total, banded along {2}, fpc {3}–{4} MPa ({5})",
		proposal.groups ?? 0,
		proposal.totalStrands ?? 0,
		proposal.bandedDirection ?? '',
		(proposal.minFpc ?? 0).toFixed(2),
		(proposal.maxFpc ?? 0).toFixed(2),
		proposal.ok ? localize('femPt.ok', "within limits") : localize('femPt.checkFails', "outside limits"),
	);
}

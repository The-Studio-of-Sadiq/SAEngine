/*---------------------------------------------------------------------------------------------
 *  Copyright (c) SAEngine contributors. All rights reserved.
 *  Licensed under the AGPL-3.0-only license. See LICENSE in the repository root for license information.
 *--------------------------------------------------------------------------------------------*/

import './media/saengineTokens.css';
import './media/engineDataPanel.css';
import { $, addDisposableListener, append, clearNode, Dimension, EventType } from '../../../../base/browser/dom.js';
import { Button } from '../../../../base/browser/ui/button/button.js';
import { Action, IAction } from '../../../../base/common/actions.js';
import { CancellationToken } from '../../../../base/common/cancellation.js';
import { Codicon } from '../../../../base/common/codicons.js';
import { safeIntl } from '../../../../base/common/date.js';
import { DisposableStore } from '../../../../base/common/lifecycle.js';
import { basename } from '../../../../base/common/resources.js';
import { ThemeIcon } from '../../../../base/common/themables.js';
import { URI } from '../../../../base/common/uri.js';
import { VSBuffer } from '../../../../base/common/buffer.js';
import { localize } from '../../../../nls.js';
import { ICommandService } from '../../../../platform/commands/common/commands.js';
import { IFileDialogService } from '../../../../platform/dialogs/common/dialogs.js';
import { IEditorOptions } from '../../../../platform/editor/common/editor.js';
import { IFileService } from '../../../../platform/files/common/files.js';
import { IInstantiationService } from '../../../../platform/instantiation/common/instantiation.js';
import { INotificationService } from '../../../../platform/notification/common/notification.js';
import { IOpenerService } from '../../../../platform/opener/common/opener.js';
import { IStorageService } from '../../../../platform/storage/common/storage.js';
import { ITelemetryService } from '../../../../platform/telemetry/common/telemetry.js';
import { defaultButtonStyles } from '../../../../platform/theme/browser/defaultStyles.js';
import { IThemeService } from '../../../../platform/theme/common/themeService.js';
import { csvText } from '../../../../platform/saengine/common/csv.js';
import { EditorPane } from '../../../browser/parts/editor/editorPane.js';
import { IEditorOpenContext } from '../../../common/editor.js';
import { IEditorGroup } from '../../../services/editor/common/editorGroupsService.js';
import { IEditorService } from '../../../services/editor/common/editorService.js';
import { ISaengineActionsService } from '../../../services/saengineProject/common/saengineActions.js';
import { ISaengineModelSelectionService, MemberGroup } from '../../../services/saengineProject/common/modelSelection.js';
import { ISaengineProjectService } from '../../../services/saengineProject/common/saengineProject.js';
import { appendPropertyHeading, appendPropertyNote, appendPropertyRow, EditorFrame } from './editorFrame.js';
import { EngineDataPanelInput } from './engineDataPanelInput.js';
import {
	DataPanelRow,
	DataPanelValues,
	formatCell,
	getEngineDataPanel,
	IDataPanelAction,
	IDataPanelApplied,
	IDataPanelBinding,
	IDataPanelContext,
	IDataPanelField,
	IDataPanelFieldOption,
	IDataPanelResult,
	IDataPanelTable,
	IEngineDataPanelDescriptor,
	statusTone,
	toCsvRows,
} from './engineDataPanelRegistry.js';

const collator = safeIntl.Collator(undefined, { numeric: true, sensitivity: 'base' });
/** More rows than this make the window slow; the table then says how many there are. */
const MAX_DRAWN_ROWS = 5000;

let uniqueControlId = 0;

/** This panel in the shared selection, so it ignores its own changes. */
const SELECTION_SOURCE = 'dataPanel';

/**
 * Reusable EditorFrame-based results & data panel editor shared by U3 feature panels: renders
 * optional parameter inputs, Run/Recompute & Export CSV toolbar actions, metric cards, filterable
 * multi-tab sortable tables and a row/notes Properties side panel.
 */
export class EngineDataPanelEditor extends EditorPane {

	static readonly ID = EngineDataPanelInput.EDITOR_ID;

	private frame!: EditorFrame;
	private host!: HTMLElement;
	private readonly bodyStore = this._register(new DisposableStore());
	private readonly fieldStore = this._register(new DisposableStore());

	private descriptor: IEngineDataPanelDescriptor | undefined;
	private values: DataPanelValues = {};
	private dynamicOptions: { [key: string]: readonly IDataPanelFieldOption[] } = {};
	private result: IDataPanelResult | undefined;
	/** What the main action of the shown result changed in the model. */
	private applied: IDataPanelApplied | undefined;
	private activeTableId: string | undefined;
	private selectedRow: DataPanelRow | undefined;
	private filterText = '';
	private busy = false;
	private runSequence = 0;
	/** What the model filled in, and the fields the engineer typed over (never replaced). */
	private binding: IDataPanelBinding | undefined;
	private readonly typed = new Set<string>();
	private bindSequence = 0;
	/** The inputs changed since the results shown were worked out. */
	private outdated = false;
	/** Issue #406: the ticked rows of each checkable table (by `checkable.key`), kept between renders. */
	private readonly checked = new Map<string, Set<string>>();

	private outdatedBanner: HTMLElement | undefined;
	private runAction!: Action;
	private cancelAction!: Action;
	private exportCsvAction!: Action;

	constructor(
		group: IEditorGroup,
		@ITelemetryService telemetryService: ITelemetryService,
		@IThemeService themeService: IThemeService,
		@IStorageService storageService: IStorageService,
		@IInstantiationService private readonly instantiationService: IInstantiationService,
		@ISaengineProjectService private readonly projectService: ISaengineProjectService,
		@ICommandService private readonly commandService: ICommandService,
		@ISaengineActionsService private readonly actionsService: ISaengineActionsService,
		@IEditorService private readonly editorService: IEditorService,
		@INotificationService private readonly notificationService: INotificationService,
		@IFileDialogService private readonly fileDialogService: IFileDialogService,
		@IFileService private readonly fileService: IFileService,
		@IOpenerService private readonly openerService: IOpenerService,
		@ISaengineModelSelectionService private readonly selectionService: ISaengineModelSelectionService,
	) {
		super(EngineDataPanelEditor.ID, group, telemetryService, themeService, storageService);
		this._register(this.projectService.onDidChangeProject(() => {
			if (this.input && this.descriptor && this.runsByItself(this.descriptor)) {
				void this.runPanel();
			} else {
				this.render();
			}
		}));
		this._register(this.selectionService.onDidChangeSelection(({ source }) => {
			if (source !== SELECTION_SOURCE && this.input && this.descriptor?.bind) {
				void this.followSelection(this.descriptor);
			}
		}));
	}

	protected createEditor(parent: HTMLElement): void {
		this.frame = this._register(this.instantiationService.createInstance(EditorFrame, parent, {
			id: EngineDataPanelEditor.ID,
			ariaLabel: localize('dataPanel.aria', "SAEngine Data Panel"),
			properties: {
				title: localize('dataPanel.properties', "Details"),
				defaultVisible: true,
				defaultWidth: 280,
			},
		}));
		this.host = append(this.frame.main, $('.sa-data-panel', { tabIndex: -1 }));

		this.runAction = this._register(new Action(
			'saengine.dataPanel.run',
			localize('dataPanel.run', "Run / Recompute"),
			ThemeIcon.asClassName(Codicon.play),
			true,
			() => this.runPanel()
		));
		this.cancelAction = this._register(new Action(
			'saengine.dataPanel.cancel',
			localize('dataPanel.cancel', "Cancel"),
			ThemeIcon.asClassName(Codicon.debugStop),
			false,
			() => this.cancelRun()
		));
		this.exportCsvAction = this._register(new Action(
			'saengine.dataPanel.exportCsv',
			localize('dataPanel.exportCsv', "Export CSV"),
			ThemeIcon.asClassName(Codicon.export),
			false,
			() => this.exportCsv()
		));
	}

	override async setInput(input: EngineDataPanelInput, options: IEditorOptions | undefined, context: IEditorOpenContext, token: CancellationToken): Promise<void> {
		await super.setInput(input, options, context, token);
		const descriptor = getEngineDataPanel(input.panelId);
		const samePanel = this.descriptor?.id === descriptor?.id;
		this.descriptor = descriptor;
		if (!samePanel) {
			this.values = {};
			this.dynamicOptions = {};
			this.result = undefined;
			this.applied = undefined;
			this.busy = false;
			this.runSequence++;
			this.activeTableId = undefined;
			this.selectedRow = undefined;
			this.filterText = '';
			this.binding = undefined;
			this.typed.clear();
			this.outdated = false;
			for (const field of descriptor?.fields ?? []) {
				this.values[field.key] = field.defaultValue;
			}
		}
		this.updateChrome();
		this.render();
		if (descriptor) {
			// Not awaited: the window is open (its ribbon tabs, its tab) while the engine works.
			void this.fillAndRun(descriptor, input);
		}
	}

	private async fillAndRun(descriptor: IEngineDataPanelDescriptor, input: EngineDataPanelInput): Promise<void> {
		if (descriptor.loadInitial) {
			await this.loadInitial(descriptor);
		}
		if (descriptor.bind) {
			await this.bindModel(descriptor);
		}
		// The open's token ends with the open: what counts is whether the window still shows this.
		if (this.input !== input || this.descriptor !== descriptor) {
			return;
		}
		if ((!this.result || this.outdated) && this.runsByItself(descriptor)) {
			await this.runPanel();
		}
	}

	/**
	 * Whether a panel may run without its Run button. One that may write files or change the
	 * project never does, nor one whose engine has not said (its values could not be read).
	 */
	private runsByItself(descriptor: IEngineDataPanelDescriptor): boolean {
		if (descriptor.autoRun === false) {
			return false;
		}
		return !descriptor.bind || !this.projectService.project || this.binding?.writes === false;
	}

	/** Another member was selected: its values, and its results when working them out only reads. */
	private async followSelection(descriptor: IEngineDataPanelDescriptor): Promise<void> {
		await this.bindModel(descriptor);
		if (this.outdated && this.descriptor === descriptor && this.runsByItself(descriptor)) {
			await this.runPanel();
		}
	}

	/** Fills the inputs the open model knows for the selection; typed values stay. */
	private async bindModel(descriptor: IEngineDataPanelDescriptor): Promise<void> {
		if (!descriptor.bind || !this.projectService.project) {
			return;
		}
		const seq = ++this.bindSequence;
		let binding: IDataPanelBinding | undefined;
		try {
			binding = await descriptor.bind(this.createContext(), this.selectionService.selection);
		} catch {
			return; // the inputs keep their values; the run itself reports an engine that is down
		}
		if (seq !== this.bindSequence || this.descriptor !== descriptor || !binding) {
			return;
		}
		let changed = false;
		for (const field of descriptor.fields ?? []) {
			const { key } = field;
			if (this.typed.has(key)) {
				continue;
			}
			const known = binding.values[key];
			// A value of the member selected before goes back to the default, never lingers.
			const next = known ?? (this.binding?.values[key] !== undefined ? field.defaultValue : this.values[key]);
			if (next !== undefined && next !== this.values[key]) {
				this.values[key] = next;
				changed = true;
			}
		}
		this.binding = binding;
		this.outdated = this.outdated || (changed && !!this.result);
		this.render();
	}

	/** Selects the member a result row is about, so the plan, the 3D view and Properties show it. */
	private async selectRowMember(row: DataPanelRow): Promise<void> {
		const project = this.projectService.project;
		const words = Object.values(row).filter((v): v is string => typeof v === 'string' && v.length > 0 && v.length <= 64);
		if (!project || !words.length) {
			return;
		}
		try {
			const found = await this.createContext().engineRequest<{ group: MemberGroup; id: string } | null>('features/locate', { projectRoot: project.root.fsPath, ids: words });
			if (found && this.selectedRow === row) {
				this.selectionService.setSelection({ kind: 'member', group: found.group, id: found.id }, SELECTION_SOURCE);
			}
		} catch {
			// Following the selection is a convenience: the row's details are shown either way.
		}
	}

	/** Which member the inputs are of, or how to have them filled in. */
	private renderSubject(): void {
		const binding = this.binding;
		if (!binding?.usesSelection) {
			return;
		}
		const bar = append(this.host, $('.sa-dp-subject'));
		append(bar, $(ThemeIcon.asCSSSelector(binding.subject ? Codicon.target : Codicon.inspect)));
		const { subject } = binding;
		if (subject) {
			append(bar, $('strong', undefined, subject.id));
			append(bar, $('span.detail', undefined, [subject.type, subject.story].filter(Boolean).join(' · ')));
			const filled = Object.keys(binding.values).filter(key => !this.typed.has(key)).length;
			append(bar, $('span.detail', undefined, filled
				? filled === 1
					? localize('dataPanel.filledOne', "1 input from the model")
					: localize('dataPanel.filled', "{0} inputs from the model", filled)
				: localize('dataPanel.noneFilled', "this member has none of the inputs of this window")));
		} else {
			append(bar, $('span', undefined, localize('dataPanel.selectMember', "Select a member in the floor plan, the 3D view or the Model Explorer to fill in its values.")));
		}
		const open = (label: string, part: string) => {
			const button = append(bar, $<HTMLButtonElement>('button.sa-dp-link', { type: 'button' }, label));
			this.fieldStore.add(addDisposableListener(button, EventType.CLICK, () => this.openPart(part)));
		};
		append(bar, $('span.spacer'));
		open(localize('dataPanel.showPlan', "Show in Floor Plan"), 'floorPlan');
		open(localize('dataPanel.show3d', "Show in 3D"), 'bim');
		for (const note of binding.notes ?? []) {
			append(this.host, $('.sa-dp-bind-note', { role: 'status' }, note));
		}
	}

	private openPart(part: string): void {
		const project = this.projectService.project;
		const target = this.projectService.parts.find(p => p.id === part);
		const resource = project && target?.mainFile ? URI.joinPath(project.root, target.folder, target.mainFile) : undefined;
		if (resource) {
			void this.editorService.openEditor({ resource });
		}
	}

	/** Under a field: where the model's value is from, or a way back to it after typing. */
	private renderSource(wrap: HTMLElement, field: IDataPanelField): (() => void) | undefined {
		const known = this.binding?.values[field.key];
		if (known === undefined) {
			return undefined;
		}
		const line = append(wrap, $('.sa-dp-source'));
		const update = () => {
			clearNode(line);
			const typed = this.typed.has(field.key);
			line.classList.toggle('typed', typed);
			if (typed) {
				const back = append(line, $<HTMLButtonElement>('button.sa-dp-link', { type: 'button' }, localize('dataPanel.useModel', "Use {0} from the model", String(known))));
				back.addEventListener('click', () => {
					this.typed.delete(field.key);
					this.values[field.key] = known;
					this.outdated = !!this.result;
					this.render();
				}, { once: true });
			} else {
				const source = this.binding?.sources[field.key] ?? '';
				line.textContent = source;
				line.title = source;
			}
		};
		update();
		return update;
	}

	/** The engineer typed a value: it stays, and the results shown are of the old one. */
	private fieldTyped(key: string, updateSource: (() => void) | undefined): void {
		const first = !this.typed.has(key);
		this.typed.add(key);
		if (first) {
			updateSource?.();
		}
		if (this.result && !this.outdated) {
			this.outdated = true;
			this.outdatedBanner?.classList.remove('hidden');
		}
	}

	override layout(dimension: Dimension): void {
		this.frame.layout(dimension.width, dimension.height);
	}

	override focus(): void {
		super.focus();
		this.host?.focus();
	}

	private createContext(): IDataPanelContext {
		return {
			project: this.projectService.project,
			commandService: this.commandService,
			actionsService: this.actionsService,
			editorService: this.editorService,
			fileService: this.fileService,
			openerService: this.openerService,
			notificationService: this.notificationService,
			fileDialogService: this.fileDialogService,
			refresh: () => this.runPanel(),
			engineRequest: async <T = unknown>(method: string, params?: object) => {
				return await this.commandService.executeCommand('saengine.engine.request', method, params ?? {}) as T;
			},
			checkedRows: (tableId: string) => [...(this.checked.get(tableId) ?? [])],
		};
	}

	/** Issue #406: the descriptor's cancel; the run then answers (cancelled) as usual. */
	private async cancelRun(): Promise<void> {
		const d = this.descriptor;
		if (!d?.cancel || !this.busy) {
			return;
		}
		this.cancelAction.enabled = false;
		this.frame.setStatus({ text: localize('dataPanel.cancelling', "Cancelling {0}...", d.title), busy: true });
		try {
			await d.cancel(this.createContext());
		} catch (error) {
			this.notificationService.error(error instanceof Error ? error.message : String(error));
		}
	}

	/** The rows of the checkable tables that start ticked after a run. */
	private resetChecked(result: IDataPanelResult): void {
		this.checked.clear();
		for (const table of result.tables) {
			const checkable = table.checkable;
			if (checkable) {
				const ticked = table.rows.filter(row => checkable.checked ? checkable.checked(row) : true);
				this.checked.set(table.id, new Set(ticked.map(row => String(row[checkable.key] ?? ''))));
			}
		}
	}

	private async loadInitial(descriptor: IEngineDataPanelDescriptor): Promise<void> {
		if (!descriptor.loadInitial) {
			return;
		}
		try {
			const init = await descriptor.loadInitial(this.createContext(), { ...this.values });
			if (!init || this.descriptor?.id !== descriptor.id) {
				return;
			}
			if (init.options) {
				this.dynamicOptions = { ...this.dynamicOptions, ...init.options };
			}
			if (init.values) {
				for (const [k, v] of Object.entries(init.values)) {
					if (v !== undefined) {
						this.values[k] = v;
					}
				}
			}
			if (init.note) {
				this.frame.setStatus({ text: init.note, severity: 'info' });
			}
			this.render();
		} catch {
			// Initial option loading is best-effort; main run reports explicit errors.
		}
	}

	private updateChrome(): void {
		const d = this.descriptor;
		this.frame.setTitle(d?.title ?? localize('dataPanel.unknownTitle', "Data Panel"));
		this.frame.setHelp(d?.help);
		this.runAction.label = d?.runLabel ?? localize('dataPanel.run', "Run / Recompute");
		const hasRows = !!this.currentTable()?.rows.length;
		this.exportCsvAction.enabled = !this.busy && hasRows;
		const secondary: IAction[] = [];
		for (const act of d?.secondaryActions ?? []) {
			secondary.push(new Action(
				`saengine.dataPanel.sec.${act.id}`,
				act.label,
				act.icon ? ThemeIcon.asClassName(act.icon) : undefined,
				!this.busy,
				async () => { await act.run(this.createContext(), { ...this.values }, this.result); }
			));
		}
		if (this.result?.primaryAction) {
			const pa = this.result.primaryAction;
			secondary.unshift(new Action(
				`saengine.dataPanel.dyn.${pa.id}`,
				pa.label,
				pa.icon ? ThemeIcon.asClassName(pa.icon) : undefined,
				!this.busy && !this.outdated && !this.applied,
				async () => { await this.runPrimary(pa, this.result!); }
			));
		}
		this.cancelAction.enabled = this.busy && !!d?.cancel;
		const primary = d?.cancel ? [this.runAction, this.cancelAction] : [this.runAction];
		this.frame.setActions([...primary, this.exportCsvAction, this.frame.togglePropertiesAction], secondary);
	}

	async runPanel(): Promise<void> {
		const d = this.descriptor;
		if (!d) {
			return;
		}
		if (d.requiresProject !== false && !this.projectService.project) {
			this.frame.setEmpty({
				icon: Codicon.folderOpened,
				title: localize('dataPanel.noProjectTitle', "Open a SAEngine project first"),
				text: localize('dataPanel.noProjectText', "This panel needs an open project before running computations."),
				actions: [{
					label: localize('dataPanel.openProject', "Open Project..."),
					icon: Codicon.folderOpened,
					primary: true,
					run: () => void this.commandService.executeCommand('saengine.project.open'),
				}],
			});
			return;
		}
		const seq = ++this.runSequence;
		this.busy = true;
		this.runAction.enabled = false;
		this.frame.showProgress();
		this.frame.setEmpty(undefined);
		this.frame.setStatus({ text: localize('dataPanel.running', "Running {0}...", d.title), busy: true });
		this.updateChrome();
		try {
			const result = await d.run(this.createContext(), { ...this.values });
			if (seq !== this.runSequence || this.descriptor?.id !== d.id) {
				return;
			}
			this.result = result;
			this.applied = undefined;
			this.outdated = false;
			this.resetChecked(result);
			if (result.updatedOptions) {
				this.dynamicOptions = { ...this.dynamicOptions, ...result.updatedOptions };
			}
			if (result.updatedValues) {
				for (const [k, v] of Object.entries(result.updatedValues)) {
					if (v !== undefined) {
						this.values[k] = v;
					}
				}
			}
			if (!this.activeTableId || !result.tables.some(t => t.id === this.activeTableId)) {
				this.activeTableId = result.tables[0]?.id;
			}
			this.selectedRow = this.currentTable()?.rows[0];
			const errCount = result.problems?.length ?? 0;
			this.frame.setStatus({
				text: result.statusText ?? (errCount
					? localize('dataPanel.doneWithProblems', "{0} completed with {1} message(s).", d.title, errCount)
					: localize('dataPanel.done', "{0} completed.", d.title)),
				severity: result.statusSeverity ?? (errCount ? 'warning' : 'info'),
				icon: errCount ? Codicon.warning : Codicon.check,
			});
		} catch (error) {
			if (seq !== this.runSequence) {
				return;
			}
			const msg = error instanceof Error ? error.message : String(error);
			this.result = { tables: [], problems: [msg] };
			this.checked.clear();
			this.frame.setStatus({ text: msg, severity: 'error' });
		} finally {
			if (seq === this.runSequence) {
				this.busy = false;
				this.runAction.enabled = true;
				this.frame.hideProgress();
				this.updateChrome();
				this.render();
			}
		}
	}

	private checkedSet(tableId: string): Set<string> {
		let set = this.checked.get(tableId);
		if (!set) {
			set = new Set();
			this.checked.set(tableId, set);
		}
		return set;
	}

	private currentTable(): IDataPanelTable | undefined {
		const tables = this.result?.tables ?? [];
		return tables.find(t => t.id === this.activeTableId) ?? tables[0];
	}

	private async exportCsv(): Promise<void> {
		const table = this.currentTable();
		if (!table || !table.rows.length) {
			return;
		}
		const safe = table.title.replace(/[^a-zA-Z0-9._-]+/g, '-').toLowerCase() || 'export';
		const defaultUri = this.projectService.project
			? URI.joinPath(this.projectService.project.root, `${safe}.csv`)
			: undefined;
		const target = await this.fileDialogService.showSaveDialog({
			title: localize('dataPanel.saveCsv', "Export Table as CSV"),
			defaultUri,
			filters: [{ name: localize('dataPanel.csvFilter', "CSV Files"), extensions: ['csv'] }],
		});
		if (!target) {
			return;
		}
		const content = '\uFEFF' + csvText(toCsvRows(table));
		await this.fileService.writeFile(target, VSBuffer.fromString(content));
		this.notificationService.info(localize('dataPanel.csvWritten', "Saved {0} ({1} row(s)).", basename(target), table.rows.length));
	}

	private render(): void {
		this.bodyStore.clear();
		this.fieldStore.clear();
		clearNode(this.host);
		this.renderProperties();

		const d = this.descriptor;
		if (!d) {
			this.frame.setEmpty({
				icon: Codicon.warning,
				title: localize('dataPanel.notRegistered', "Panel not available"),
				text: localize('dataPanel.notRegisteredText', "This SAEngine panel is not registered in this session."),
			});
			return;
		}
		if (d.requiresProject !== false && !this.projectService.project) {
			this.frame.setEmpty({
				icon: Codicon.folderOpened,
				title: localize('dataPanel.noProjectTitle', "Open a SAEngine project first"),
				text: localize('dataPanel.noProjectText', "This panel needs an open project before running computations."),
				actions: [{
					label: localize('dataPanel.openProject', "Open Project..."),
					icon: Codicon.folderOpened,
					primary: true,
					run: () => void this.commandService.executeCommand('saengine.project.open'),
				}],
			});
			return;
		}
		// An empty state shown before (no project yet: a window restored before its project
		// loaded) would stay over the form and take its clicks.
		this.frame.setEmpty(undefined);

		this.renderSubject();
		this.renderForm(d);

		const res = this.result;
		this.outdatedBanner = undefined;
		if (!res) {
			if (d.autoRun === false || this.binding?.writes) {
				append(this.host, $('.sa-dp-banner', undefined, localize('dataPanel.readyHint', "Review options above and click \"{0}\" to compute.", d.runLabel ?? localize('dataPanel.run', "Run / Recompute"))));
			}
			return;
		}

		if (res.emptyState && (!res.tables.length || res.tables.every(t => !t.rows.length))) {
			const es = res.emptyState;
			this.frame.setEmpty({
				icon: es.icon ?? Codicon.info,
				title: es.title,
				text: es.text,
				actions: es.action ? [{
					label: es.action.label,
					icon: es.action.icon,
					primary: true,
					run: () => void es.action!.run(this.createContext(), { ...this.values }, res),
				}] : undefined,
			});
		} else {
			this.frame.setEmpty(undefined);
		}

		this.outdatedBanner = append(this.host, $(`.sa-dp-banner.outdated${this.outdated ? '' : '.hidden'}`, { role: 'status' },
			localize('dataPanel.outdated', "The inputs changed. Press \"{0}\" to update the results below.", d.runLabel ?? localize('dataPanel.run', "Run / Recompute"))));

		if (res.metrics?.length) {
			const strip = append(this.host, $('.sa-dp-metrics'));
			for (const m of res.metrics) {
				const card = append(strip, $(`.sa-dp-metric${m.tone && m.tone !== 'neutral' ? `.${m.tone}` : ''}`));
				append(card, $('.label', undefined, m.label));
				append(card, $('.value', undefined, m.value));
			}
		}

		if (res.problems?.length) {
			const banner = append(this.host, $('.sa-dp-banner', { role: 'alert' }));
			for (const p of res.problems) {
				append(banner, $('div', undefined, p));
			}
		}

		if (res.outputFiles?.length) {
			const bar = append(this.host, $('.sa-dp-files'));
			for (const f of res.outputFiles) {
				const btn = append(bar, $<HTMLButtonElement>('button.sa-dp-file-btn', { type: 'button' }));
				append(btn, $(ThemeIcon.asCSSSelector(Codicon.goToFile)));
				append(btn, $('span', undefined, f.label));
				this.bodyStore.add(addDisposableListener(btn, EventType.CLICK, () => {
					void this.openerService.open(URI.file(f.path), { openExternal: true });
				}));
			}
		}

		const { primaryAction } = res;
		if (primaryAction) {
			// Beside the result it is about, not only in the ribbon.
			const bar = append(this.host, $('.sa-dp-apply'));
			const button = this.bodyStore.add(new Button(bar, { ...defaultButtonStyles, supportIcons: true }));
			button.label = primaryAction.icon ? `$(${primaryAction.icon.id}) ${primaryAction.label}` : primaryAction.label;
			button.enabled = !this.busy && !this.outdated && !this.applied;
			this.bodyStore.add(button.onDidClick(() => this.runPrimary(primaryAction, res)));
			if (this.applied) {
				this.renderApplied(bar, this.applied);
			}
		}

		if (res.tables.length) {
			this.renderTables(res);
		}

		if (res.notes?.length) {
			const notes = append(this.host, $('ul.sa-dp-notes', { 'aria-label': localize('dataPanel.notesHeading', "Notes") }));
			for (const note of res.notes) {
				append(notes, $('li', undefined, note));
			}
		}
	}

	/** The window's main action: what it changed stays on the page, with its Undo, until the next run. */
	private async runPrimary(action: IDataPanelAction, result: IDataPanelResult): Promise<void> {
		if (this.busy || this.applied) {
			return;
		}
		const sequence = this.runSequence;
		this.busy = true;
		this.updateChrome();
		this.render();
		try {
			const applied = await action.run(this.createContext(), { ...this.values }, result);
			if (applied && sequence === this.runSequence) {
				this.applied = applied;
			}
		} catch (error) {
			this.notificationService.error(error);
		} finally {
			if (sequence === this.runSequence) {
				this.busy = false;
				this.updateChrome();
				this.render();
			}
		}
	}

	private renderApplied(bar: HTMLElement, applied: IDataPanelApplied): void {
		append(bar, $('span.sa-dp-applied', { role: 'status' }, applied.message));
		const { undo } = applied;
		if (!undo) {
			return;
		}
		const button = this.bodyStore.add(new Button(bar, { ...defaultButtonStyles, secondary: true, supportIcons: true }));
		button.label = `$(${Codicon.discard.id}) ${localize('dataPanel.undo', "Undo")}`;
		this.bodyStore.add(button.onDidClick(async () => {
			button.enabled = false;
			if (await undo()) {
				if (this.applied === applied) {
					this.applied = undefined;
					this.updateChrome();
					this.render();
				}
			} else {
				this.notificationService.warn(localize('dataPanel.undoChanged', "Not undone: the model was edited after this change. Use Undo in the window of that edit first."));
			}
		}));
	}

	private renderForm(descriptor: IEngineDataPanelDescriptor): void {
		const fields = (descriptor.fields ?? []).filter(f => !f.visibleWhen || f.visibleWhen(this.values));
		if (!fields.length && descriptor.autoRun !== false) {
			return;
		}
		const form = append(this.host, $<HTMLFormElement>('form.sa-dp-form'));
		this.fieldStore.add(addDisposableListener(form, 'submit', e => {
			e.preventDefault();
			void this.runPanel();
		}));

		for (const field of fields) {
			this.renderField(form, field, descriptor);
		}

		const submitWrap = append(form, $('.sa-dp-submit-wrap'));
		// The Button widget is an <a>, which never submits the form: it runs the panel itself (a
		// click, Enter or Space on it); Enter in a field still submits the form.
		const submitBtn = this.fieldStore.add(new Button(submitWrap, { ...defaultButtonStyles, supportIcons: true }));
		submitBtn.label = `$(play) ${descriptor.runLabel ?? localize('dataPanel.run', "Run / Recompute")}`;
		submitBtn.enabled = !this.busy;
		this.fieldStore.add(submitBtn.onDidClick(() => void this.runPanel()));
	}

	private renderField(form: HTMLElement, field: IDataPanelField, descriptor: IEngineDataPanelDescriptor): void {
		const inputId = `sa-dp-f-${++uniqueControlId}`;
		const val = this.values[field.key] ?? field.defaultValue;

		if (field.type === 'checkbox') {
			const wrap = append(form, $('.sa-dp-field.checkbox'));
			const cb = append(wrap, $<HTMLInputElement>('input', { type: 'checkbox', id: inputId, name: field.key }));
			cb.checked = Boolean(val);
			append(wrap, $('label', { for: inputId, title: field.help ?? '' }, field.label));
			this.fieldStore.add(addDisposableListener(cb, EventType.CHANGE, () => {
				this.values[field.key] = cb.checked;
				this.fieldTyped(field.key, undefined);
				this.render();
			}));
			return;
		}

		const wide = field.type === 'file' || field.type === 'folder' || field.type === 'text';
		const wrap = append(form, $(`.sa-dp-field${wide ? '.wide' : ''}`));
		append(wrap, $('label', { for: inputId, title: field.help ?? '' }, field.label));
		const row = append(wrap, $('.sa-dp-input-row'));

		if (field.type === 'select') {
			const sel = append(row, $<HTMLSelectElement>('select', { id: inputId, name: field.key }));
			const opts = this.dynamicOptions[field.key] ?? field.options ?? [];
			for (const opt of opts) {
				const optionEl = append(sel, $<HTMLOptionElement>('option', { value: opt.value }, opt.label));
				if (String(val) === opt.value) {
					optionEl.selected = true;
				}
			}
			this.fieldStore.add(addDisposableListener(sel, EventType.CHANGE, () => {
				this.values[field.key] = sel.value;
				this.fieldTyped(field.key, undefined);
				this.render();
			}));
			return;
		}

		if (field.type === 'number') {
			const inp = append(row, $<HTMLInputElement>('input', {
				type: 'number',
				id: inputId,
				name: field.key,
				step: field.step ?? 'any',
				value: String(val),
			}));
			if (field.min !== undefined) {
				inp.min = String(field.min);
			}
			if (field.max !== undefined) {
				inp.max = String(field.max);
			}
			const updateSource = this.renderSource(wrap, field);
			this.fieldStore.add(addDisposableListener(inp, EventType.INPUT, () => {
				const parsed = Number(inp.value);
				if (Number.isFinite(parsed)) {
					this.values[field.key] = parsed;
					this.fieldTyped(field.key, updateSource);
				}
			}));
			return;
		}

		const inp = append(row, $<HTMLInputElement>('input', {
			type: 'text',
			id: inputId,
			name: field.key,
			value: String(val),
			placeholder: field.placeholder ?? '',
		}));
		inp.autocapitalize = 'none';
		inp.spellcheck = false;
		const updateSource = this.renderSource(wrap, field);
		this.fieldStore.add(addDisposableListener(inp, EventType.INPUT, () => {
			this.values[field.key] = inp.value;
			this.fieldTyped(field.key, updateSource);
		}));

		if (field.type === 'file' || field.type === 'folder') {
			const browseBtn = append(row, $<HTMLButtonElement>('button.sa-dp-browse', { type: 'button' }, localize('dataPanel.browse', "Browse...")));
			this.fieldStore.add(addDisposableListener(browseBtn, EventType.CLICK, async () => {
				const defaultUri = this.projectService.project?.root;
				const picked = field.saveMode
					? await this.fileDialogService.showSaveDialog({
						title: field.label,
						defaultUri,
						filters: field.filters?.map(f => ({ name: f.name, extensions: [...f.extensions] })),
					})
					: (await this.fileDialogService.showOpenDialog({
						title: field.label,
						defaultUri,
						canSelectFiles: field.type === 'file',
						canSelectFolders: field.type === 'folder',
						canSelectMany: false,
						filters: field.filters?.map(f => ({ name: f.name, extensions: [...f.extensions] })),
					}))?.[0];
				if (picked && this.descriptor?.id === descriptor.id) {
					this.values[field.key] = picked.fsPath;
					inp.value = picked.fsPath;
				}
			}));
		}
	}

	private renderTables(res: IDataPanelResult): void {
		const active = this.currentTable();
		if (!active) {
			return;
		}

		const bar = append(this.host, $('.sa-dp-table-bar'));
		const tabs = append(bar, $('.sa-dp-tabs', { role: 'tablist' }));
		for (const tbl of res.tables) {
			const isSelected = tbl.id === active.id;
			const tab = append(tabs, $<HTMLButtonElement>(`button.sa-dp-tab${isSelected ? '.active' : ''}`, {
				type: 'button',
				role: 'tab',
				'aria-selected': String(isSelected),
			}, `${tbl.title} (${tbl.rows.length})`));
			this.bodyStore.add(addDisposableListener(tab, EventType.CLICK, () => {
				this.activeTableId = tbl.id;
				this.selectedRow = tbl.rows[0];
				this.render();
			}));
		}

		const searchWrap = append(bar, $('search.sa-dp-search'));
		const filterId = `sa-dp-search-${++uniqueControlId}`;
		append(searchWrap, $('label.visually-hidden', { for: filterId }, localize('dataPanel.filterLabel', "Filter rows")));
		const filterInput = append(searchWrap, $<HTMLInputElement>('input.sa-dp-search-input', {
			type: 'search',
			id: filterId,
			value: this.filterText,
			placeholder: localize('dataPanel.filterPlaceholder', "Filter rows..."),
		}));

		if (!active.rows.length) {
			append(this.host, $('.sa-dp-banner', undefined, active.emptyMessage ?? localize('dataPanel.emptyTable', "No rows in this view.")));
			return;
		}

		if (active.rows.length > MAX_DRAWN_ROWS) {
			append(this.host, $('.sa-dp-banner', undefined, localize('dataPanel.manyRows', "The first {0} of {1} rows are shown. Export CSV has them all.", MAX_DRAWN_ROWS, active.rows.length)));
		}

		const statusLive = append(this.host, $('.visually-hidden', { role: 'status', 'aria-live': 'polite' }));
		const captionId = `sa-dp-cap-${++uniqueControlId}`;
		const region = append(this.host, $('.sa-dp-table-wrap', { role: 'region', 'aria-labelledby': captionId, tabIndex: 0 }));
		const table = append(region, $<HTMLTableElement>('table.sa-dp-table'));
		append(table, $('caption.visually-hidden', { id: captionId }, active.title));
		const thead = append(table, $('thead'));
		const headRow = append(thead, $<HTMLTableRowElement>('tr'));
		const tbody = append(table, $<HTMLTableSectionElement>('tbody'));

		const columns = active.columns;
		const checkable = active.checkable;
		const ticked = checkable ? this.checkedSet(active.id) : undefined;
		const offset = checkable ? 1 : 0;
		const rowBoxes: { box: HTMLInputElement; key: string }[] = [];
		let allBox: HTMLInputElement | undefined;
		const syncAllBox = () => {
			if (allBox && ticked) {
				allBox.checked = rowBoxes.length > 0 && rowBoxes.every(r => ticked.has(r.key));
				allBox.indeterminate = !allBox.checked && rowBoxes.some(r => ticked.has(r.key));
			}
		};
		if (checkable && ticked) {
			const th = append(headRow, $<HTMLTableCellElement>('th.sa-dp-check', { scope: 'col' }));
			const label = checkable.label ?? localize('dataPanel.tickAll', "Tick all rows");
			const box = allBox = append(th, $<HTMLInputElement>('input', { type: 'checkbox', title: label, 'aria-label': label }));
			this.bodyStore.add(addDisposableListener(box, EventType.CHANGE, () => {
				for (const r of rowBoxes) {
					r.box.checked = box.checked;
					if (box.checked) {
						ticked.add(r.key);
					} else {
						ticked.delete(r.key);
					}
				}
				syncAllBox();
			}));
		}
		columns.forEach((col, colIndex) => {
			const th = append(headRow, $<HTMLTableCellElement>(`th${col.align === 'right' || col.type === 'number' ? '.right' : ''}`, {
				scope: 'col',
				'data-type': col.type ?? 'string',
			}));
			const btn = append(th, $<HTMLButtonElement>('button.sa-dp-th-btn', { type: 'button' }));
			append(btn, $('span', undefined, col.title));
			append(btn, $('span.sa-dp-sort-ind', { 'aria-hidden': 'true' }));
			this.bodyStore.add(addDisposableListener(btn, EventType.CLICK, () => {
				const dir = th.getAttribute('aria-sort') === 'ascending' ? 'descending' : 'ascending';
				for (const header of headRow.cells) {
					header.removeAttribute('aria-sort');
				}
				th.setAttribute('aria-sort', dir);
				const factor = dir === 'ascending' ? 1 : -1;
				const colType = col.type ?? 'string';
				const domRows = Array.from(tbody.rows);
				domRows.sort((a, b) => {
					const ca = a.cells[colIndex + offset];
					const cb = b.cells[colIndex + offset];
					const va = ca?.dataset.sortValue ?? ca?.textContent?.trim() ?? '';
					const vb = cb?.dataset.sortValue ?? cb?.textContent?.trim() ?? '';
					if (colType === 'number') {
						const na = Number(va);
						const nb = Number(vb);
						const fa = Number.isFinite(na) ? na : Number.NEGATIVE_INFINITY;
						const fb = Number.isFinite(nb) ? nb : Number.NEGATIVE_INFINITY;
						return factor * (fa - fb);
					}
					return factor * collator.value.compare(va, vb);
				});
				const move = (tbody as HTMLTableSectionElement & { moveBefore?: (node: Node, child: Node | null) => void }).moveBefore;
				for (const r of domRows) {
					if (typeof move === 'function') {
						move.call(tbody, r, null);
					} else {
						tbody.appendChild(r);
					}
				}
				statusLive.textContent = localize('dataPanel.sorted', "Sorted by {0}, {1}, {2} rows", col.title, dir, domRows.length);
			}));
		});

		const rowElements: { tr: HTMLTableRowElement; searchable: string }[] = [];
		for (const row of active.rows.slice(0, MAX_DRAWN_ROWS)) {
			const tr = append(tbody, $<HTMLTableRowElement>(`tr${row === this.selectedRow ? '.selected' : ''}`));
			const parts: string[] = [];
			if (checkable && ticked) {
				const key = String(row[checkable.key] ?? '');
				const td = append(tr, $<HTMLTableCellElement>('td.sa-dp-check'));
				const box = append(td, $<HTMLInputElement>('input', {
					type: 'checkbox',
					'aria-label': localize('dataPanel.tickRow', "Tick {0}", key),
				}));
				box.checked = ticked.has(key);
				rowBoxes.push({ box, key });
				this.bodyStore.add(addDisposableListener(box, EventType.CLICK, e => e.stopPropagation()));
				this.bodyStore.add(addDisposableListener(box, EventType.CHANGE, () => {
					if (box.checked) {
						ticked.add(key);
					} else {
						ticked.delete(key);
					}
					for (const other of rowBoxes) {
						if (other.key === key) {
							other.box.checked = box.checked; // rows that share a key tick together
						}
					}
					syncAllBox();
				}));
			}
			for (const col of columns) {
				const raw = row[col.key];
				const formatted = formatCell(raw);
				parts.push(formatted);
				const td = append(tr, $<HTMLTableCellElement>(`td${col.align === 'right' || col.type === 'number' ? '.right' : ''}`));
				td.dataset.sortValue = raw === null || raw === undefined ? '' : String(raw);
				if (col.type === 'status') {
					const tone = statusTone(raw);
					append(td, $(`span.sa-dp-badge${tone !== 'neutral' ? `.${tone}` : ''}`, undefined, formatted));
				} else {
					td.textContent = formatted;
				}
			}
			rowElements.push({ tr, searchable: parts.join(' ').toLowerCase() });
			this.bodyStore.add(addDisposableListener(tr, EventType.CLICK, () => {
				for (const r of rowElements) {
					r.tr.classList.remove('selected');
				}
				tr.classList.add('selected');
				this.selectedRow = row;
				this.renderProperties();
				void this.selectRowMember(row);
			}));
		}

		syncAllBox();

		const applyFilter = () => {
			const needle = this.filterText.trim().toLowerCase();
			for (const entry of rowElements) {
				entry.tr.hidden = !!needle && !entry.searchable.includes(needle);
			}
		};
		applyFilter();
		this.bodyStore.add(addDisposableListener(filterInput, EventType.INPUT, () => {
			this.filterText = filterInput.value;
			applyFilter();
		}));
	}

	private renderProperties(): void {
		const container = this.frame.properties;
		if (!container) {
			return;
		}
		clearNode(container);
		if (this.selectedRow) {
			appendPropertyHeading(container, localize('dataPanel.selectedRow', "Selected Item"));
			// Each value under its column's title (as the table heads it), in the table's order;
			// a value without a column keeps its key.
			const row = this.selectedRow;
			const columns = this.currentTable()?.columns ?? [];
			const titled = columns.filter(c => Object.prototype.hasOwnProperty.call(row, c.key)).map(c => [c.title, row[c.key]] as const);
			const rest = Object.entries(row).filter(([key]) => !columns.some(c => c.key === key));
			for (const [label, val] of [...titled, ...rest]) {
				const tone = statusTone(val);
				appendPropertyRow(container, label, formatCell(val), tone === 'fail');
			}
		}
		const problems = this.result?.problems ?? [];
		if (problems.length) {
			appendPropertyHeading(container, localize('dataPanel.problemsHeading', "Problems"));
			for (const p of problems) {
				appendPropertyRow(container, localize('dataPanel.issueLabel', "Issue"), p, true);
			}
		}
		if (!this.selectedRow && !problems.length) {
			appendPropertyNote(container, localize('dataPanel.propsEmpty', "Select a row to inspect all its attributes."));
		}
	}
}

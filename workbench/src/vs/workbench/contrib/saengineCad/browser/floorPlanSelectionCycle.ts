/*---------------------------------------------------------------------------------------------
 *  Copyright (c) SAEngine contributors. All rights reserved.
 *  Licensed under the AGPL-3.0-only license. See LICENSE in the repository root for license information.
 *--------------------------------------------------------------------------------------------*/

import { $, addDisposableListener, append, EventType, getWindow, isAncestor } from '../../../../base/browser/dom.js';
import { Disposable, DisposableStore } from '../../../../base/common/lifecycle.js';

export interface ISelectionCycleItem {
	readonly label: string;
}

/**
 * Floating pick list beside the cursor for choosing one of several overlapping members or
 * drafting entities on the floor plan. Mounted inside the floor plan's own container so it
 * stays scoped to that editor and cannot float over other editors.
 */
export class SelectionCyclePopup extends Disposable {

	private readonly popupDisposables = this._register(new DisposableStore());
	private element: HTMLElement | undefined;

	constructor(private readonly container: HTMLElement) {
		super();
	}

	get isOpen(): boolean {
		return !!this.element;
	}

	show<T extends ISelectionCycleItem>(
		items: readonly T[],
		selectedIndex: number,
		clientX: number,
		clientY: number,
		onPick: (item: T, index: number) => void,
	): void {
		this.close();
		if (!items.length) {
			return;
		}

		const list = append(this.container, $('.floor-plan-selection-cycle-list'));
		list.setAttribute('role', 'listbox');
		this.element = list;

		items.forEach((item, idx) => {
			const row = append(list, $('.floor-plan-selection-cycle-item'));
			row.setAttribute('role', 'option');
			if (idx === selectedIndex) {
				row.classList.add('selected');
				row.setAttribute('aria-selected', 'true');
			}
			row.textContent = item.label;
			this.popupDisposables.add(addDisposableListener(row, EventType.CLICK, e => {
				e.preventDefault();
				e.stopPropagation();
				this.close();
				onPick(item, idx);
			}));
		});

		const rect = this.container.getBoundingClientRect();
		let left = clientX - rect.left + 12;
		let top = clientY - rect.top + 12;
		if (this.container.clientWidth > 0) {
			const maxLeft = Math.max(4, this.container.clientWidth - list.offsetWidth - 4);
			left = Math.max(4, Math.min(left, maxLeft));
		}
		if (this.container.clientHeight > 0) {
			const maxTop = Math.max(4, this.container.clientHeight - list.offsetHeight - 4);
			top = Math.max(4, Math.min(top, maxTop));
		}
		list.style.left = `${left}px`;
		list.style.top = `${top}px`;

		for (const eventType of [EventType.POINTER_DOWN, EventType.MOUSE_DOWN, EventType.POINTER_UP]) {
			this.popupDisposables.add(addDisposableListener(list, eventType, e => e.stopPropagation()));
		}

		const win = getWindow(this.container);
		const onOutsidePress = (e: Event) => {
			const target = e.target as Node | null;
			if (!target || typeof target.nodeType !== 'number' || !isAncestor(target, list)) {
				this.close();
			}
		};
		this.popupDisposables.add(addDisposableListener(win, EventType.POINTER_DOWN, onOutsidePress, true));
		this.popupDisposables.add(addDisposableListener(win, EventType.MOUSE_DOWN, onOutsidePress, true));
		this.popupDisposables.add(addDisposableListener(win, EventType.KEY_DOWN, e => {
			if (e.key === 'Escape') {
				e.preventDefault();
				e.stopPropagation();
				this.close();
			}
		}, true));
		this.popupDisposables.add(addDisposableListener(win, EventType.BLUR, () => this.close()));
	}

	close(): void {
		this.popupDisposables.clear();
		if (this.element) {
			this.element.remove();
			this.element = undefined;
		}
	}

	override dispose(): void {
		this.close();
		super.dispose();
	}
}

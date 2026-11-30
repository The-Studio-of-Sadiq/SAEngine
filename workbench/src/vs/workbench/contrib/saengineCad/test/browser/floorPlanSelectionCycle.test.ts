/*---------------------------------------------------------------------------------------------
 *  Copyright (c) SAEngine contributors. All rights reserved.
 *  Licensed under the AGPL-3.0-only license. See LICENSE in the repository root for license information.
 *--------------------------------------------------------------------------------------------*/

import assert from 'assert';
import { mainWindow } from '../../../../../base/browser/window.js';
import { DisposableStore } from '../../../../../base/common/lifecycle.js';
import { ensureNoDisposablesAreLeakedInTestSuite } from '../../../../../base/test/common/utils.js';
import { SelectionCyclePopup } from '../../browser/floorPlanSelectionCycle.js';

suite('SAEngine - Floor plan selection cycle popup', () => {

	const store = ensureNoDisposablesAreLeakedInTestSuite();

	const items = [
		{ id: 'B-B2-C2-L1', label: 'B-B2-C2-L1 (beams)' },
		{ id: 'S-B1-L1', label: 'S-B1-L1 (slabs)' },
		{ id: 'S-B2-L1', label: 'S-B2-L1 (slabs)' },
	];

	function createMount(): { container: HTMLElement; outside: HTMLElement; popup: SelectionCyclePopup } {
		const hostDisposables = store.add(new DisposableStore());
		const container = mainWindow.document.createElement('div');
		const outside = mainWindow.document.createElement('div');
		mainWindow.document.body.appendChild(container);
		mainWindow.document.body.appendChild(outside);
		hostDisposables.add({
			dispose: () => {
				container.remove();
				outside.remove();
			},
		});
		const popup = hostDisposables.add(new SelectionCyclePopup(container));
		return { container, outside, popup };
	}

	test('attaches inside the editor container and closes on pick', () => {
		const { container, popup } = createMount();
		let picked: { label: string; index: number } | undefined;

		popup.show(items, 0, 50, 60, (item, index) => {
			assert.strictEqual(popup.isOpen, false);
			picked = { label: item.label, index };
		});

		const list = container.querySelector('.floor-plan-selection-cycle-list');
		assert.ok(list, 'popup should be attached inside the editor container');
		assert.strictEqual(mainWindow.document.body.querySelectorAll('.floor-plan-selection-cycle-list').length, 1);
		assert.strictEqual(popup.isOpen, true);

		const rows = Array.from(list.querySelectorAll('.floor-plan-selection-cycle-item'));
		assert.deepStrictEqual(rows.map(r => r.textContent), items.map(i => i.label));
		assert.strictEqual(rows[0].classList.contains('selected'), true);

		// Pressing inside the popup must not close it before click picks the row.
		rows[1].dispatchEvent(new mainWindow.MouseEvent('mousedown', { bubbles: true }));
		assert.strictEqual(popup.isOpen, true);

		rows[1].dispatchEvent(new mainWindow.MouseEvent('click', { bubbles: true }));
		assert.deepStrictEqual(picked, { label: 'S-B1-L1 (slabs)', index: 1 });
		assert.strictEqual(popup.isOpen, false);
		assert.strictEqual(container.querySelector('.floor-plan-selection-cycle-list'), null);
	});

	test('closes on Escape key anywhere in the window', () => {
		const { container, outside, popup } = createMount();
		popup.show(items, 0, 20, 20, () => { });
		assert.strictEqual(popup.isOpen, true);

		outside.dispatchEvent(new mainWindow.KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
		assert.strictEqual(popup.isOpen, false);
		assert.strictEqual(container.querySelector('.floor-plan-selection-cycle-list'), null);
	});

	test('closes on outside press and on close/dispose', () => {
		const { container, outside, popup } = createMount();

		popup.show(items, 0, 20, 20, () => { });
		assert.strictEqual(popup.isOpen, true);
		outside.dispatchEvent(new mainWindow.MouseEvent('mousedown', { bubbles: true }));
		assert.strictEqual(popup.isOpen, false);
		assert.strictEqual(container.querySelector('.floor-plan-selection-cycle-list'), null);

		popup.show(items, 1, 20, 20, () => { });
		popup.show(items, 2, 30, 30, () => { });
		assert.strictEqual(container.querySelectorAll('.floor-plan-selection-cycle-list').length, 1);

		popup.close();
		assert.strictEqual(popup.isOpen, false);
		assert.strictEqual(container.querySelector('.floor-plan-selection-cycle-list'), null);

		popup.show(items, 0, 10, 10, () => { });
		popup.dispose();
		assert.strictEqual(popup.isOpen, false);
		assert.strictEqual(container.querySelector('.floor-plan-selection-cycle-list'), null);
	});
});

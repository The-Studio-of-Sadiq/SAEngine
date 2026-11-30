/*---------------------------------------------------------------------------------------------
 *  Copyright (c) SAEngine contributors. All rights reserved.
 *  Licensed under the AGPL-3.0-only license. See LICENSE in the repository root for license information.
 *--------------------------------------------------------------------------------------------*/

import assert from 'assert';
import { ensureNoDisposablesAreLeakedInTestSuite } from '../../../../../base/test/common/utils.js';
import { FINISHED_JOBS_KEPT, FINISHED_SHOWN_MS, formatDuration, runningStep, SaengineJobs, statusJob } from '../../common/saengineJobs.js';

suite('SAEngine jobs', () => {
	const store = ensureNoDisposablesAreLeakedInTestSuite();

	function jobs(): { model: SaengineJobs; tick: (ms: number) => void } {
		let now = 1_000;
		const model = store.add(new SaengineJobs(() => now));
		return { model, tick: ms => now += ms };
	}

	test('planned steps: started, reported, ended one by one', () => {
		const { model, tick } = jobs();
		let stopped = 0;
		const job = model.start({ title: 'Run All', steps: ['derive', 'analysis', 'design'], cancel: () => stopped++ });
		assert.deepStrictEqual(model.jobs[0].steps.map(s => s.state), ['pending', 'pending', 'pending']);
		job.startStep(0);
		job.report('12 members');
		assert.deepStrictEqual(runningStep(model.jobs[0]), { index: 0, step: { label: 'derive', state: 'running', detail: '12 members' } });
		job.endStep(0, 'done', 'up to date', 1);
		job.startStep(1);
		model.cancel(job.id);
		assert.strictEqual(stopped, 1);
		job.endStep(1, 'cancelled', 'stopped');
		job.endStep(2, 'skipped', 'not run');
		tick(5_000);
		job.end('cancelled', 'Run All stopped', [{ label: 'Show Results', run: () => undefined }]);
		const ended = model.jobs[0];
		assert.deepStrictEqual([ended.state, ended.ended! - ended.started, ended.message, ended.actions.length, ended.planned], ['cancelled', 5_000, 'Run All stopped', 1, true]);
		assert.deepStrictEqual(ended.steps.map(s => s.state), ['done', 'cancelled', 'skipped']);
		// A finished job cannot be stopped or changed again.
		model.cancel(job.id);
		job.end('done');
		assert.deepStrictEqual([stopped, model.jobs[0].state], [1, 'cancelled']);
	});

	test('progress messages become steps; run ends done, or failed and throws', async () => {
		const { model } = jobs();
		const value = await model.run({ title: 'Importing' }, async progress => {
			progress.report({ message: 'reading' });
			progress.report({ message: 'reading' });
			progress.report({ message: 'writing' });
			return 7;
		});
		assert.strictEqual(value, 7);
		assert.deepStrictEqual(model.jobs[0].steps.map(s => [s.label, s.state]), [['reading', 'done'], ['writing', 'done']]);
		assert.strictEqual(model.jobs[0].state, 'done');
		await assert.rejects(model.run({ title: 'Report' }, async () => { throw new Error('no LaTeX'); }));
		assert.deepStrictEqual([model.jobs[0].title, model.jobs[0].state, model.jobs[0].message], ['Report', 'failed', 'no LaTeX']);
	});

	test('a job without steps reports its detail; the list keeps the last finished jobs', () => {
		const { model } = jobs();
		const drawings = model.start({ title: 'Drawings' });
		drawings.report('S-03 (3 of 12)');
		assert.strictEqual(model.jobs[0].detail, 'S-03 (3 of 12)');
		for (let i = 0; i < FINISHED_JOBS_KEPT + 3; i++) {
			model.start({ title: `job ${i}` }).end('done');
		}
		// The running job stays, whatever its age.
		assert.strictEqual(model.jobs.length, FINISHED_JOBS_KEPT + 1);
		assert.ok(model.jobs.some(j => j.id === drawings.id && j.state === 'running'));
		drawings.end('done');
		assert.strictEqual(model.jobs.length, FINISHED_JOBS_KEPT);
	});

	test('durations', () => {
		assert.deepStrictEqual([formatDuration(5), formatDuration(125), formatDuration(3730)], ['0:05', '2:05', '1:02:10']);
	});

	test('status bar keeps sticky attention jobs across newer done jobs until dismissed; other jobs hide after timeout', () => {
		const { model, tick } = jobs();
		let changes = 0;
		store.add(model.onDidChange(() => changes++));

		const doneJob = model.start({ title: 'Build' });
		doneJob.end('done');
		assert.deepStrictEqual(statusJob(model.jobs, 1_000)?.hideInMs, FINISHED_SHOWN_MS);
		tick(FINISHED_SHOWN_MS);
		assert.strictEqual(statusJob(model.jobs, 1_000 + FINISHED_SHOWN_MS), undefined);

		// Non-sticky failed job keeps the 15 s timeout behaviour.
		const plainFail = model.start({ title: 'Report' });
		plainFail.end('failed', 'no LaTeX');
		assert.strictEqual(statusJob(model.jobs, 1_000 + FINISHED_SHOWN_MS)?.hideInMs, FINISHED_SHOWN_MS);
		tick(FINISHED_SHOWN_MS);
		assert.strictEqual(statusJob(model.jobs, 1_000 + FINISHED_SHOWN_MS * 2), undefined);

		// Sticky failed job stays indefinitely until dismissed.
		const stickyFail = model.start({ title: 'Run All' });
		assert.strictEqual(statusJob(model.jobs, 1_000 + FINISHED_SHOWN_MS * 2)?.job.id, stickyFail.id);
		stickyFail.end('failed', 'step 6 failed', undefined, { needsAttention: true });
		tick(FINISHED_SHOWN_MS * 10);
		const sticky = statusJob(model.jobs, 1_000 + FINISHED_SHOWN_MS * 12);
		assert.strictEqual(sticky?.job.id, stickyFail.id);
		assert.strictEqual(sticky?.hideInMs, undefined);

		// A newer done job (drawings, export, report) runs on top, then the undismissed sticky failure stays.
		const drawings = model.start({ title: 'Drawings' });
		assert.strictEqual(statusJob(model.jobs, 1_000 + FINISHED_SHOWN_MS * 12)?.job.id, drawings.id);
		drawings.end('done');
		assert.strictEqual(statusJob(model.jobs, 1_000 + FINISHED_SHOWN_MS * 12)?.job.id, stickyFail.id);
		tick(FINISHED_SHOWN_MS / 2);
		assert.strictEqual(statusJob(model.jobs, 1_000 + FINISHED_SHOWN_MS * 12.5)?.job.id, stickyFail.id);

		// Dismissing the sticky job falls back to the remaining timed display of the newer job, then hides.
		const beforeDismiss = changes;
		model.dismiss(stickyFail.id);
		assert.strictEqual(changes, beforeDismiss + 1);
		assert.strictEqual(statusJob(model.jobs, 1_000 + FINISHED_SHOWN_MS * 12.5)?.job.id, drawings.id);
		assert.strictEqual(statusJob(model.jobs, 1_000 + FINISHED_SHOWN_MS * 12.5)?.hideInMs, FINISHED_SHOWN_MS / 2);
		tick(FINISHED_SHOWN_MS / 2);
		assert.strictEqual(statusJob(model.jobs, 1_000 + FINISHED_SHOWN_MS * 13), undefined);

		// Warning-with-attention (e.g. noBars or failing checks) is also sticky until dismissed.
		const warningJob = model.start({ title: 'Run All' });
		warningJob.end('warning', 'design 3 pass, 1 fail', undefined, { needsAttention: true });
		const exportJob = model.start({ title: 'Export' });
		exportJob.end('done');
		tick(FINISHED_SHOWN_MS * 2);
		const stickyWarning = statusJob(model.jobs, 1_000 + FINISHED_SHOWN_MS * 15);
		assert.strictEqual(stickyWarning?.job.id, warningJob.id);
		assert.strictEqual(stickyWarning?.hideInMs, undefined);
		model.dismiss(warningJob.id);
		assert.strictEqual(statusJob(model.jobs, 1_000 + FINISHED_SHOWN_MS * 15), undefined);
	});
});

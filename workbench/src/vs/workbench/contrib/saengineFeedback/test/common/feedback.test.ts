/*---------------------------------------------------------------------------------------------
 *  Copyright (c) SAEngine contributors. All rights reserved.
 *  Licensed under the AGPL-3.0-only license. See LICENSE in the repository root for license information.
 *--------------------------------------------------------------------------------------------*/

import assert from 'assert';
import { ensureNoDisposablesAreLeakedInTestSuite } from '../../../../../base/test/common/utils.js';
import { anonymise, buildReport, emailRequest, FEEDBACK_DESTINATION, formProblem, issueRequest, MAX_MAILTO_LENGTH, MAX_URL_LENGTH, reconcileOpenSessions, removeOpenSession } from '../../common/feedback.js';

suite('SAEngine feedback and diagnostics', () => {
	ensureNoDisposablesAreLeakedInTestSuite();

	const form = { kind: 'bug' as const, title: 'Design stops', description: 'It stops at storey 7.', steps: '1. Run All', email: '' };

	test('the report holds only what was ticked, and says where it goes', () => {
		const report = buildReport(form, {}, { version: '0.0.49', os: 'win32 10 x64' });
		assert.strictEqual(report.title, '[Bug] Design stops');
		assert.ok(report.body.includes('Steps to reproduce'));
		assert.ok(!report.body.includes('Diagnostics'));
		const request = issueRequest(report);
		assert.ok(request.url.startsWith(`${FEEDBACK_DESTINATION.url}?title=`));
		assert.strictEqual(request.clipboard, undefined);
	});

	test('a long report goes by the clipboard', () => {
		const report = buildReport({ ...form, description: 'x'.repeat(MAX_URL_LENGTH) }, {}, { version: '1', os: 'os' });
		const request = issueRequest(report);
		assert.ok(request.url.length <= MAX_URL_LENGTH);
		assert.strictEqual(request.clipboard, report.body);
	});

	test('a private report is an e-mail to the developers, by the clipboard when long', () => {
		const report = buildReport(form, {}, { version: '1', os: 'os' });
		assert.ok(emailRequest(report).url.startsWith(`mailto:${FEEDBACK_DESTINATION.privateEmail}?subject=`));
		const long = buildReport({ ...form, description: 'x'.repeat(MAX_MAILTO_LENGTH) }, {}, { version: '1', os: 'os' });
		const request = emailRequest(long);
		assert.ok(request.url.length <= MAX_MAILTO_LENGTH);
		assert.strictEqual(request.clipboard, long.body);
	});

	test('the form needs a title and a description', () => {
		assert.ok(formProblem({ ...form, title: ' ' }));
		assert.ok(formProblem({ ...form, description: '' }));
		assert.ok(formProblem({ ...form, email: 'not-an-email' }));
		assert.strictEqual(formProblem(form), undefined);
	});

	test('anonymising removes folders, names and e-mail addresses', () => {
		const text = anonymise('C:\\Users\\rahim\\Projects\\Tower A\\08 FEM failed; /home/rahim/x; mail rahim@example.com; Tower A opened', {
			home: 'C:\\Users\\rahim', userName: 'rahim', projectRoot: 'C:\\Users\\rahim\\Projects\\Tower A', projectName: 'Tower A',
		});
		assert.ok(!/rahim|Tower A/i.test(text), text);
		assert.ok(text.includes('<project>') && text.includes('<email>') && text.includes('<home>'), text);
	});

	test('open-session tracking only flags a crash when a previous session was not removed on shutdown', () => {
		const first = reconcileOpenSessions([], 's1', 1);
		assert.strictEqual(first.crashed, false);
		assert.deepStrictEqual(first.next, ['s1']);

		// Clean reload / folder switch removes s1 before the reloaded window starts.
		const afterCleanReload = reconcileOpenSessions(removeOpenSession(first.next, 's1'), 's2', 1);
		assert.strictEqual(afterCleanReload.crashed, false);
		assert.deepStrictEqual(afterCleanReload.next, ['s2']);

		// Multiple windows: one closes cleanly while another remains open.
		const secondWindow = reconcileOpenSessions(afterCleanReload.next, 's3', 2);
		assert.strictEqual(secondWindow.crashed, false);
		assert.deepStrictEqual(secondWindow.next, ['s2', 's3']);
		const afterOneCloses = reconcileOpenSessions(removeOpenSession(secondWindow.next, 's2'), 's4', 2);
		assert.strictEqual(afterOneCloses.crashed, false);
		assert.deepStrictEqual(afterOneCloses.next, ['s3', 's4']);

		// Unclean exit leaves the previous session behind.
		const afterCrash = reconcileOpenSessions(afterCleanReload.next, 's3', 1);
		assert.strictEqual(afterCrash.crashed, true);
		assert.deepStrictEqual(afterCrash.next, ['s3']);
	});
});

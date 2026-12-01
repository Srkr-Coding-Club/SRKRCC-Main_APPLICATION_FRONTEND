import { readFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';
import { helper, signIn, uniqueEmail } from './live';

/**
 * Member details on a payment step, end to end against the real backend: the organizer sets the host college and turns
 * on T-shirt sizes, the stay question and a question of their own; the leader fills them in (a stay only for the member
 * from another college) and edits them while the payment waits; the organizer counts them, corrects them, verifies the
 * payment and can still edit after; the leader then can't; the export lists every member.
 * The payment itself is seeded (its screenshot upload needs the S3 stand-in, covered by file-uploads.live.spec.ts).
 */
const SLUG = `details-${Date.now().toString(36)}`;
const HOST = 'SRKR Engineering College';
const admin = uniqueEmail('admin');
const leader = uniqueEmail('lena');
const inside = uniqueEmail('ira');
const outside = uniqueEmail('omar');
const shots = 'test-results/live-artifacts/payment-step-details';

const state = () => helper<{ config: any; host_college: string; answers: Record<string, Record<string, string>>; payment: string | null }>('step_details_state', SLUG);
test.describe.configure({ mode: 'serial' });

let ids: Record<string, number>;

test.beforeAll(() => {
  helper('create_user', admin, '--verified', '--staff', '--role', 'ADMIN', '--first-name', 'Ada');
  helper('create_user', leader, '--verified', '--complete', '--first-name', 'Lena');
  helper('create_user', inside, '--verified', '--complete', '--first-name', 'Ira');
  helper('create_user', outside, '--verified', '--complete', '--first-name', 'Omar');
  helper('make_step_details_hackathon', SLUG, leader, inside, outside);
  ids = {
    leader: helper<{ id: number }>('get_user', leader).id,
    inside: helper<{ id: number }>('get_user', inside).id,
    outside: helper<{ id: number }>('get_user', outside).id,
  };
});

test('the organizer sets the host college and the member details of the step', async ({ page }) => {
  await signIn(page, admin);
  await page.goto(`/hackathons/${SLUG}/manage?tab=registration`);
  await page.getByLabel('Host college').fill(HOST);
  await page.getByRole('button', { name: /Save registration controls/ }).click();
  await expect.poll(() => state().host_college).toBe(HOST);

  await page.goto(`/hackathons/${SLUG}/manage?tab=payments`);
  await page.getByRole('button', { name: /^Edit$/ }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('switch', { name: /T-shirt size for every member/ }).click();
  await dialog.getByRole('switch', { name: /Stay the night before/ }).click();
  await dialog.getByRole('button', { name: /Add question/ }).click();
  await dialog.getByLabel('Question', { exact: true }).fill('Food preference');
  await dialog.getByLabel('Options (comma separated, for "Pick one")').fill('Veg, Non-veg');
  // Answer type: the shared FormSelect listbox
  await dialog.getByRole('button', { name: /Short answer/ }).click();
  await page.getByRole('option', { name: 'Pick one' }).click();
  await page.screenshot({ path: `${shots}/1-admin-step-form.png`, fullPage: true });
  await dialog.getByRole('button', { name: 'Save' }).click();
  await expect(dialog).toBeHidden();

  const { config } = state();
  expect(config.tshirt).toMatchObject({ enabled: true, required: true });
  expect(config.accommodation).toMatchObject({ enabled: true });
  expect(config.questions).toEqual([expect.objectContaining({ key: 'food_preference', type: 'select', options: ['Veg', 'Non-veg'], audience: 'all' })]);
});

test('the leader is asked about each member, a stay only for the member from another college', async ({ page }) => {
  await signIn(page, leader);
  await page.goto(`/hackathons/${SLUG}/dashboard`);
  await expect(page.getByText('Member details')).toBeVisible();
  const field = (who: number, key: string) => page.locator(`[id$="-details-${who}-${key}"]`);
  await expect(field(ids.leader, 'tshirt_size')).toBeVisible();
  await expect(field(ids.leader, 'stay_needed')).toHaveCount(0);
  await expect(field(ids.inside, 'stay_needed')).toHaveCount(0);
  await expect(field(ids.outside, 'stay_needed')).toBeVisible();
  await expect(page.getByText('from another college')).toHaveCount(1);

  await expect(field(ids.outside, 'stay_gender')).toHaveCount(0);
  await field(ids.outside, 'stay_needed').selectOption('Yes');
  await expect(field(ids.outside, 'stay_gender')).toBeVisible();
  await expect(field(ids.outside, 'stay_arrival')).toBeVisible();

  await page.getByLabel(/Transaction ID/).fill('UPI-TRY');
  await page.getByRole('button', { name: /Submit payment/ }).click();
  await expect(page.getByText('Still to fill in:')).toBeVisible();
  await expect(page.getByText(/T-shirt size \(Lena/)).toBeVisible();
  await expect(page.getByText(/Gender \(for the hostel\) \(Omar/)).toBeVisible();
  await page.screenshot({ path: `${shots}/2-leader-pay-form.png`, fullPage: true });
  expect(state().payment).toBeNull();
});

test('while the payment waits the leader fills and edits the details; members only read them', async ({ browser }) => {
  helper('add_step_payment', SLUG);
  const page = await browser.newPage();
  await signIn(page, leader);
  await page.goto(`/hackathons/${SLUG}/dashboard`);
  await expect(page.getByText('Waiting for the organizers')).toBeVisible();
  await page.getByRole('button', { name: /Edit details/ }).click();
  const id = (who: number, key: string) => `[id$="-edit-${who}-${key}"]`;
  await page.locator(id(ids.leader, 'tshirt_size')).selectOption('M');
  await page.locator(id(ids.inside, 'tshirt_size')).selectOption('L');
  await page.locator(id(ids.outside, 'tshirt_size')).selectOption('S');
  await page.locator(id(ids.outside, 'stay_needed')).selectOption('Yes');
  await page.locator(id(ids.outside, 'stay_gender')).selectOption('Male');
  await page.locator(id(ids.outside, 'stay_arrival')).fill('2026-12-17T21:30');
  await page.locator(id(ids.leader, 'food_preference')).selectOption('Veg');
  await page.getByRole('button', { name: 'Save details' }).click();
  await expect(page.getByRole('button', { name: /Edit details/ })).toBeVisible();
  await expect(page.getByRole('cell', { name: '17 Dec, 9:30 pm' })).toBeVisible();
  await page.screenshot({ path: `${shots}/3-leader-saved.png`, fullPage: true });

  const answers = state().answers;
  expect(answers[leader]).toEqual({ tshirt_size: 'M', food_preference: 'Veg' });
  expect(answers[inside]).toEqual({ tshirt_size: 'L' });
  expect(answers[outside]).toEqual({ tshirt_size: 'S', stay_needed: 'Yes', stay_gender: 'Male', stay_arrival: '2026-12-17T21:30' });
  await page.close();

  const member = await browser.newPage();
  await signIn(member, outside);
  await member.goto(`/hackathons/${SLUG}/dashboard`);
  await expect(member.getByText(/Your team leader fills these in/)).toBeVisible();
  await expect(member.getByRole('button', { name: /Edit details/ })).toHaveCount(0);
  await expect(member.getByRole('cell', { name: 'Male' })).toBeVisible();
  await member.close();
});

test('the organizer sees the counts, corrects a member, verifies, and can still edit after', async ({ page }) => {
  await signIn(page, admin);
  await page.goto(`/hackathons/${SLUG}/manage?tab=payments`);
  const summary = page.getByRole('region', { name: 'Member details summary' });
  await expect(summary.getByText('1 team, 3 members')).toBeVisible();
  await expect(summary.getByText('Arrivals (stay)')).toBeVisible();
  await summary.getByRole('tab', { name: 'Verified only' }).click();
  await expect(summary.getByText('0 teams, 0 members')).toBeVisible();
  await page.screenshot({ path: `${shots}/4-admin-summary.png`, fullPage: true });

  await page.getByRole('button', { name: /Edit details/ }).click();
  await page.locator(`[id$="-details-${ids.inside}-tshirt_size"]`).selectOption('XL');
  await page.getByRole('button', { name: 'Save details' }).click();
  await expect.poll(() => state().answers[inside]?.tshirt_size).toBe('XL');

  await page.getByRole('button', { name: /^Verify$/ }).click();
  await expect.poll(() => state().payment).toBe('VERIFIED');
  await page.getByRole('button', { name: /Edit details/ }).click();
  await page.locator(`[id$="-details-${ids.leader}-tshirt_size"]`).selectOption('XXL');
  await page.getByRole('button', { name: 'Save details' }).click();
  await expect.poll(() => state().answers[leader]?.tshirt_size).toBe('XXL');

  const waiting = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Export member details' }).click();
  await page.getByRole('menuitem', { name: /CSV/ }).click();
  const file = await waiting;
  const text = await readFile((await file.path())!, 'utf-8');
  expect(file.suggestedFilename()).toMatch(new RegExp(`^${SLUG}-member-details-`));
  const lines = text.trim().split(/\r?\n/);
  expect(lines).toHaveLength(4);
  expect(lines[0]).toContain('T-shirt size');
  expect(lines.find((line) => line.includes('Omar'))).toMatch(/Vishnu Institute of Technology,Yes,S,Yes,Male/);
});

test('once verified the leader can no longer edit the details', async ({ page }) => {
  await signIn(page, leader);
  await page.goto(`/hackathons/${SLUG}/dashboard`);
  await expect(page.getByText('Paid · verified')).toBeVisible();
  await expect(page.getByText(/ask the organizers to change them/)).toBeVisible();
  await expect(page.getByRole('button', { name: /Edit details/ })).toHaveCount(0);
  await expect(page.getByRole('cell', { name: 'XXL' })).toBeVisible();
  await page.screenshot({ path: `${shots}/5-leader-locked.png`, fullPage: true });
});

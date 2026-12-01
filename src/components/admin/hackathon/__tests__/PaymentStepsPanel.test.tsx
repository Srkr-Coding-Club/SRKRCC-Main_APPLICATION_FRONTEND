import React from 'react';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const { admin, toast } = vi.hoisted(() => ({
  admin: {
    paymentSteps: vi.fn(), rounds: vi.fn(), paymentStepQueue: vi.fn(), verifyStepPayment: vi.fn(), rejectStepPayment: vi.fn(), remindPaymentStep: vi.fn(),
    saveTeamStepDetails: vi.fn(), createPaymentStep: vi.fn(),
  },
  toast: { success: vi.fn(), error: vi.fn() },
}));
vi.mock('@/lib/api/hackathons', () => ({
  hackathonApi: { admin, exportFile: vi.fn(), stepPaymentScreenshotLink: vi.fn(), paymentStepQrLink: vi.fn() },
  apiErrorMessage: (err: any, fallback = 'Something went wrong') => err?.message || fallback,
}));
vi.mock('@/context/ToastContext', () => ({ useToast: () => ({ toast }) }));

import { PaymentStepsPanel } from '../PaymentStepsPanel';

const counts = { due: 2, unpaid: 1, pending: 1, verified: 0, rejected: 0 };
const stepInfo = {
  id: 3, name: 'Phase 2 fee', round: 7, round_name: 'Idea round', round_published: true, fee_per_person: 200, affiliate_fee_per_person: 100,
  deadline: null, payment_note: '', required_for_projects: true, is_active: true, order: 1, qr: null, counts,
  member_details: {}, member_questions: [] as any[],
};
const quote = { members: [{ user_id: 1, name: 'Asha', affiliate: true, fee: 100 }, { user_id: 2, name: 'Meena', affiliate: false, fee: 200 }], total: 300 };
const queue = {
  step: stepInfo,
  rows: [
    {
      team_id: 1, team_name: 'Alpha', leader_name: 'Asha', leader_email: 'a@x.io', leader_phone: '', quote, due: false,
      payment: {
        id: 9, status: 'PENDING', amount: 300, breakdown: quote.members, transaction_id: 'UPI-1', reason: '', submitted_at: '', reviewed_at: null,
        screenshot: null, reviewed_by: null, duplicate_reference: true,
      },
      details: null as any,
    },
    { team_id: 2, team_name: 'Beta', leader_name: 'Ravi', leader_email: '', leader_phone: '', quote, due: true, payment: null, details: null as any },
  ],
  summary: null as any,
};

const sizeQuestion = { key: 'tshirt_size', label: 'T-shirt size', type: 'select', options: ['S', 'M', 'L'], required: true, audience: 'all' };
const detailsBlock = {
  questions: [sizeQuestion], members: [{ user_id: 1, name: 'Asha', outside: false }, { user_id: 2, name: 'Meena', outside: true }],
  answers: { 1: { tshirt_size: 'M' } }, editable: true, complete: false,
};
const withDetails = () => ({
  step: { ...stepInfo, member_questions: [sizeQuestion] },
  rows: queue.rows.map((row) => ({ ...row, details: detailsBlock })),
  summary: {
    submitted: { teams: 1, members: 2, incomplete_teams: 1, questions: [{ key: 'tshirt_size', label: 'T-shirt size', counts: [{ option: 'M', count: 1 }] }], arrivals: [{ hour: '2026-12-17T21:00:00', count: 2 }] },
    verified: { teams: 0, members: 0, incomplete_teams: 0, questions: [{ key: 'tshirt_size', label: 'T-shirt size', counts: [{ option: 'M', count: 0 }] }], arrivals: [] },
  },
});

beforeEach(() => {
  Object.values(admin).forEach((fn) => fn.mockReset());
  admin.paymentSteps.mockResolvedValue([stepInfo]);
  admin.rounds.mockResolvedValue([]);
  admin.paymentStepQueue.mockResolvedValue(queue);
});
afterEach(() => cleanup());

describe('PaymentStepsPanel', () => {
  it('lists the teams that have to pay with what they owe and flags a reused reference', async () => {
    render(<PaymentStepsPanel slug="demo" canEdit={false} />);
    expect(await screen.findByText('Alpha')).toBeTruthy();
    expect(screen.getAllByText(/2 members, 1 affiliate · owes ₹300/)).toHaveLength(2);
    expect(screen.getByText('also used on another payment')).toBeTruthy();
    expect(screen.getByText('Not paid')).toBeTruthy();
    expect(screen.queryByRole('button', { name: /Add payment step/ })).toBeNull();
  });

  it('marks a waiting payment from a team that no longer owes the step', async () => {
    render(<PaymentStepsPanel slug="demo" canEdit={false} />);
    expect(await screen.findByText(/No longer owes this step/)).toBeTruthy();
  });

  it('reloads the list when a decision fails, e.g. another organizer decided first', async () => {
    admin.verifyStepPayment.mockRejectedValue(new Error('This payment was already verified.'));
    render(<PaymentStepsPanel slug="demo" canEdit />);
    fireEvent.click(await screen.findByRole('button', { name: /Verify/ }));
    await waitFor(() => expect(admin.paymentStepQueue).toHaveBeenCalledTimes(2));
  });

  it('offers a retry when the payments cannot be loaded', async () => {
    admin.paymentStepQueue.mockRejectedValueOnce(new Error('Network down')).mockResolvedValue(queue);
    render(<PaymentStepsPanel slug="demo" canEdit={false} />);
    fireEvent.click(await screen.findByRole('button', { name: /Try again|Retry/ }));
    expect(await screen.findByText('Alpha')).toBeTruthy();
  });

  it('verifies a payment', async () => {
    admin.verifyStepPayment.mockResolvedValue(queue);
    render(<PaymentStepsPanel slug="demo" canEdit />);
    fireEvent.click(await screen.findByRole('button', { name: /Verify/ }));
    await waitFor(() => expect(admin.verifyStepPayment).toHaveBeenCalledWith('demo', 9));
  });

  it('needs a reason to reject', async () => {
    admin.rejectStepPayment.mockResolvedValue(queue);
    render(<PaymentStepsPanel slug="demo" canEdit />);
    fireEvent.click(await screen.findByRole('button', { name: /^Reject$/ }));
    const reject = screen.getByRole('button', { name: 'Reject payment' }) as HTMLButtonElement;
    expect(reject.disabled).toBe(true);
    fireEvent.change(screen.getByLabelText(/Why is it being rejected/), { target: { value: 'Blurry' } });
    fireEvent.click(reject);
    await waitFor(() => expect(admin.rejectStepPayment).toHaveBeenCalledWith('demo', 9, 'Blurry'));
  });

  it('sets up the member details with a new step', async () => {
    admin.createPaymentStep.mockResolvedValue(stepInfo);
    render(<PaymentStepsPanel slug="demo" canEdit />);
    fireEvent.click(await screen.findByRole('button', { name: /Add payment step/ }));
    fireEvent.click(screen.getByRole('switch', { name: /T-shirt size for every member/ }));
    fireEvent.click(screen.getByRole('switch', { name: /Stay the night before/ }));
    fireEvent.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(admin.createPaymentStep).toHaveBeenCalled());
    expect(admin.createPaymentStep.mock.calls[0][1].member_details).toEqual({
      tshirt: { enabled: true, required: true, sizes: ['XS', 'S', 'M', 'L', 'XL', 'XXL', '3XL'] },
      accommodation: { enabled: true, required: true },
      questions: [],
    });
  });

  it('counts the member details and lets an organizer correct a team', async () => {
    const full = withDetails();
    admin.paymentStepQueue.mockResolvedValue(full);
    admin.saveTeamStepDetails.mockResolvedValue(full);
    render(<PaymentStepsPanel slug="demo" canEdit={false} />);
    expect(await screen.findByText('Arrivals (stay)')).toBeTruthy();
    expect(screen.getByText(/1 with details missing/)).toBeTruthy();
    fireEvent.click(screen.getByRole('tab', { name: 'Verified only' }));
    expect(screen.getByText(/0 teams, 0 members/)).toBeTruthy();

    fireEvent.click(screen.getAllByRole('button', { name: /Edit details/ })[0]);
    fireEvent.change(screen.getByLabelText('T-shirt size', { selector: '#team-1-details-2-tshirt_size' }), { target: { value: 'L' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save details' }));
    await waitFor(() => expect(admin.saveTeamStepDetails).toHaveBeenCalledWith('demo', 3, 1, { 1: { tshirt_size: 'M' }, 2: { tshirt_size: 'L' } }));
  });
});

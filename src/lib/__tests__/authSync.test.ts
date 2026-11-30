import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { clearAuthSession, fetchAndSyncCurrentUser, fetchCurrentEmailVerification, getStoredUser, setStoredUser } from '../auth';

const signedIn = { id: 1, email: 'ada@srkr.ac.in', username: 'ada', first_name: 'Ada', role: 'ADMIN' as const };

beforeEach(() => {
  localStorage.clear();
  // Drop any /auth/me reuse cache left by the previous test.
  clearAuthSession();
  setStoredUser(signedIn);
});
afterEach(() => { vi.unstubAllGlobals(); });

describe('fetchAndSyncCurrentUser', () => {
  it('keeps the club ID and membership status the server sends, so the signed-in bar can show them', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ ...signedIn, last_name: 'Min', club_id: '26SCC014', membership_status: 'ACTIVE' }) }));
    const user = await fetchAndSyncCurrentUser();
    expect(user).toMatchObject({ club_id: '26SCC014', membership_status: 'ACTIVE', last_name: 'Min' });
    expect(getStoredUser()).toMatchObject({ club_id: '26SCC014', membership_status: 'ACTIVE' });
  });

  it('does not invent a club ID for someone without one', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ ...signedIn }) }));
    const user = await fetchAndSyncCurrentUser();
    expect(user?.club_id).toBeUndefined();
  });

  it('shares one /auth/me/ request across concurrent callers', async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ ...signedIn, last_name: 'Min' }),
    });
    vi.stubGlobal('fetch', fetchMock);
    const [a, b] = await Promise.all([fetchAndSyncCurrentUser(), fetchAndSyncCurrentUser()]);
    expect(a?.email).toBe(signedIn.email);
    expect(b?.email).toBe(signedIn.email);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

describe('fetchCurrentEmailVerification', () => {
  const verification = { mode: 'banner', verified: false, blocked: false };

  it('reads the verification state from the same /auth/me/ request the sign-in sync makes', async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => ({ ...signedIn, email_verification: verification }) });
    vi.stubGlobal('fetch', fetchMock);
    const [user, state] = await Promise.all([fetchAndSyncCurrentUser(), fetchCurrentEmailVerification()]);
    expect(user?.email).toBe(signedIn.email);
    expect(state).toEqual(verification);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('answers undefined, not "no state", when the server could not be reached', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('offline')));
    await expect(fetchCurrentEmailVerification()).resolves.toBeUndefined();
  });
});

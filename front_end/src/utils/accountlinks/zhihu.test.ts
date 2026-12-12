import { describe, expect, it } from 'vitest';

import { AccountLinks } from './collection';
import { AccountZhihu, normalizeZhihuId } from './zhihu';

const id = '000000000000000000000000000000ab';

describe('Zhihu identities', () => {
    it('normalizes hexadecimal strings without losing leading zeros', () => {
        expect(normalizeZhihuId(` ${id.toUpperCase()} `)).toBe(id);
        for (const invalid of ['', 'name', 'https://www.zhihu.com/people/user', 'a'.repeat(31), 'a'.repeat(33), 'g'.repeat(32)]) {
            expect(normalizeZhihuId(invalid)).toBeUndefined();
        }
        const links = new AccountLinks({
            summary: [{ id: 1, platform: 'z', identifier: id, userprofile: 1, verified: true }],
            B: null,
            x: null,
            m: null,
            c: null,
            a: null,
            w: null,
            q: null,
            z: { id, parent: 1, name: '', url_token: '', update_time: null },
        });
        expect(links.z?.id).toBe(id);
        expect(links.z?.update_time).toBeNull();
        expect(links.z?.profile).toBeUndefined();
        expect(links.verifiedSummary[0]?.identifier).toBe(id);
    });

    it('builds profile links only from a safe, current url_token', () => {
        const profile = new AccountZhihu({ id, parent: 1, name: 'Name', url_token: 'current_profile-1', update_time: '2026-12-12T00:00:00Z' });
        expect(profile.profile).toBe('https://www.zhihu.com/people/current_profile-1');
        expect(profile.update_time).toEqual(new Date('2026-12-12T00:00:00Z'));
        for (const invalid of ['../other', 'https://example.test', 'a/b', 'a?b', 'x'.repeat(65)]) {
            profile.url_token = invalid;
            expect(profile.profile).toBeUndefined();
        }
    });
});

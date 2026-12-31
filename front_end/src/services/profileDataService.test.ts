import { beforeEach, describe, expect, it, vi } from 'vitest';

import { fetchNFIOERecord } from './nfIOERankingService';
import { fetchProfileNFIOERecord, fetchProfileSaoleiRecords, fetchProfileThrpRecord, fetchProfileThrpRKCRecord, fetchProfileTPERecord, invalidateProfileData, profileDataRevision } from './profileDataService';
import { fetchSaoleiRecords } from './saoleiRankingService';
import type { SaoleiPlayerRecord, SaoleiRankingName } from './saoleiRankingService';
import { fetchThrpRecord } from './thrpRankingService';
import { fetchThrpRKCRecord } from './thrpRKCRankingService';
import { fetchTPERecord } from './tpeRankingService';

vi.mock('./saoleiRankingService', () => ({ fetchSaoleiRecords: vi.fn() }));
vi.mock('./thrpRankingService', () => ({ fetchThrpRecord: vi.fn() }));
vi.mock('./thrpRKCRankingService', () => ({ fetchThrpRKCRecord: vi.fn() }));
vi.mock('./tpeRankingService', () => ({ fetchTPERecord: vi.fn() }));
vi.mock('./nfIOERankingService', () => ({ fetchNFIOERecord: vi.fn() }));

describe('profile record cache', () => {
    beforeEach(() => {
        vi.resetAllMocks();
        invalidateProfileData(42);
    });

    it('shares pending and completed lightweight records, and invalidates without downloading', async () => {
        const data = {} as Record<SaoleiRankingName, SaoleiPlayerRecord>;
        vi.mocked(fetchSaoleiRecords).mockResolvedValue(data);
        const thrp = { player_id: 42, b: null, i: null, e: null, e_nf: null, ranks: { b: null, i: null, e: null, sum: null, e_nf: null } };
        vi.mocked(fetchThrpRecord).mockResolvedValue(thrp);
        const rkc = { player_id: 42, b: null, i: null, e: null, ranks: { b: null, i: null, e: null, sum: null } };
        vi.mocked(fetchThrpRKCRecord).mockResolvedValue(rkc);
        const tpe = { player_id: 42, i: null, i2: null, i3: null, e: null, e2: null, e3: null, ranks: { i: null, i2: null, i3: null, e: null, e2: null, e3: null, sum: null, sum2: null, sum3: null } };
        vi.mocked(fetchTPERecord).mockResolvedValue(tpe);
        const nfIOE = { player_id: 42, b: null, i: null, e: null, ranks: { b: null, i: null, e: null, sum: null } };
        vi.mocked(fetchNFIOERecord).mockResolvedValue(nfIOE);
        const first = fetchProfileSaoleiRecords(42);
        const firstThrp = fetchProfileThrpRecord(42);
        const firstRKC = fetchProfileThrpRKCRecord(42);
        const firstTPE = fetchProfileTPERecord(42);
        const firstNFIOE = fetchProfileNFIOERecord(42);
        expect(fetchProfileSaoleiRecords(42)).toBe(first);
        expect(fetchProfileThrpRecord(42)).toBe(firstThrp);
        expect(fetchProfileThrpRKCRecord(42)).toBe(firstRKC);
        expect(fetchProfileTPERecord(42)).toBe(firstTPE);
        expect(fetchProfileNFIOERecord(42)).toBe(firstNFIOE);
        await first;
        await firstThrp;
        expect(await fetchProfileSaoleiRecords(42)).toBe(data);
        expect(await fetchProfileThrpRecord(42)).toBe(thrp);
        expect(await firstRKC).toBe(rkc);
        expect(await fetchProfileThrpRKCRecord(42)).toBe(rkc);
        expect(fetchThrpRKCRecord).toHaveBeenCalledTimes(1);
        expect(await firstTPE).toBe(tpe);
        expect(await fetchProfileTPERecord(42)).toBe(tpe);
        expect(await firstNFIOE).toBe(nfIOE);
        expect(await fetchProfileNFIOERecord(42)).toBe(nfIOE);
        expect(fetchNFIOERecord).toHaveBeenCalledTimes(1);
        expect(fetchTPERecord).toHaveBeenCalledTimes(1);
        expect(fetchSaoleiRecords).toHaveBeenCalledTimes(1);
        expect(fetchThrpRecord).toHaveBeenCalledTimes(1);
        const version = profileDataRevision(42);
        invalidateProfileData(42);
        expect(profileDataRevision(42)).toBe(version + 1);
        expect(fetchSaoleiRecords).toHaveBeenCalledTimes(1);
        expect(fetchThrpRecord).toHaveBeenCalledTimes(1);
        await fetchProfileSaoleiRecords(42);
        await fetchProfileThrpRecord(42);
        await fetchProfileThrpRKCRecord(42);
        await fetchProfileTPERecord(42);
        await fetchProfileNFIOERecord(42);
        expect(fetchSaoleiRecords).toHaveBeenCalledTimes(2);
        expect(fetchThrpRecord).toHaveBeenCalledTimes(2);
        expect(fetchThrpRKCRecord).toHaveBeenCalledTimes(2);
        expect(fetchTPERecord).toHaveBeenCalledTimes(2);
        expect(fetchNFIOERecord).toHaveBeenCalledTimes(2);
    });

    it('allows retrying failures without deleting a newer request during invalidation', async () => {
        const old = Promise.withResolvers<Record<SaoleiRankingName, SaoleiPlayerRecord>>();
        vi.mocked(fetchSaoleiRecords).mockReturnValueOnce(old.promise).mockResolvedValue({} as Record<SaoleiRankingName, SaoleiPlayerRecord>);
        const previous = fetchProfileSaoleiRecords(42);
        const rejected = expect(previous).rejects.toThrow('old request');
        invalidateProfileData(42);
        const current = fetchProfileSaoleiRecords(42);
        old.reject(new Error('old request'));
        await rejected;
        expect(fetchProfileSaoleiRecords(42)).toBe(current);
        invalidateProfileData(42);
        vi.mocked(fetchSaoleiRecords).mockRejectedValueOnce(new Error('network'));
        await expect(fetchProfileSaoleiRecords(42)).rejects.toThrow('network');
        await fetchProfileSaoleiRecords(42);
        expect(fetchSaoleiRecords).toHaveBeenCalledTimes(4);
    });
});

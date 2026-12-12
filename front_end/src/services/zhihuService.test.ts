import { AxiosHeaders } from 'axios';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { addAccountLink } from './accountLinkService';
import { refreshZhihuProfile } from './zhihuService';

import $axios from '@/http';

const id = '000000000000000000000000000000ab';
const result = { status: 'UPDATED', update_time: '2026-12-12T00:00:00Z' };

describe('Zhihu account transport and shared task polling', () => {
    const originalAdapter = $axios.defaults.adapter;
    afterEach(() => {
        $axios.defaults.adapter = originalAdapter;
        vi.useRealTimers();
    });

    it('submits the ID as a form string using real Axios serialization', async () => {
        $axios.defaults.adapter = (config) => {
            expect(config.url).toBe('/api/accountlink/create/');
            expect(String(config.data)).toBe(`platform=z&identifier=${id}`);
            expect(config.headers.getContentType()).toBe('application/x-www-form-urlencoded');
            return Promise.resolve({ data: { id: 1, platform: 'z', identifier: id, userprofile: 1, verified: false }, status: 200, statusText: 'OK', headers: new AxiosHeaders(), config });
        };
        await expect(addAccountLink('z', id)).resolves.toMatchObject({ identifier: id, verified: false });
    });

    it('enqueues a bodyless refresh and uses the shared task polling route', async () => {
        vi.useFakeTimers();
        const controller = new AbortController();
        const paths: string[] = [];
        $axios.defaults.adapter = (config) => {
            paths.push(config.url ?? '');
            expect(config.signal).toBe(controller.signal);
            if (config.method === 'post') {
                expect(config.data).toBeUndefined();
                return Promise.resolve({ data: { id: 'task', status: 'READY', return_value: null }, status: 202, statusText: 'Accepted', headers: new AxiosHeaders(), config });
            }
            return Promise.resolve({ data: { id: 'task', status: 'SUCCESSFUL', return_value: result }, status: 200, statusText: 'OK', headers: new AxiosHeaders(), config });
        };
        const pending = refreshZhihuProfile(id, controller.signal);
        await vi.advanceTimersByTimeAsync(2000);
        await expect(pending).resolves.toEqual(result);
        expect(paths).toEqual([`/api/accountlink/zhihu/${id}/refresh`, '/api/accountlink/zhihu/tasks/task']);
    });
});

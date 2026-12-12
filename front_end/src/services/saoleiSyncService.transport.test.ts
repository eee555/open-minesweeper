import { AxiosHeaders } from 'axios';
import { afterEach, describe, expect, it } from 'vitest';

import { refreshSaoleiCatalogue, setSaoleiAutoSync } from './saoleiSyncService';

import $axios from '@/http';

describe('Saolei JSON request serialization', () => {
    const originalAdapter = $axios.defaults.adapter;
    const originalContentType = $axios.defaults.headers['Content-Type'];
    afterEach(() => {
        $axios.defaults.adapter = originalAdapter;
    });

    it.each([false, true])('sends the auto-sync preference as a JSON boolean (enabled=%s)', async (enabled) => {
        $axios.defaults.adapter = (config) => {
            expect(config.url).toBe('/api/accountlink/saolei/101/settings');
            expect(config.method).toBe('post');
            expect(String(config.data)).toBe(JSON.stringify({ auto_sync: enabled }));
            expect(config.headers.getContentType()).toBe('application/json');
            return Promise.resolve({ data: { id: 101, auto_sync: enabled }, status: 200, statusText: 'OK', headers: new AxiosHeaders(), config });
        };
        await expect(setSaoleiAutoSync(101, enabled)).resolves.toMatchObject({ auto_sync: enabled });
        expect($axios.defaults.headers['Content-Type']).toBe(originalContentType);
    });

    it.each([false, true])('sends the catalogue refresh mode as a JSON boolean (full=%s)', async (full) => {
        $axios.defaults.adapter = (config) => {
            expect(config.url).toBe('/api/accountlink/saolei/101/sync/start');
            expect(config.method).toBe('post');
            expect(String(config.data)).toBe(JSON.stringify({ full }));
            expect(config.headers.getContentType()).toBe('application/json');
            const data = { id: 'catalogue-task', status: 'SUCCESSFUL', return_value: { status: 'SYNCED', video_update_time: '2026-12-10T00:00:00Z' } };
            return Promise.resolve({ data, status: 202, statusText: 'Accepted', headers: new AxiosHeaders(), config });
        };
        await refreshSaoleiCatalogue(101, full);
        expect($axios.defaults.headers['Content-Type']).toBe(originalContentType);
    });
});

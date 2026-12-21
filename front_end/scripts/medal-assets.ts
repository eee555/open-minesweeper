import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';

import manifest from '@jasonweng03/minesweeper-medals/dist/manifest.json' with { type: 'json' };
import type { Plugin } from 'vite';

export function medalAssets(): Plugin {
    const root = new URL('../node_modules/@jasonweng03/minesweeper-medals/dist/', import.meta.url);
    const images = new Map<string, Buffer>();
    for (const [path, hash] of Object.entries(manifest)) {
        if (!(/^(?:medal-marks|medals(?:\/difficulty)?)\/[\w-]+\.webp$/).test(path)) throw new Error(`Invalid medal path: ${path}`);
        const source = readFileSync(new URL(path, root));
        if (createHash('sha256').update(source).digest('hex') !== hash) throw new Error(`Medal checksum mismatch: ${path}`);
        images.set(`assets/${path}`, source);
    }
    return {
        name: 'medal-assets',
        configureServer(server) {
            server.middlewares.use((req, res, next) => {
                const path = req.url?.split('?')[0];
                const { base } = server.config;
                if (path === undefined || !path.startsWith(base) || (req.method !== 'GET' && req.method !== 'HEAD')) {
                    next();
                    return;
                }
                const source = images.get(path.slice(base.length));
                if (!source) {
                    next();
                    return;
                }
                res.setHeader('Content-Type', 'image/webp');
                res.setHeader('Content-Length', source.length);
                res.end(req.method === 'HEAD' ? undefined : source);
            });
        },
        generateBundle() {
            for (const [fileName, source] of images) this.emitFile({ type: 'asset', fileName, source });
        },
    };
}

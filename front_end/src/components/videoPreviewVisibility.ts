import type { TippyComponent } from 'vue-tippy';

type PreviewInstance = NonNullable<TippyComponent['tippy']>;

let activePreview: PreviewInstance | undefined;

export function activateVideoPreview(instance: PreviewInstance): void {
    if (activePreview === instance) return;
    activePreview?.hide();
    activePreview = instance;
}

export function releaseVideoPreview(instance: PreviewInstance | undefined): void {
    if (activePreview === instance) activePreview = undefined;
}

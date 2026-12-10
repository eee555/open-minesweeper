import { notifyError, notifySuccess } from '@/services/notification';

export async function copyToClipboard(str: string): Promise<void> {
    try {
        await navigator.clipboard.writeText(str);
        notifySuccess({ titleKey: 'msg.copyToClipboardSuccess' });
    } catch (err) {
        notifyError({ titleKey: 'msg.copyToClipboardFail' });
        throw err;
    }
}

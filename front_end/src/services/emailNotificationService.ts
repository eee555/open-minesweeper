import $axios from '@/http';
import type { UserLanguage } from '@/utils/userprofile';

export const emailNotificationTypes = [
    { type: 'staff_media_review', flag: 1, staff: true },
    { type: 'staff_video_frozen', flag: 2, staff: true },
    { type: 'staff_video_plain', flag: 4, staff: true },
    { type: 'staff_account_link_review', flag: 8, staff: true },
    { type: 'staff_identifier_unsafe', flag: 16, staff: true },
    { type: 'user_media_verified', flag: 32, staff: false },
    { type: 'user_media_rejected', flag: 64, staff: false },
    { type: 'user_video_frozen', flag: 128, staff: false },
    { type: 'user_video_unfrozen', flag: 256, staff: false },
    { type: 'user_tournament_awarded', flag: 512, staff: false },
    { type: 'user_player_verified', flag: 1024, staff: false },
    { type: 'user_account_linked', flag: 2048, staff: false },
    { type: 'staff_tournament_review', flag: 4096, staff: true },
    { type: 'staff_tournament_cancelled', flag: 8192, staff: true },
    { type: 'user_tournament_approved', flag: 16384, staff: false },
    { type: 'user_tournament_cancelled', flag: 32768, staff: false },
] as const;

export type EmailNotificationType = typeof emailNotificationTypes[number]['type'];
export interface EmailNotificationChange {
    type: EmailNotificationType;
    enabled: boolean;
}

export interface EmailNotificationChanges {
    changes?: EmailNotificationChange[];
    language?: UserLanguage;
}

export interface EmailNotificationSettings {
    email_notification_mask: number;
    language: UserLanguage;
}

export async function saveEmailNotifications(settings: EmailNotificationChanges): Promise<EmailNotificationSettings> {
    const { data } = await $axios.patch<EmailNotificationSettings>('/api/userprofile/email-notifications', settings, { headers: { 'Content-Type': 'application/json' } });
    return data;
}

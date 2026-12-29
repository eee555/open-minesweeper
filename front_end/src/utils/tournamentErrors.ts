import { isAxiosError } from 'axios';

export function isTournamentBusyError(error: unknown): boolean {
    return isAxiosError<{ object?: string; category?: string }>(error) && error.response?.status === 409 && error.response.data?.object === 'tournament' && error.response.data.category === 'busy';
}

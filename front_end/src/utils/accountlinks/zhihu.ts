export function normalizeZhihuId(value: string): string | undefined {
    const id = value.trim().toLowerCase();
    return (/^[0-9a-f]{32}$/u).test(id) ? id : undefined;
}

export interface AccountZhihuResponse {
    id: string;
    parent: number;
    name: string;
    url_token: string;
    update_time: string | null;
}

export class AccountZhihu {
    public id = '';
    public name = '';
    public url_token = '';
    public update_time: Date | null = null;

    public constructor(data?: AccountZhihuResponse) {
        if (data === undefined) return;
        this.id = data.id;
        this.name = data.name;
        this.url_token = data.url_token;
        this.update_time = data.update_time === null ? null : new Date(data.update_time);
    }

    public get profile(): string | undefined {
        return (/^[A-Za-z0-9_-]{1,64}$/u).test(this.url_token) ? `https://www.zhihu.com/people/${this.url_token}` : undefined;
    }
}

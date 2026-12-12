import { Classic95Icon } from '@/utils/assets';

const saoleiProfile = (id: string | number): string => 'http://saolei.wang/Player/Index.asp?Id=' + id;
const msgamesProfile = (id: string | number): string => 'https://minesweepergame.com/profile.php?pid=' + id;
const womProfile = (id: string | number): string => 'https://minesweeper.online/player/' + id;
const qqProfile = (id: string | number): string => 'https://user.qzone.qq.com/' + id;
const bilibiliProfile = (id: string | number): string => 'https://space.bilibili.com/' + id;
const mineracerProfile = (): string => 'https://mineracer.com/';
const discordProfile = (id: string | number): string => 'https://discord.com/users/' + id;
// 95经典扫雷是微信小游戏，没有公开的个人主页。
const classicProfile = (): string => 'https://mg.xiean.net:6789/';

export const AccountLinkPlatform = {
    Bilibili: 'B',
    Classic: 'x',
    Discord: 'd',
    GitHub: 'g',
    Mineracer: 'm',
    MSGames: 'a',
    QQ: 'q',
    Saolei: 'c',
    WoM: 'w',
    Zhihu: 'z',
} as const;
export type AccountLinkPlatform = typeof AccountLinkPlatform[keyof typeof AccountLinkPlatform];

export const manualAccountLinkPlatforms = [
    AccountLinkPlatform.Bilibili,
    AccountLinkPlatform.Discord,
    AccountLinkPlatform.MSGames,
    AccountLinkPlatform.QQ,
    AccountLinkPlatform.Saolei,
    AccountLinkPlatform.WoM,
    AccountLinkPlatform.Zhihu,
] as const;

export const privateAccountLinkPlatforms = [AccountLinkPlatform.QQ, AccountLinkPlatform.Discord] as const;

interface AccountLinkPlatformProfile {
    id: AccountLinkPlatform;
    src: string;
    mask: boolean;
    isPrivate: boolean;
    url: string;
    profile?: (id: string | number) => string;
}

export const platformlist = {
    [AccountLinkPlatform.Saolei]: {
        id: AccountLinkPlatform.Saolei,
        src: 'https://saolei.wang/icon.svg',
        mask: false,
        isPrivate: false,
        url: 'http://saolei.wang/',
        profile: saoleiProfile,
    },
    [AccountLinkPlatform.MSGames]: {
        id: AccountLinkPlatform.MSGames,
        src: 'https://minesweepergame.com/favicon.ico',
        mask: false,
        isPrivate: false,
        url: 'https://minesweepergame.com/',
        profile: msgamesProfile,
    },
    [AccountLinkPlatform.WoM]: {
        id: AccountLinkPlatform.WoM,
        src: 'https://minesweeper.online/img/minesweeper-online.svg',
        mask: false,
        isPrivate: false,
        url: 'https://minesweeper.online/',
        profile: womProfile,
    },
    [AccountLinkPlatform.Bilibili]: {
        id: AccountLinkPlatform.Bilibili,
        src: 'https://www.bilibili.com/favicon.ico',
        mask: false,
        isPrivate: false,
        url: 'https://www.bilibili.com/',
        profile: bilibiliProfile,
    },
    [AccountLinkPlatform.Zhihu]: {
        id: AccountLinkPlatform.Zhihu,
        src: 'https://cdn.jsdelivr.net/npm/@fortawesome/fontawesome-free@6.7.2/svgs/brands/zhihu.svg',
        mask: true,
        isPrivate: false,
        url: 'https://www.zhihu.com/',
    },
    [AccountLinkPlatform.Mineracer]: {
        id: AccountLinkPlatform.Mineracer,
        src: 'https://mineracer.com/favicon.svg',
        mask: false,
        isPrivate: false,
        url: 'https://mineracer.com/',
        profile: mineracerProfile,
    },
    [AccountLinkPlatform.Classic]: {
        id: AccountLinkPlatform.Classic,
        src: Classic95Icon,
        mask: false,
        isPrivate: false,
        url: 'https://mg.xiean.net:6789/',
        profile: classicProfile,
    },
    // GitHub 主页需先按数字 ID 获取当前 login；不能把公开 JSON 接口当作个人主页。
    [AccountLinkPlatform.GitHub]: {
        id: AccountLinkPlatform.GitHub,
        src: 'https://cdn.jsdelivr.net/npm/@fortawesome/fontawesome-free@6.7.2/svgs/brands/github.svg',
        mask: true,
        isPrivate: false,
        url: 'https://github.com/',
    },
    [AccountLinkPlatform.QQ]: {
        id: AccountLinkPlatform.QQ,
        src: 'https://wiki.connect.qq.com/wp-content/uploads/2013/10/03_qq_symbol-1-250x300.png',
        mask: false,
        isPrivate: true,
        url: 'https://im.qq.com/index/',
        profile: qqProfile,
    },
    // Font Awesome Free Brands SVG via jsDelivr; CSS mask follows the theme color.
    [AccountLinkPlatform.Discord]: {
        id: AccountLinkPlatform.Discord,
        src: 'https://cdn.jsdelivr.net/npm/@fortawesome/fontawesome-free@6.7.2/svgs/brands/discord.svg',
        mask: true,
        isPrivate: true,
        url: 'https://discord.com/',
        profile: discordProfile,
    },
} satisfies Record<AccountLinkPlatform, AccountLinkPlatformProfile>;

export const platforms = Object.values(platformlist);

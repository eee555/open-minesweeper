---
title: Tournaments - Open Minesweeper
description: Points, identifiers, replay visibility rules and automatic uploading for Golden Sheep Cups, Mini Golden Sheep Cups and Weekly Tournaments.
---

# Minesweeper Tournaments

The website supports Golden Sheep Cups, Mini Golden Sheep Cups, Speed Weekly, Efficiency Weekly and [Custom Tournaments](./general-tournament.md). Players can apply to host a custom tournament; its host submits results rather than having the website calculate them from replays.

To register or upload tournament replays you need either a real name on your profile or verification by a verified player. A verified player can verify you by entering your site ID: there is no request or approval, and you cannot remove the relation yourself. Staff and superuser roles alone do not grant access. Verification is maintained by administrators; if it is removed, a real-name user can still take part.

For Mini Golden Sheep Cups, you can choose next to the tournament token whether the organizer may show your results on their website. This choice only applies during the tournament and does not affect results or replay visibility on this site.

## Tournament Points

Ranking points are awarded after tournament results are finalized. Converting prize money into points is not yet supported.

Personal bests are tracked separately for Golden Sheep Cups, Mini Golden Sheep Cups, Speed Weekly and Efficiency Weekly, counting only awarded tournaments. The tournament ranking selector provides an overall table and a separate table for each type.

### Ranking Points

Ranking points = tournament coefficient / rank. For example, 5th place in a Weekly Tournament earns 50 / 5 = 10 points.

Custom tournaments instead distribute an administrator-set budget using the host's raw scores. They do not track personal bests.

| Tournament | Coefficient |
| --- | --- |
| Golden Sheep Cup | 1000 |
| Mini Golden Sheep Cup | 300 |
| Speed Weekly | 50 |
| Efficiency Weekly | 50 |

### Point Decay

Current points decay over time, halving every 2 years. Historical totals are unaffected.

## Tournament Replays

Tournament replays are hidden by default: they are excluded from public replay lists and leaderboards, but you can still view your own. They become public after awards, unless they also belong to another unawarded tournament. Cancelled tournaments do not prevent disclosure.

After cancellation, a background task reveals the tournament's replays no earlier than one hour later. Replays kept hidden by another tournament remain hidden, and the task queue may delay publication further.

New replays imported into an already-ended personal session are public immediately. If they also enter another personal session that has not ended, that session's hiding rules still apply.

### Visibility Across Multiple Tournaments

If a replay belongs to multiple tournaments, once one is awarded, other users can see its results through that tournament's complete data export and individual participant pages, even if another tournament keeps it hidden.

Other users still cannot play or download the replay. The exception for viewing results applies only after awards, not simply when the tournament ends.

### Manual Reveal

On your profile's replay list, open a replay row's three-dot menu and choose "Reveal video".

**Revealed replays cannot be hidden again, and disclosure applies to every tournament they belong to.** They still count toward tournament results and do not use your replay quota.

## Automatically Uploading Tournament Replays {#auto-upload}

Automatic uploading requires a browser that supports folder access. During your participation window, select a replay folder, check interval and filter level to upload matching new replays. Each filter level includes all preceding conditions. Level 2 is the default.

When first selecting a folder, choose whether to upload only new replays or also process existing ones. Keep the tournament page open; automatic uploading stops when you leave it.

Unsupported or expired versions and review warnings skip automatic uploading. You can select these replays for manual upload on your profile page. Red status errors and unsupported modes cannot be uploaded.

### Weekly Tournaments

1. All tournament videos: includes your [tournament identifier](./identifier.md#tournament-token). AVF is not supported.
2. Supported tournament videos: Intermediate or Expert replays in Standard mode. Efficiency Weekly additionally requires `Time / IOE²` below 60 for Intermediate or 240 for Expert.
3. Score-improving videos: the replay improves your best 5 Intermediate or 2 Expert results. Speed Weekly compares time; Efficiency Weekly compares `Time / IOE²`.

### Golden Sheep Cup

1. All tournament videos: AVF replays must have a nonempty player identifier that exactly matches your registered Arbiter identifier. Other software must include this [tournament's identifier](./identifier.md#tournament-token).
2. Supported levels and modes: Beginner, Intermediate, or Expert in Standard mode.
3. 3BV minimum met: at least 10 for Beginner, 30 for Intermediate, and 100 for Expert.

### Mini Golden Sheep Cup

The filters are the same as for the Golden Sheep Cup: AVF replays need a registered Arbiter identifier, while other software must include this tournament's identifier. Only Beginner, Intermediate and Expert replays in Standard mode count, with 3BV minimums of 10, 30 and 100. Scores use the best 10 Beginner, 5 Intermediate and 3 Expert replays.

Personal replays cannot be refreshed while automatic uploading is running, and must finish loading before it can start. If you have installed the website as an app and your browser supports it, the app icon shows a badge while replays are being processed.

## Frequently Asked Questions

### Why is my uploaded replay missing from my live results?

- Only replays marked "Valid" count toward your score. Pending, frozen and identifier-mismatched replays do not count.
- [Tournament identifiers](./identifier.md#tournament-token) must match exactly, including capitalization, spaces and invisible characters.
- In MetaSweeper, use the separate [tournament identifier](./identifier.md#tournament-token) field. Do not append it to your regular identifier.
- Some tournaments start your participation window as soon as you register. Upload before your own window ends.

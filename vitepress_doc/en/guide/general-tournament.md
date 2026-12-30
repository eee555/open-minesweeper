---
title: Custom Tournaments - Open Minesweeper
description: Registration windows, host exports, JSON result imports and awards for custom tournaments.
---

# Custom Tournaments

Players set the rules. The website collects replays and displays results submitted by the host; **it does not calculate results or ranks from replays**.

## Applications and Registration

Choose "Host a tournament" on the tournament list. Applications require administrator approval, and each host may have only one pending application. Hosting and registration require the same [identity eligibility](./tournament.md) as replay uploads.

Tournament names, descriptions, external player names and result column labels must pass text moderation.

**Names, descriptions and translations, the schedule, registration mode, personal duration, early host data access and Arbiter/AVF support can only be edited while awaiting approval; approval freezes them.** The editor's default language applies only to the current editing session, validation and preview; it is not saved as the tournament's display language. Empty translations are omitted.

- **Fixed schedule**: register early; everyone shares a token, revealed only when the personal window starts.
- **Personal window**: register during the tournament to start immediately. Your window is capped at the tournament end, and you receive a personal token.

Registering again does not extend your window or replace the token. Arbiter/AVF support is off by default; hosts may enable it in the application. When enabled, register an Arbiter identifier during your window; otherwise AVF replays cannot enter the tournament. Other replays use the [tournament identifier](./identifier.md#tournament-token). Eligibility uses **upload time**, not the end time stored in the replay.

## Host Exports and Results

"Allow host access to data before the tournament ends" affects the host only: **it does not publish live results or replays**. Without it, the host must wait until the tournament ends. After awards, anyone can export data. Failed exports must restart from the beginning.

1. Define and save result columns under "Result display". `key` identifies a JSON property; `label` is only the displayed heading. Types are video, boolean, date, string and number.
2. Download a JSON template, fill it outside the website, then import it. Compare the import with saved results side by side, switching both between table and JSON.
3. Choose "Save imported results". Importing alone does not save. A failed row pauses saving; retrying skips rows already saved in that import. Missing players are not deleted or cleared.

Every row requires `rank`, `rank_score` and `row_data`. Rank allows ties and gaps; `rank_score` is the raw score used to distribute points, independent of rank. Players without submitted results appear last and receive no points. Saving replaces all three fields for that player.

```json
{
  "tournament_id": 42,
  "results": [
    {
      "user_id": 123,
      "rank": 1,
      "rank_score": 10,
      "row_data": {
        "best_video": {"id": 456, "text": "Best replay"},
        "qualified": true,
        "completed_at": "2026-12-27T12:00:00+00:00",
        "note": "Example note",
        "total": {"value": 12.5, "text": "12.500"}
      }
    }
  ]
}
```

Define the matching column types before using these `row_data` keys. Empty cells may be omitted or set to `null`. Number cells sort by `value` and display `text`; dates require a timezone. Headings allow 20 characters, cell text 40.

**Changing columns does not convert or clean existing results.** After changing a key or type, or deleting a column, the host is responsible for correcting and reimporting inconsistent results.

## Manual Participants and Removal

Manual participants cover entries from other platforms or participation channels, as well as records for past tournaments. Hosts may add them only after the whole tournament ends and before awards, with no award task queued or running. The host supplies a personal window and token; the whole window must lie within the tournament window. Results are saved separately under "Result display".

Site users are linked to an existing account by user ID. External players have no account on this website and use a case-sensitive name unique within this tournament: result files use `user_id: null` and `display_name`. Adding the same identity again returns the existing registration without replacing its window, token or results.

The host may delete a registration **only if it has no tournament replays** and its personal window ended at least five minutes ago. Deletion is blocked while awards are queued or running. The player may then register again under the normal rules. For players with replays, adjust rank or raw score for penalties instead.

## Points and Awards

Administrators set the point budget, initially zero. Each player's points are:

`round up (budget × individual raw score ÷ total raw score)`

External players consume a share but receive no account credit. Rounding each share up can exceed the budget. Empty tournaments or a zero total raw score may still be awarded without distributing points.

After the tournament ends, the host reviews the saved results and confirms awards. Unsaved imports are excluded. Processing starts no earlier than one hour after confirmation; edits are blocked while waiting or processing, but data remains readable. **Results and participants freeze after awards; disqualification is unavailable.** Administrators may still adjust the budget and recalculate points from the frozen raw scores.

The end time alone does not reveal replays. Awards apply the [multi-tournament visibility rules](./tournament.md#tournament-replays). Only administrators may cancel a custom tournament; approved tournaments cannot be cancelled from one hour before the start until the end.

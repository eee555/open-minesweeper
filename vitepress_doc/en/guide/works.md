---
title: Creations - Open Minesweeper
description: Submission, review, rubies and heat rules for promoting Bilibili content, Zhihu articles, Saolei.wang posts, GitHub repositories and Gists on Open Minesweeper.
---

# Creations

[Open the Creations page](https://openms.top/#/works)

The **Creations** page lists the minesweeper creations collected on this site: Bilibili videos, Bilibili articles, Zhihu articles, Saolei.wang posts, GitHub repositories and Gists. **Only approved creations appear here.** The table defaults to **Submitted at**, newest first. The three-line button beside the time heading switches between **Submitted at** and **Published at**, including the dates shown in the column. Click the other headings to sort by **Current heat** or **Total likes**. Filter by type and language, then scroll down to load more. Changing the sort or filters starts the list again; there is no page-number navigation. Clicking a Bilibili video title opens an in-site preview; other titles open the original link. The icon before each title shows the source platform.

The language filter offers Chinese, English, Spanish and Other. Other includes custom and unspecified languages; clear the filter to see all languages.

If you create content and want to promote it here, these are the rules most likely to catch you out:

- You must [link and verify](./account-links.md) your account on the source platform before submitting.
- A link can only be submitted once, even if the submission was rejected.
- There is no delete button: you cannot take down an approved creation yourself.
- Pending and rejected creations are hidden from Creations, but visible to everyone on your profile and in the database pages.

## Submitting a creation

Click **Submit** at the top right of the Creations page, choose the platform and type, enter the **Creation ID**, and choose Chinese, English or Spanish, or enter another language. GitHub defaults to English; Bilibili, Saolei.wang and Zhihu default to Chinese. Your explicit choice takes priority. You can paste a full link or just the ID: a BV id for Bilibili videos, a numeric id for Bilibili articles and Saolei.wang posts (leading zeros do not matter, so `cv01646742` and `cv1646742` are the same article). You do not enter the title or publish time. A moderator enters them for Zhihu articles; other sources normally supply them automatically.

::: tip When the source site is temporarily unavailable
Bilibili and Saolei.wang submissions are kept and shown as **Title to be filled**. A moderator fills in the title and verifies the external account during review. A GitHub fetch failure creates no submission; retry later. An invalid link, a wrong type or a malformed ID is rejected outright and leaves no record.
:::

### Zhihu articles

Choose **Zhihu article** and enter the numeric article ID or `https://zhuanlan.zhihu.com/p/{articleID}`. Only individual articles authored by your linked account are accepted. Owning the column does not establish article authorship. Whole columns and answers are excluded.

Zhihu submissions immediately show **Title to be filled**. A moderator checks the article and manually enters the title, author ID and publish time. Authorship is checked during review; an article by someone other than your linked account cannot be approved.

### GitHub repositories

Link your GitHub account, choose **GitHub repository**, and enter `OWNER/REPO` or the full repository URL. Only public, non-fork repositories owned by that personal account are accepted. Organization repositories and repositories you only collaborate on are excluded. The publish time is the repository creation time; language still refers to the creation's natural language.

Renaming a repository does not make it a new creation or allow resubmission. Clicking its title loads the current repository link; click again to retry after a failure. If your browser blocks the new window, click the title again after the link loads. GitHub stars do not count toward feeding or heat on this site.

### GitHub Gists

Link your GitHub account, choose **GitHub Gist**, and enter a Gist ID, `OWNER/ID` or the full Gist URL. Only public gists owned by that account are accepted, including forks; secret gists are excluded. The publish time is the Gist creation time. The saved title is `OWNER/ID` at submission and does not follow later description or username changes.

The Gist API response must not exceed **500 KB** when submitting, including file content and other metadata. You can keep a small file, temporarily remove large files, submit, then restore them. Total file size below 500 KB does not guarantee that the response fits. Size is not checked again after submission; the creation links directly to the Gist's current content.

### Link your account first

You need a **verified** account link on the source platform to submit. The author must match that account; Zhihu authorship is checked during review. External author IDs are used to verify ownership and are not additionally stored in creation records or shown on the Creations page.

Bilibili videos and articles need a verified Bilibili link; Saolei.wang posts need a verified Saolei.wang link; Zhihu articles need a verified Zhihu link. See [Account Links](./account-links.md) for how to link an account. **Creator-platform links are public**: once you promote a creation, that external account is publicly connected to your identity on this site. If you do not plan to promote creations, there is no need to link one, and we do not recommend it.

::: warning One link, one submission
The same external URL cannot be submitted twice, **even if the earlier submission was rejected**. Only a moderator permanently deleting the record frees the link. Check the link and type before submitting.
:::

## Review and where creations appear

| Place | What you see |
| --- | --- |
| Creations | Approved creations only |
| **Creations** on a profile and in the database pages | Every status, including Pending review and Rejected; rejected creations also show the reason and the moderator who rejected them, to all visitors |
| **Creations** on the rankings page | Approved creations only, totalled per author; it is not a per-creation ranking |

Creations has no **Pending review** section. After submitting, check the **Creations** tab on your own profile. A pending creation does not enter the Creations page or the rankings; when it is approved, any likes it already received are counted at once.

::: warning You cannot delete your own creation
Before approval, the only way to withdraw a creation is to ask a moderator to reject it. Once approved, a creation is final: its title and other details cannot be changed either. Only a moderator can permanently delete an approved creation, which is also the only case where the link becomes reusable.
:::

## Feeding and heat

Once logged in, click **Feed** in the **Total likes** column to spend one ruby. Rubies accumulate with the age of your account: one for every full 24 hours since registration, whether or not you log in, and unused rubies never expire. Hover over the button to see your balance.

- **Current heat**: each feed adds about 1, then keeps 99% per day. Decay is continuous, so older creations slide down naturally.
- **Total likes**: the number of feeds, which never decays. It is reset to zero if the creation is rejected.

Each account can make at most 10 successful feeds per day, counted in UTC days (so the limit resets at 00:00 UTC, not at your local midnight); failed feeds do not count. Feeding your own creation is allowed.

::: warning Rejection refunds rubies, not your daily allowance
When a creation is rejected, the rubies spent on it are refunded, but the feeds already used that day are not returned.
:::

## Frequently Asked Questions

### Why can't I find my creation after submitting?
A creation appears on the Creations page only after a moderator approves it. Check the **Creations** tab on your profile; a **Rejected** creation shows its rejection reason there.

### Why do I see "this creation has already been submitted"?
That external URL already has a submission record, including rejected ones. It cannot be resubmitted, and rewriting the link format is not a workaround.

### Why is the title "Title to be filled"?
A moderator needs to complete this creation's metadata and verify ownership of the external account during review.

### Why didn't the ranking change after I fed a creation?
**Current heat** decays by 1% per day and creations were fed at different times; sorting by **Total likes** shows the raw, non-decaying count. The Creations page order updates on the next reload, so you can use the refresh button at the top right.

### I linked my account, so why can't I submit?
Check that the link has been verified by a moderator and that the creation's author is the same external account. See [Account Links](./account-links.md).

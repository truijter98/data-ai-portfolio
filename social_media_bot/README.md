# 7 · Automated social media account with an approval queue

**Business question:** can a niche content account run largely by itself, without ever posting something wrong, duplicated or off-brand?

The design is borrowed from trading systems (project 8): **AI writes, code checks, a human approves.** No agent has a publish button.

## One run (three times a day, scheduled)

```
Sources ──► Scanners ──► Fact sheet ──► Caption writer ──► Publication check ──► Approval ──► Publish
(stats,      on this day,   numbers the     LLM or template     code, not AI:        phone        official APIs
 history)    milestones,    post may use                        facts, banned        (approve /   only
             countdown                                          terms, duplicates,   discard)
                                                                length, daily limit
```

| Control | Why |
|---|---|
| Every number in a caption must appear in the fact sheet | LLMs invent statistics; a wrong number in public can't be unseen |
| Banned terms (betting, odds, rumours) | Brand safety and platform rules |
| Duplicate detection across runs | Scheduled jobs re-run; the same post twice looks like a broken bot |
| Daily limit per platform | Platform rate limits and audience fatigue |
| Kill switch (`KILL_SWITCH` file) | Stops everything without touching code or schedules |
| Human approval per post | Trust is earned per content category before anything goes fully automatic |

## Example

On 27 November the scanner finds two milestones close to a round number and one "on this day" record. Nine captions (three stories × three platforms) pass the checks and wait for approval. Running the same day again rejects all nine as duplicates, and the platforms whose daily limit is reached are reported as well.

## Run

```bash
python -m social_media_bot.pipeline --today 2026-11-27                 # build the approval queue
python -m social_media_bot.pipeline --today 2026-11-27 --approve-all   # demo: approve and dry-run publish
```

Captions come from Claude (`claude-haiku-5-5`, cheap enough for a few euros a month) when `ANTHROPIC_API_KEY` is set, otherwise from templates. The publication check is the same in both modes.

## Real-world version

My own version of this runs on public baseball statistics on a GitHub Actions schedule. It renders image cards for posts and stories and sends each post to Telegram with approve / edit / discard buttons. This portfolio version uses a fictional league so the data can be shared freely.

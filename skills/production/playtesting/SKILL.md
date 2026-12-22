---
name: playtesting
description: Plans and runs playtests and turns them into fixes - session scripts with think-aloud and silent observation, how to avoid leading players, what to record, telemetry events worth logging, survey questions, and converting notes into a prioritised fix list. Use when the user says "playtest my game", "how do I run a playtest", "what should I ask testers", "players are confused", "add analytics events", "telemetry for my game", "feedback survey" or "turn playtest notes into tasks".
---

# Playtesting

A playtest answers specific questions by watching real players, not by asking them what they think. Decide the
questions first, watch silently, record what players do and say at each moment, then group the observations into
problems ranked by how many players hit them and how badly. Telemetry adds numbers from many players; sessions explain
why the numbers look the way they do.

## Check first

- What the team wants to learn from this test (two or three questions, for example "do players understand the dash
  without a tutorial?", "where do they quit in level 2?"). Without questions, notes become a pile of opinions.
- Build state: a build that starts quickly, with known crashers fixed and a debug overlay hidden. Note the build
  version; every observation belongs to a build.
- Who the testers are. Friends and team members find bugs but are poor at judging difficulty and clarity; aim for at
  least some testers who match the target audience and have not seen the game.
- Privacy and consent: telemetry and recordings involve personal data. Ask the user what consent they collect and
  which laws apply where testers live; record only what is needed, and get consent before recording faces, voices or
  screens. Do not set up third-party analytics services or send data anywhere without the user's explicit decision.
- Other skills: `game-design-doc` for where findings go, genre skills for what to measure (difficulty curves,
  economies).

## Playbook

### 1. Plan the session (one page)

- Questions to answer (2-3).
- Tasks for the player, written as goals, not instructions: "Get as far as you can in the first area", not "Press
  shift to dash over the gap".
- Length: 20-45 minutes of play, plus 10 minutes of questions. Fatigue ruins the second hour.
- Number of testers: 5 per round finds most of the big problems; run another round after fixes rather than 15 testers
  at once.
- Roles: one facilitator who talks, one note-taker who never talks (solo developers record the screen and take notes
  afterwards).

### 2. Run it without leading

Say at the start (in your own words):
- "We are testing the game, not you. Anything confusing is the game's fault and helps us."
- "Please think aloud: say what you are looking at, trying and expecting."
- "I may not answer questions while you play, so I can see what the game teaches by itself. Ask anyway."

During play:
- Stay quiet. Do not explain, hint, or react to mistakes (no sighs, no laughing, no "ah, almost").
- If they stop talking, prompt neutrally: "What are you thinking now?", "What do you expect to happen?"
- If they ask a question, turn it back: "What do you think it does?" Answer only if they are completely stuck for
  2-3 minutes, and log that you intervened, because that is a finding.
- Never ask "Did you like it?" or "Was that too hard?" during play. Ask after, and open-ended.

### 3. What to record

Use a timestamped log, one line per observation, separating what happened from what it might mean:

```
time   | build | tester | area     | observed (fact)                                  | said (quote)                  | severity
03:12  | 0.4.1 | T3     | level 1  | jumped at the wall 4 times, did not try dash     | "how do I get over this?"     | high
07:40  | 0.4.1 | T3     | shop     | bought nothing, closed shop after 3 s            |                               | medium
```

Worth noting every time: confusion (pauses, repeated failed attempts, wandering), surprise, laughter, frustration,
deaths and their causes, things they ignored (tutorial text, pickups), things they tried that the game did not support,
and where they stopped or wanted to stop. Record the screen (and voice, with consent) so notes can be checked later.

Severity scale: **high** blocks progress or makes them want to quit; **medium** costs time or causes a wrong
belief; **low** is cosmetic or a one-off.

### 4. After-play questions and survey

Interview (open-ended, 5-10 minutes):
- "Describe the game to a friend in one or two sentences." (tests whether the pitch lands)
- "What was the most frustrating moment?" and "What was the best moment?"
- "Was there anything you wanted to do but couldn't?"
- "When did you feel you understood how to play?"
- "If you could change one thing, what would it be?"

Short written survey (for larger tests), 1-5 scale plus one free-text field each:
- "I understood what I was supposed to do." 
- "The controls did what I expected."
- "The difficulty felt fair."
- "I wanted to keep playing when the session ended."
- "How likely would you be to play this again?" (0-10)
- Background: games they play, hours per week, device used. Avoid collecting personal details the test does not need.

Ratings show direction across rounds; free text and observation show causes.

### 5. Telemetry events worth logging

Log events, not frames. Keep a small schema and version it:

```json
{"event": "level_end", "v": 1, "session": "a1b2c3", "build": "0.4.1", "t": 1734790000.5,
 "level": "1-2", "result": "death", "cause": "spike", "duration_s": 74.2, "x": 512, "y": 96}
```

| Event | Fields | Answers |
|---|---|---|
| `session_start` / `session_end` | build, platform, length | How long people play |
| `level_start` / `level_end` | level, result, duration, deaths | Where difficulty spikes, completion funnel |
| `death` | level, cause, position | Death heatmaps, unfair hazards |
| `tutorial_step` | step id, time to complete | Where teaching fails |
| `choice` / `purchase` | item id, price, currency left | Economy and pick rates |
| `quit_point` | screen, level, time since last progress | Where players give up |
| `settings_changed` | setting, value | Accessibility needs (subtitles, shake off) |

Rules:
- Use a random session id, not names or emails. Do not log free text typed by players.
- Write events to a local file first (one JSON object per line) and decide with the user, as a separate step, whether
  and where to upload. Uploading needs their consent flow and their chosen service.
- Analyse with simple scripts: completion funnel per level, median time per level, death counts by cause and position.
  A level where completion drops more than about 15-20% from the previous one is worth a session.

### 6. From notes to a prioritised fix list

1. Put every observation on its own line (sticky note, spreadsheet row).
2. Group lines that describe the same underlying problem. Name the problem, not the fix ("players don't notice the
   dash exists", not "add dash tutorial").
3. For each problem, count how many testers hit it and take the highest severity seen.
4. Score: `priority = testers_affected x severity_weight` (high 3, medium 2, low 1). Break ties by how early in the
   game it happens; early problems lose more players.
5. For the top problems, write one or two candidate fixes and the smallest one to try first.
6. Put fixes into the task list, note the problem and evidence, and record outcomes in the design doc change log.
7. Retest the same questions with new testers after the fixes; a fix is confirmed only when the problem stops
   appearing.

Bugs found during playtests go straight to the bug list with steps to reproduce; do not mix them with design problems.

## Pitfalls

| Symptom | Cause | Fix |
|---|---|---|
| Notes are opinions ("level 2 is bad") | No questions, no observation log | Plan questions; log facts with timestamps |
| Testers did fine but players struggle | Facilitator hinted or reacted | Stay silent; log interventions as findings |
| Feedback contradicts itself | Asked for solutions, not problems | Ask what happened and how it felt; design fixes yourself |
| Same issue every round | Fixes not retested, or the fix targeted a symptom | Name the underlying problem; retest the same question |
| Telemetry too noisy to use | Logging every frame or every input | Log a small set of meaningful events with a schema |
| Privacy complaint | Personal data or recordings without consent | Minimal data, random ids, consent before recording |
| Team testers only | Convenience | Add players who match the audience and have not seen the game |

## Done when

- [ ] A one-page plan lists 2-3 questions, tasks phrased as goals, session length and the build version.
- [ ] Sessions used think-aloud, the facilitator did not lead, and interventions were logged.
- [ ] Observations are in a timestamped log with severity; recordings exist only with consent.
- [ ] Telemetry events (if used) follow a small versioned schema, write locally, and contain no personal data; any
      upload was set up only after the user chose the service and consent flow.
- [ ] Problems are grouped, scored and turned into a prioritised fix list, and a retest is planned for the top fixes.

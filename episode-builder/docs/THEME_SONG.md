# Success Agent Daily theme: "Click In" (original, for Suno)

Original lyrics written for the Success Agent Daily. Paste them into Suno's **Custom** mode.
The pipeline uses three cuts from the finished song: a 10-second **intro
sting**, a 2–3 second **bumper**, and a 15–20 second **outro**.

## 1. Suno settings

**Title:** `Click In (Success Agent Daily Theme)`

**Style of Music** (pick one; A is the recommended default):

| | Style prompt (paste as-is) |
|---|---|
| **A: Morning funk-pop (recommended)** | `upbeat funk-pop news theme, 116 BPM, punchy brass stabs, tight live drums, slap bass, clavinet, bright synth plucks, confident gang-vocal hook, radio-clean mix, morning energy` |
| B: Boom-bap brief | `cinematic hip-hop news intro, 92 BPM, boom-bap drums, deep 808, ticking-clock percussion, string swells, confident half-sung male vocal, crisp mix` |
| C: Mountain West road anthem | `upbeat country-rock anthem, 124 BPM, driving acoustic and electric guitars, banjo roll, stomp-clap, big singalong chorus, wide-open road-trip feel` |

**Exclude styles** (if your plan has it): `slow, ballad, lo-fi, distorted vocals`

Generate 4 takes, keep the one whose first 6 seconds hit hardest. Then
make an **instrumental** version of the winner (Suno: "Instrumental" or
the stems/remix option on your plan) for the bumper and outro under voice.

## 2. Lyrics (paste into the Lyrics box)

```
[Intro]
[Brass hit]
(Click!)

[Chorus]
Click in, click in, the market's awake
Rates on the run, what's it gonna take?
Bots on the phone and the deals on the line
Click in, click in, thirty minutes, right on time

[Verse 1]
Coffee in the cupholder, keys on the dash
Showings at nine and a buyer with cash
Did the Fed hike, did the ten-year climb?
Give it to me straight, give it to me in time

[Pre-Chorus]
No fluff, no filler, no ten-minute intro
Just what moved, and where the market goes

[Chorus]
Click in, click in, the market's awake
Rates on the run, what's it gonna take?
Bots on the phone and the deals on the line
Click in, click in, thirty minutes, right on time

[Verse 2]
AI on the listings, AI on the leads
Some agents soar, some trip on the speed
Check every number, guard every wire
Keep a human in the loop when the stakes get higher

[Bridge]
From the Fed to the MLS
From the code to the close
We'll handle the rest

[Final Chorus]
Click in, click in, the market's awake
Rates on the run, what's it gonna take?
Bots on the phone and the deals on the line
Click in, click in, thirty minutes, right on time

[Outro]
Success Agent... Daily
(Click in)
[Brass button ending]
```

## 3. Cut the pieces the pipeline uses

Download the winning take as MP3 (`theme.mp3`) and the instrumental
(`theme-instrumental.mp3`), then:

```bash
# Intro sting: first 6 s of the vocal take, 1 s fade-out (the spoken intro line follows it)
ffmpeg -i theme.mp3 -t 6 -af "afade=t=out:st=5:d=1" intro-sting.mp3

# Bumper: a 2.5 s brass stab from the instrumental (adjust -ss to the hit you like)
ffmpeg -ss 0 -i theme-instrumental.mp3 -t 2.5 -af "afade=t=out:st=2:d=0.5" bumper.mp3

# Outro: the last 20 s of the vocal take, 1 s fade-in
ffmpeg -sseof -20 -i theme.mp3 -af "afade=t=in:d=1" outro.mp3
```

Upload them where the daily workflow looks for them:

```bash
gcloud storage cp intro-sting.mp3 bumper.mp3 outro.mp3 gs://$PODCLICK_GCS_BUCKET/assets/
```

For local runs, drop the same three files in `episode-builder/assets/`
(git-ignored).

## 3b. Background bed (techy, simple) and the topic-switch sound

The bed plays quietly under the whole episode, from the end of the intro
sting to the outro. Make it in Suno as a separate **instrumental** song
(Instrumental on, no lyrics):

```
minimal tech news bed, soft synth arpeggio, warm sub pulse, light glitchy
hi-hats, steady 100 BPM, calm and focused, no melody hooks, no drops, no
build-ups, no vocals, loopable, sits under a voice-over
```

Keep the take that stays the most even (no big build or drop: anything
that pulls attention fights the voice). Cut a 3-minute stretch with tiny
fades so the loop seam doesn't click:

```bash
ffmpeg -ss 15 -i bed-take.mp3 -t 180 -af "afade=t=in:d=0.05,afade=t=out:st=179.95:d=0.05" bed.mp3
gcloud storage cp bed.mp3 gs://$PODCLICK_GCS_BUCKET/assets/
```

Level: `PODCLICK_BED_VOLUME` (default `0.10`, about 20 dB under the voice).
Listen to the first episode in a car or on earbuds; nudge it to `0.07` if
the bed competes with the voice, `0.14` if you can't hear it. `0` turns it off.

**Topic-switch sound.** A short whoosh + blip plays between headline stories,
between parts of the Main Event, and at each segment change. The pipeline has
a built-in one; to make your own with ElevenLabs Sound Effects:

```bash
ELEVENLABS_API_KEY=… bun run make-sfx.ts
# listen to episode-builder/assets/transition-take-1..4.mp3, keep one as transition.mp3
gcloud storage cp episode-builder/assets/transition.mp3 gs://$PODCLICK_GCS_BUCKET/assets/
```

If `bumper.mp3` exists it plays at segment changes instead of the transition
sound. With the techy bed, the funk brass stab can clash: skip the bumper (or
delete it from the bucket) to use the same transition sound everywhere.
`PODCLICK_SFX=false` turns transitions off.

## 4. Rights check before launch

- Commercial use of Suno output needs a paid Suno plan, and recent terms
  tie commercial rights to songs downloaded from Suno itself on that plan.
  Generate and download the final take while subscribed and keep the
  receipt. Check Suno's current terms before publishing; they've changed
  more than once in 2026.
- Suno says commercial permission doesn't guarantee copyright protection
  for AI-generated music. Fine for a show theme; just don't expect to
  register it.
- Don't put artist names in the style prompt (Suno blocks them anyway, and
  it keeps the theme clearly original).

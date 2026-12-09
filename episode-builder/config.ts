/**
 * Podclick runtime configuration. Everything comes from env so the same code
 * runs locally (`bun run run.ts`) and in the scheduled
 * GitHub Actions workflow (.github/workflows/success-agent-daily.yml).
 */
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

/** episode-builder/ inside the PodclickAI repo. */
export const PODCLICK_DIR = path.dirname(fileURLToPath(import.meta.url));
export const REPO_ROOT = path.resolve(PODCLICK_DIR, "..");

/**
 * Local runs use the keys already in Podclick's .env (ANTHROPIC_API_KEY,
 * ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID, HEYGEN_API_KEY, ...). Anything set
 * in the shell or by GitHub Actions wins; the file only fills gaps.
 */
function loadPodclickEnv(file: string): void {
  if (!existsSync(file)) return;
  for (const raw of readFileSync(file, "utf8").split(/\r?\n/)) {
    const m = raw.match(/^\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$/);
    if (!m) continue;
    const [, key, rest] = m;
    if (process.env[key] !== undefined && process.env[key] !== "") continue;
    let value = rest.trim();
    const quote = value[0];
    if ((quote === '"' || quote === "'") && value.endsWith(quote) && value.length >= 2) value = value.slice(1, -1);
    else value = value.replace(/\s+#.*$/, "");
    process.env[key] = value;
  }
}
loadPodclickEnv(path.join(REPO_ROOT, ".env"));

function env(name: string, fallback = ""): string {
  const v = process.env[name];
  return v === undefined || v.trim() === "" ? fallback : v.trim();
}

function optionalFile(envName: string, defaultRel: string): string | null {
  const p = env(envName, path.join(PODCLICK_DIR, defaultRel));
  return existsSync(p) ? p : null;
}

export type TtsEndpoint = "dialogue" | "tts";

export const AVATAR_MODES = ["intro-outro", "none", "bookends", "full"] as const;
export type AvatarMode = (typeof AVATAR_MODES)[number];

function avatarModeFromEnv(): AvatarMode {
  const v = env("PODCLICK_AVATAR_MODE", "intro-outro");
  return (AVATAR_MODES as readonly string[]).includes(v) ? (v as AvatarMode) : "intro-outro";
}

export const config = {
  timezone: env("PODCLICK_TIMEZONE", "America/Denver"),
  outDir: path.resolve(PODCLICK_DIR, env("PODCLICK_OUT_DIR", ".episodes")),
  showBiblePath: path.join(PODCLICK_DIR, "docs/SHOW_BIBLE.md"),

  // Script writing + research (Claude). Credentials: ANTHROPIC_API_KEY, read by the SDK.
  model: env("PODCLICK_MODEL", "claude-opus-5-5"),
  hostName: env("PODCLICK_HOST_NAME", "JP"),
  minWords: Number(env("PODCLICK_MIN_WORDS", "4200")),
  maxWords: Number(env("PODCLICK_MAX_WORDS", "5300")),

  // Voice (ElevenLabs).
  elevenApiKey: env("ELEVENLABS_API_KEY"),
  elevenBaseUrl: env("ELEVENLABS_BASE_URL", "https://api.elevenlabs.io"),
  hostVoiceId: env("ELEVENLABS_VOICE_ID"),
  analystVoiceId: env("ELEVENLABS_VOICE_ID_2"),
  /**
   * eleven_v4 (Sept 2026) runs on Text to Dialogue: up to 10 voices, 10,000 characters per request.
   * eleven_v3 is the fallback (5,000 characters per request; also works on the plain TTS endpoint).
   */
  elevenModel: env("ELEVENLABS_MODEL", env("ELEVENLABS_MODEL_ID", "eleven_v4")),
  elevenEndpoint: (env("ELEVENLABS_ENDPOINT", "dialogue") === "tts" ? "tts" : "dialogue") as TtsEndpoint,
  elevenOutputFormat: env("ELEVENLABS_OUTPUT_FORMAT", "mp3_44100_128"),
  /** Per-request character cap. 4,000 fits both v3 (5,000) and v4 (10,000) and keeps retries cheap. */
  chunkChars: Number(env("ELEVENLABS_CHUNK_CHARS", "4000")),
  /** Let the writer use sparse ElevenLabs audio tags like [pause] (v3/v4 models only). */
  audioTags: env("ELEVENLABS_AUDIO_TAGS", "false") === "true",

  // Music (Suno theme cuts). Optional: missing files are skipped.
  introMusic: optionalFile("PODCLICK_MUSIC_INTRO", "assets/intro-sting.mp3"),
  bumperMusic: optionalFile("PODCLICK_MUSIC_BUMPER", "assets/bumper.mp3"),
  outroMusic: optionalFile("PODCLICK_MUSIC_OUTRO", "assets/outro.mp3"),
  /** Background bed under the voice: a simple, techy instrumental loop. Optional. */
  bedMusic: optionalFile("PODCLICK_MUSIC_BED", "assets/bed.mp3"),
  /** Bed level under the voice, as a gain on the bed file (0.10 ≈ -20 dB). Set it by ear; 0 = off. */
  bedVolume: Number(env("PODCLICK_BED_VOLUME", "0.10")),

  // Transition sound between topics (and between segments when there's no bumper).
  sfx: {
    enabled: env("PODCLICK_SFX", "true") === "true",
    /** Your own sound (e.g. from episode-builder/make-sfx.ts). Missing = a built-in whoosh + blip made with ffmpeg. */
    transition: optionalFile("PODCLICK_SFX_TRANSITION", "assets/transition.mp3"),
  },

  // Video (screenshots + branded frames + optional HeyGen avatar).
  video: {
    enabled: env("PODCLICK_VIDEO", "true") === "true",
    /**
     * intro-outro = avatar for the first ~2 min and the last ~1 min of the episode (default; ~3 min of avatar a day).
     * none        = no avatar: branded host card when no article is on screen.
     * bookends    = avatar on the cold open, the first ~N seconds of each segment, and the sign-off (~4–5 min a day).
     * full        = avatar for every second of host talk (expensive: ~30 min a day).
     */
    avatarMode: avatarModeFromEnv(),
    avatarSecondsPerSegment: Number(env("PODCLICK_AVATAR_SECONDS", "40")),
    /** intro-outro lengths, in seconds of voice. Each snaps to the nearest line boundary. */
    avatarIntroSeconds: Number(env("PODCLICK_AVATAR_INTRO_SECONDS", "120")),
    avatarOutroSeconds: Number(env("PODCLICK_AVATAR_OUTRO_SECONDS", "60")),
    fps: 30,
    zoom: env("PODCLICK_VIDEO_ZOOM", "true") === "true",
    brandPrimary: env("PODCLICK_BRAND_PRIMARY", "#0B1F3A"),
    brandAccent: env("PODCLICK_BRAND_ACCENT", "#F5B700"),
    logo: optionalFile("PODCLICK_LOGO", "assets/logo.png"),
    hostPhoto: optionalFile("PODCLICK_HOST_PHOTO", "assets/host.jpg"),
  },
  heygen: {
    apiKey: env("HEYGEN_API_KEY"),
    baseUrl: env("HEYGEN_BASE_URL", "https://api.heygen.com"),
    avatarId: env("HEYGEN_AVATAR_ID"),
    /** Avatar engine, e.g. heygen-avatar-6. Blank = HeyGen's default for the avatar. */
    engine: env("HEYGEN_ENGINE"),
    background: env("HEYGEN_BACKGROUND", "#0B1F3A"),
  },
  youtube: {
    clientId: env("YOUTUBE_CLIENT_ID"),
    clientSecret: env("YOUTUBE_CLIENT_SECRET"),
    refreshToken: env("YOUTUBE_REFRESH_TOKEN"),
    /** Privacy when published: public | unlisted | private. */
    privacy: env("YOUTUBE_PRIVACY", "public"),
    playlistId: env("YOUTUBE_PLAYLIST_ID"),
    categoryId: env("YOUTUBE_CATEGORY_ID", "27"),
  },

  // Publishing. The podcast feed (Success Agent Podcast on Buzzsprout) goes through Podclick,
  // which is already wired to Buzzsprout: the pipeline builds an upload kit. YouTube goes out
  // by API. Our own RSS feed is optional.
  bucket: env("PODCLICK_GCS_BUCKET"),
  publicBaseUrl: env("PODCLICK_PUBLIC_BASE_URL"),
  autoPublish: env("PODCLICK_AUTO_PUBLISH", "false") === "true",
  ownRssFeed: env("PODCLICK_RSS_FEED", "false") === "true",
  episodePrefix: env("PODCLICK_EPISODE_PREFIX", "Success Agent Daily"),
  show: {
    title: env("PODCLICK_SHOW_TITLE", "Success Agent Podcast W/ JP Fluellen"),
    /** What the host calls the daily show on air. */
    onAirName: env("PODCLICK_ON_AIR_NAME", "the Success Agent Daily"),
    /** Spoken word for word right after the theme sting, every episode. The writer never writes its own intro. */
    introLine: env(
      "PODCLICK_INTRO_LINE",
      "This is the Success Agent Podcast. Your daily real estate news, AI, and tactics to help you win more business. I'm JP Fluellen.",
    ),
    subtitle: env("PODCLICK_SHOW_SUBTITLE", "Real estate news, practical AI, and tactics to grow your business."),
    author: env("PODCLICK_SHOW_AUTHOR", "JP Fluellen"),
    ownerEmail: env("PODCLICK_SHOW_OWNER_EMAIL"),
    imageUrl: env("PODCLICK_SHOW_IMAGE_URL"),
    siteUrl: env("PODCLICK_SHOW_SITE_URL", "https://myrealestateos.com"),
    language: "en-us",
    category: env("PODCLICK_SHOW_CATEGORY", "Business"),
    subcategory: env("PODCLICK_SHOW_SUBCATEGORY", "Investing"),
  },
};

export function publicUrl(objectPath: string): string {
  const base = config.publicBaseUrl || `https://storage.googleapis.com/${config.bucket}`;
  return `${base.replace(/\/$/, "")}/${objectPath}`;
}

/** Today's date (YYYY-MM-DD) in the show's timezone. */
export function todayInShowTz(now = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: config.timezone, year: "numeric", month: "2-digit", day: "2-digit" }).format(now);
}

export function episodeDir(date: string): string {
  return path.join(config.outDir, date);
}

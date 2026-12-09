/**
 * Video stills, rendered with headless Chromium (Playwright):
 *  - article screenshots of each source, cleaned of cookie banners and overlays
 *  - branded frames: title card, segment card, host card, story frame
 *    (screenshot + caption), end card, YouTube thumbnail
 *
 * If a site blocks the screenshot (paywall wall, bot check, error page),
 * the story frame falls back to a clean headline card with outlet + title,
 * so a bad fetch never breaks the episode.
 */
import { readFileSync } from "node:fs";
import path from "node:path";
import { type Browser, chromium } from "playwright";
import { config } from "./config";

export const W = 1920;
export const H = 1080;

export async function openBrowser(): Promise<Browser> {
  // PLAYWRIGHT_CHROMIUM_PATH: use an already-installed Chromium when its version differs from the repo's Playwright.
  const executablePath = process.env.PLAYWRIGHT_CHROMIUM_PATH || undefined;
  return chromium.launch(executablePath ? { executablePath } : {});
}

function esc(s: string): string {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function dataUri(file: string): string {
  const ext = path.extname(file).toLowerCase();
  const mime = ext === ".png" ? "image/png" : ext === ".webp" ? "image/webp" : "image/jpeg";
  return `data:${mime};base64,${readFileSync(file).toString("base64")}`;
}

export function outletOf(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

const BLOCKED_TITLE = /(access denied|just a moment|attention required|are you a robot|captcha|forbidden|not found|subscribe to continue|page unavailable)/i;

/** Screenshot the top of an article. Returns false if the page looks blocked or broken. */
export async function captureArticle(browser: Browser, url: string, outPng: string): Promise<boolean> {
  const context = await browser.newContext({
    viewport: { width: 1440, height: 810 },
    deviceScaleFactor: 4 / 3, // → 1920×1080 pixels
    locale: "en-US",
    colorScheme: "light",
  });
  const page = await context.newPage();
  try {
    const res = await page.goto(url, { waitUntil: "domcontentloaded", timeout: 25_000 });
    if (!res || res.status() >= 400) return false;
    await page.waitForTimeout(2500);
    // Accept cookie/consent prompts when there's an obvious button.
    for (const label of [/^accept( all)?( cookies)?$/i, /^i agree$/i, /^agree$/i, /^got it$/i, /^allow all$/i, /^ok$/i]) {
      const btn = page.getByRole("button", { name: label }).first();
      if (await btn.isVisible({ timeout: 300 }).catch(() => false)) {
        await btn.click({ timeout: 1000 }).catch(() => {});
        break;
      }
    }
    // Hide fixed/sticky overlays (modals, paywall sheets, ad rails) and unlock scrolling.
    await page.evaluate(() => {
      for (const el of Array.from(document.querySelectorAll<HTMLElement>("body *"))) {
        const cs = getComputedStyle(el);
        if ((cs.position === "fixed" || cs.position === "sticky") && el.offsetHeight > 0) el.style.setProperty("display", "none", "important");
      }
      document.documentElement.style.setProperty("overflow", "auto", "important");
      document.body.style.setProperty("overflow", "auto", "important");
      window.scrollTo(0, 0);
    });
    const title = await page.title();
    if (BLOCKED_TITLE.test(title)) return false;
    const textLength = await page.evaluate(() => document.body?.innerText.trim().length ?? 0);
    if (textLength < 400) return false;
    await page.screenshot({ path: outPng, type: "png" });
    return true;
  } catch {
    return false;
  } finally {
    await context.close();
  }
}

async function renderHtml(browser: Browser, html: string, outFile: string, width = W, height = H): Promise<void> {
  const page = await browser.newPage({ viewport: { width, height }, deviceScaleFactor: 1 });
  try {
    await page.setContent(html, { waitUntil: "load" });
    await page.screenshot({ path: outFile, type: outFile.endsWith(".jpg") ? "jpeg" : "png", ...(outFile.endsWith(".jpg") ? { quality: 90 } : {}) });
  } finally {
    await page.close();
  }
}

function shell(body: string, extraCss = ""): string {
  const { brandPrimary: p, brandAccent: a } = config.video;
  return `<!doctype html><html><head><meta charset="utf-8"><style>
  *{box-sizing:border-box;margin:0;padding:0}
  html,body{width:100%;height:100%}
  body{font-family:"Inter","Helvetica Neue",Arial,sans-serif;color:#fff;background:radial-gradient(1200px 700px at 15% 10%, ${p}ee, ${p} 60%, #050b16);overflow:hidden;position:relative}
  .brand{position:absolute;top:44px;left:64px;display:flex;align-items:center;gap:16px;font-weight:800;letter-spacing:.14em;font-size:22px;text-transform:uppercase}
  .brand img{height:56px;width:56px;border-radius:12px;object-fit:cover}
  .brand .dot{width:14px;height:14px;border-radius:50%;background:${a}}
  .accent{color:${a}}
  .lower{position:absolute;left:64px;bottom:56px;max-width:1180px;display:flex;flex-direction:column;gap:8px}
  .lower .bar{background:${a};color:${p};font-weight:800;font-size:36px;line-height:1.15;padding:14px 22px;border-radius:6px}
  .lower .src{font-size:22px;opacity:.85;padding-left:4px}
  ${extraCss}
  </style></head><body>${body}</body></html>`;
}

function brandHtml(): string {
  const logo = config.video.logo ? `<img src="${dataUri(config.video.logo)}">` : `<span class="dot"></span>`;
  return `<div class="brand">${logo}<span>${esc(config.episodePrefix)}</span></div>`;
}

function lowerHtml(caption: string, source?: string): string {
  if (!caption) return "";
  return `<div class="lower"><div class="bar">${esc(caption)}</div>${source ? `<div class="src">${esc(source)}</div>` : ""}</div>`;
}

export async function renderTitleCard(browser: Browser, out: string, o: { day: number; dateLabel: string; title: string }) {
  await renderHtml(
    browser,
    shell(
      `${brandHtml()}
      <div style="position:absolute;left:64px;right:64px;top:300px">
        <div class="accent" style="font-size:34px;font-weight:700;letter-spacing:.08em;text-transform:uppercase">Day ${o.day} · ${esc(o.dateLabel)}</div>
        <div style="font-size:96px;font-weight:900;line-height:1.02;margin-top:24px;max-width:1650px">${esc(o.title)}</div>
        <div style="font-size:34px;opacity:.8;margin-top:36px">${esc(config.show.title)}</div>
      </div>`,
    ),
    out,
  );
}

export async function renderSegmentCard(browser: Browser, out: string, label: string) {
  await renderHtml(
    browser,
    shell(`${brandHtml()}<div style="position:absolute;inset:0;display:flex;align-items:center;justify-content:center">
      <div style="font-size:140px;font-weight:900;letter-spacing:.02em;text-transform:uppercase;border-bottom:14px solid ${config.video.brandAccent};padding-bottom:12px">${esc(label)}</div></div>`),
    out,
  );
}

/** Host on screen without an avatar clip: photo (if any), name, caption. */
export async function renderHostCard(browser: Browser, out: string, o: { segmentLabel: string; caption: string }) {
  const photo = config.video.hostPhoto
    ? `<img src="${dataUri(config.video.hostPhoto)}" style="position:absolute;right:120px;top:170px;width:620px;height:620px;border-radius:50%;object-fit:cover;border:10px solid ${config.video.brandAccent}">`
    : "";
  await renderHtml(
    browser,
    shell(`${brandHtml()}${photo}
      <div style="position:absolute;left:64px;top:250px;max-width:${photo ? 1000 : 1700}px">
        <div class="accent" style="font-size:30px;font-weight:800;letter-spacing:.1em;text-transform:uppercase">${esc(o.segmentLabel)}</div>
        <div style="font-size:64px;font-weight:800;line-height:1.1;margin-top:20px">${esc(config.hostName)}</div>
      </div>${lowerHtml(o.caption)}`),
    out,
  );
}

/** An article on screen: screenshot in a card, or a headline card if the screenshot failed. */
export async function renderStoryFrame(
  browser: Browser,
  out: string,
  o: { screenshot: string | null; title: string; url: string; caption: string },
) {
  const outlet = outletOf(o.url);
  const card = o.screenshot
    ? `<img src="${dataUri(o.screenshot)}" style="position:absolute;left:64px;top:120px;width:1792px;height:780px;object-fit:cover;object-position:top;border-radius:18px;box-shadow:0 30px 80px rgba(0,0,0,.55);background:#fff">`
    : `<div style="position:absolute;left:64px;top:120px;width:1792px;height:780px;border-radius:18px;background:#fff;color:#111;padding:90px 110px;box-shadow:0 30px 80px rgba(0,0,0,.55)">
         <div style="font-size:30px;font-weight:700;color:#666;text-transform:uppercase;letter-spacing:.08em">${esc(outlet)}</div>
         <div style="font-family:Georgia,'Times New Roman',serif;font-size:76px;font-weight:700;line-height:1.1;margin-top:34px">${esc(o.title)}</div>
       </div>`;
  await renderHtml(browser, shell(`${brandHtml()}${card}${lowerHtml(o.caption || o.title, outlet)}`), out);
}

export async function renderEndCard(browser: Browser, out: string, tomorrow: string | null) {
  await renderHtml(
    browser,
    shell(`${brandHtml()}<div style="position:absolute;left:64px;right:64px;top:320px">
      <div style="font-size:88px;font-weight:900">Subscribe for tomorrow's brief</div>
      ${tomorrow ? `<div style="font-size:40px;margin-top:30px;opacity:.9">Tomorrow: <span class="accent">${esc(tomorrow)}</span></div>` : ""}
      <div style="font-size:28px;margin-top:60px;opacity:.7">Researched and voiced with AI tools, reviewed by a person. Sources in the description.</div>
    </div>`),
    out,
  );
}

export async function renderThumbnail(browser: Browser, out: string, o: { day: number; title: string }) {
  const photo = config.video.hostPhoto
    ? `<img src="${dataUri(config.video.hostPhoto)}" style="position:absolute;right:-40px;bottom:0;height:640px;width:640px;object-fit:cover;border-radius:50% 50% 0 0">`
    : "";
  await renderHtml(
    browser,
    shell(
      `${photo}<div style="position:absolute;left:48px;top:48px;right:${photo ? 560 : 48}px">
        <div style="display:inline-block;background:${config.video.brandAccent};color:${config.video.brandPrimary};font-weight:900;font-size:34px;padding:8px 18px;border-radius:6px">DAY ${o.day}</div>
        <div style="font-size:78px;font-weight:900;line-height:1.02;margin-top:26px;text-shadow:0 6px 24px rgba(0,0,0,.5)">${esc(o.title)}</div>
      </div>`,
    ),
    out,
    1280,
    720,
  );
}

/**
 * One-time: get a YouTube refresh token for the channel the episodes post to.
 *
 *   YOUTUBE_CLIENT_ID=… YOUTUBE_CLIENT_SECRET=… bun run youtube-auth.ts
 *
 * Make the OAuth client in Google Cloud Console (type "Desktop app"), enable
 * "YouTube Data API v3", and set the consent screen's publishing status to
 * "In production" — refresh tokens from a "Testing" app expire after 7 days.
 * Sign in as the account that owns the channel. Store the printed token as
 * the YOUTUBE_REFRESH_TOKEN repo secret.
 */
import { createServer } from "node:http";

const clientId = process.env.YOUTUBE_CLIENT_ID;
const clientSecret = process.env.YOUTUBE_CLIENT_SECRET;
if (!clientId || !clientSecret) {
  console.error("Set YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET first.");
  process.exit(1);
}

const port = 8765;
const redirectUri = `http://127.0.0.1:${port}`;
const authUrl = new URL("https://accounts.google.com/o/oauth2/v2/auth");
authUrl.search = new URLSearchParams({
  client_id: clientId,
  redirect_uri: redirectUri,
  response_type: "code",
  scope: "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube",
  access_type: "offline",
  prompt: "consent",
}).toString();

console.log(`Open this URL, sign in as the channel owner, and approve:\n\n${authUrl}\n`);

const server = createServer(async (req, res) => {
  const code = new URL(req.url ?? "/", redirectUri).searchParams.get("code");
  if (!code) {
    res.end("No code in the request.");
    return;
  }
  const tokenRes = await fetch("https://oauth2.googleapis.com/token", {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams({ code, client_id: clientId, client_secret: clientSecret, redirect_uri: redirectUri, grant_type: "authorization_code" }),
  });
  const body = (await tokenRes.json()) as { refresh_token?: string; error?: string };
  res.end(body.refresh_token ? "Done. Return to the terminal." : `Failed: ${body.error ?? tokenRes.status}`);
  if (body.refresh_token) console.log(`YOUTUBE_REFRESH_TOKEN=${body.refresh_token}\n\nSave it as a repo secret; don't commit it.`);
  else console.error(`Token exchange failed: ${JSON.stringify(body)}`);
  server.close();
});
server.listen(port, "127.0.0.1");

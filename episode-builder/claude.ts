/**
 * Thin Claude helpers for Podclick: one streamed request, with server-tool
 * `pause_turn` continuation, returning the final text.
 */
import Anthropic from "@anthropic-ai/sdk";
import { config } from "./config";

export interface ClaudeUsage {
  inputTokens: number;
  outputTokens: number;
  webSearches: number;
}

export interface ClaudeTextResult {
  text: string;
  usage: ClaudeUsage;
  stopReason: string | null;
}

let client: Anthropic | null = null;
function getClient(): Anthropic {
  // 20-minute ceiling: research turns run several web searches.
  client ??= new Anthropic({ timeout: 20 * 60_000, maxRetries: 3 });
  return client;
}

interface RunOptions {
  system: string;
  prompt: string;
  tools?: Anthropic.ToolUnion[];
  effort?: "low" | "medium" | "high" | "xhigh" | "max";
  maxTokens?: number;
  format?: Anthropic.JSONOutputFormat;
  /** Server tools can pause a long turn; we resume up to this many times. */
  maxContinuations?: number;
}

export async function runClaude(opts: RunOptions): Promise<ClaudeTextResult> {
  const messages: Anthropic.MessageParam[] = [{ role: "user", content: opts.prompt }];
  const usage: ClaudeUsage = { inputTokens: 0, outputTokens: 0, webSearches: 0 };
  const maxContinuations = opts.maxContinuations ?? 6;
  let final: Anthropic.Message | null = null;

  for (let i = 0; i <= maxContinuations; i++) {
    const stream = getClient().messages.stream({
      model: config.model,
      max_tokens: opts.maxTokens ?? 64000,
      system: opts.system,
      messages,
      ...(opts.tools ? { tools: opts.tools } : {}),
      output_config: { effort: opts.effort ?? "high", ...(opts.format ? { format: opts.format } : {}) },
    });
    final = await stream.finalMessage();
    usage.inputTokens += final.usage.input_tokens ?? 0;
    usage.outputTokens += final.usage.output_tokens ?? 0;
    usage.webSearches += final.usage.server_tool_use?.web_search_requests ?? 0;

    if (final.stop_reason !== "pause_turn") break;
    // Resume the paused server-tool turn: send the partial assistant turn back unchanged.
    messages.push({ role: "assistant", content: final.content });
  }

  if (!final) throw new Error("Claude returned no message");
  if (final.stop_reason === "refusal") {
    throw new Error(`Claude declined the request (${final.stop_details?.category ?? "no category"}): ${final.stop_details?.explanation ?? ""}`);
  }
  if (final.stop_reason === "max_tokens") {
    throw new Error("Claude hit max_tokens before finishing; raise maxTokens or tighten the prompt");
  }

  const text = final.content
    .filter((b): b is Anthropic.TextBlock => b.type === "text")
    .map((b) => b.text)
    .join("");
  return { text, usage, stopReason: final.stop_reason };
}

/** Opus 5.5 list price: $4 / $20 per MTok; web search $10 per 1,000. */
export function estimateCostUsd(u: ClaudeUsage): number {
  return (u.inputTokens * 4 + u.outputTokens * 20) / 1_000_000 + u.webSearches * 0.01;
}

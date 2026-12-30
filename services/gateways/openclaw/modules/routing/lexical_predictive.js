// MetaClaw Native Workspace Plugin: Lexical + 4-Tier Predictive Routing

import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const TIER_MODELS = {
    simple: 'simple-model',
    medium: 'medium-model',
    complex: 'complex-model',
    frontier: 'frontier-model',
};

const ROOT_ENTRY_AGENTS = new Set([
    'orchestrator_lead',
    'generalist',
    'main',
    'openclaw',
    'unknown',
]);

const SIMPLE_DIRECT_CONTEXT = [
    '[MetaClaw Simple Fast-Path] This request was classified as SIMPLE.',
    'Answer the user directly and concisely in plain text in a single turn.',
    'Do NOT invoke sessions_send, sessions_list, or delegate to sub-agents.',
].join(' ');

const JUDGE_CACHE_TTL_MS = 30000;
const recentJudgeDecisions = new Map();

const JUDGE_SYSTEM_PROMPT = [
    'You are an AI pipeline router. Analyze the complexity of the user prompt.',
    'Output ONLY valid JSON: {"complexity": "simple" | "medium" | "complex" | "frontier"}',
    '- "simple": Factual lookups, translation, formatting, greetings, or trivial checks.',
    '- "medium": Summarization, standard business logic, drafting correspondence, or moderate parsing.',
    '- "complex": System architecture, multi-file coding, formal math proofs, or multi-step pipelines.',
    '- "frontier": Extreme context synthesis, novel DAG design, or hard adversarial reasoning.',
].join('\n');

/** Write a single diagnostic line to stdout. */
export function logLine(msg) {
    process.stdout.write(`${msg}\n`);
}

/** Clear cached per-turn Judge classifications for deterministic tests. */
export function clearJudgeCache() {
    recentJudgeDecisions.clear();
}

/** Extract plain prompt text across string, block-array, or envelope inputs. */
export function extractPromptText(content) {
    if (!content) return '';
    if (typeof content === 'string') return content.trim();
    if (Array.isArray(content)) {
        return content
            .filter((item) => item && (item.type === 'text' || typeof item.text === 'string'))
            .map((item) => item.text || '')
            .join('\n')
            .trim();
    }
    if (typeof content === 'object') {
        const direct = content.currentUserMessage ?? content.text ?? content.prompt ?? content.content;
        if (direct !== undefined && direct !== content) {
            return extractPromptText(direct);
        }
        if (Array.isArray(content.messages)) {
            for (let idx = content.messages.length - 1; idx >= 0; idx -= 1) {
                const msg = content.messages[idx];
                if (msg && msg.role === 'user') {
                    return extractPromptText(msg.content ?? msg.text);
                }
            }
        }
        return '';
    }
    return String(content).trim();
}

/** Read routing_meta.json from metaDir without throwing when absent. */
export function loadRoutingMeta(metaDir) {
    const dirPath = metaDir || path.dirname(fileURLToPath(import.meta.url));
    const metaPath = path.join(dirPath, 'routing_meta.json');
    try {
        return JSON.parse(fs.readFileSync(metaPath, 'utf8')) || {};
    } catch (_err) {
        return {};
    }
}

/** Resolve active agent identifier across OpenClaw ctx and event envelopes. */
export function resolveAgentId(event, ctx) {
    const raw = (
        ctx?.agentId
        || event?.agentId
        || event?.context?.agentId
        || event?.session?.agentId
        || 'unknown'
    );
    return String(raw).trim() || 'unknown';
}

/** Return true when agentId should undergo dynamic complexity escalation. */
export function isEscalationTarget(agentId, routingMeta) {
    if (ROOT_ENTRY_AGENTS.has(agentId)) return true;
    const entry = routingMeta && routingMeta[agentId];
    if (!entry) return false;
    return entry.is_lead === true;
}

/** Parse simple/medium/complex/frontier verdict from raw or fenced Judge text. */
export function parseJudgeComplexity(rawText, fallbackTier = 'medium') {
    if (typeof rawText !== 'string' || !rawText.trim()) return fallbackTier;
    let cleaned = rawText.trim();
    if (cleaned.startsWith('```json')) cleaned = cleaned.slice(7);
    else if (cleaned.startsWith('```')) cleaned = cleaned.slice(3);
    if (cleaned.endsWith('```')) cleaned = cleaned.slice(0, -3);
    cleaned = cleaned.trim();

    const start = cleaned.indexOf('{');
    const end = cleaned.lastIndexOf('}');
    if (start >= 0 && end > start) {
        try {
            const parsed = JSON.parse(cleaned.slice(start, end + 1));
            const cand = String(parsed?.complexity || '').trim().toLowerCase();
            if (Object.prototype.hasOwnProperty.call(TIER_MODELS, cand)) {
                return cand;
            }
        } catch (_err) {
            // Fall through to token match below.
        }
    }
    const tokenMatch = cleaned.toLowerCase().match(/\b(simple|medium|complex|frontier)\b/);
    return tokenMatch ? tokenMatch[1] : fallbackTier;
}

/** Store a short-lived Judge decision so sibling hooks do not double-query. */
function cacheDecision(cacheKey, override) {
    if (recentJudgeDecisions.size >= 64) {
        const oldest = recentJudgeDecisions.keys().next().value;
        if (oldest !== undefined) recentJudgeDecisions.delete(oldest);
    }
    recentJudgeDecisions.set(cacheKey, { ts: Date.now(), override });
    return override;
}

/** Resolve OpenClaw providerOverride/modelOverride via lexical rules and Judge. */
export async function resolveModelOverride(event, ctx, options = {}) {
    const env = options.env || process.env;
    const fetchFn = options.fetchFn || globalThis.fetch;
    const logFn = options.logFn || logLine;
    const routingMeta = options.routingMeta || loadRoutingMeta(options.metaDir);

    const agentId = resolveAgentId(event, ctx);
    if (!isEscalationTarget(agentId, routingMeta)) {
        logFn(`[ROUTING] Leaf agent '${agentId}' preserves static YAML model.`);
        return null;
    }

    const userPrompt = extractPromptText(event);
    if (!userPrompt) {
        const evtKeys = (
            event && typeof event === 'object'
                ? Object.keys(event).join(',') || 'none'
                : typeof event
        );
        logFn(
            `[ROUTING] Empty prompt for '${agentId}' (keys=${evtKeys}); `
            + 'keeping base model (verify hooks.allowConversationAccess).',
        );
        return null;
    }

    const cacheKey = `${agentId}\0${userPrompt}`;
    const cached = recentJudgeDecisions.get(cacheKey);
    if (cached && Date.now() - cached.ts < JUDGE_CACHE_TTL_MS) {
        return cached.override;
    }

    const promptLower = userPrompt.toLowerCase();
    if (/\bheartbeat\b/.test(promptLower) || promptLower.includes('heartbeat.md')) {
        logFn('[ROUTING] Lexical fast-path matched heartbeat -> simple-model.');
        return cacheDecision(cacheKey, {
            providerOverride: 'openai',
            modelOverride: 'simple-model',
        });
    }

    const rawJudge = String(env.OPENCLAW_JUDGE_MODEL || 'judge-model').trim();
    const judgeModel = (
        rawJudge.startsWith('ollama/') || rawJudge.startsWith('ollama_chat/')
            ? 'judge-model'
            : rawJudge
    );
    const proxyUrl = String(env.OPENAI_BASE_URL || 'http://active-proxy:4000/v1').replace(/\/+$/, '');
    const masterKey = String(env.ACTIVE_PROXY_KEY || '').trim();
    if (!judgeModel || !masterKey || typeof fetchFn !== 'function') {
        logFn('[ROUTING] Missing judge credentials or fetch; keeping base model.');
        return null;
    }

    const timeoutMs = Number(env.OPENCLAW_JUDGE_TIMEOUT_MS || 15000) || 15000;
    const fallbackModel = String(env.OPENCLAW_JUDGE_FALLBACK_MODEL || 'medium-model').trim();
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);

    try {
        const response = await fetchFn(`${proxyUrl}/chat/completions`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                Authorization: `Bearer ${masterKey}`,
            },
            body: JSON.stringify({
                model: judgeModel,
                messages: [
                    { role: 'system', content: JUDGE_SYSTEM_PROMPT },
                    { role: 'user', content: `Prompt:\n${userPrompt}\n\nAssess complexity.` },
                ],
                temperature: 0.0,
                response_format: { type: 'json_object' },
            }),
            signal: controller.signal,
        });
        if (!response.ok) {
            throw new Error(`Judge HTTP ${response.status}`);
        }
        const payload = await response.json();
        const rawVerdict = payload?.choices?.[0]?.message?.content || '';
        const complexity = parseJudgeComplexity(rawVerdict, 'medium');
        const chosenModel = TIER_MODELS[complexity] || 'medium-model';
        logFn(`[ROUTING] Judge classified '${agentId}' turn as ${complexity} -> ${chosenModel}.`);
        return cacheDecision(cacheKey, {
            providerOverride: 'openai',
            modelOverride: chosenModel,
        });
    } catch (err) {
        logFn(`[ROUTING] Judge error (${err.message}); falling back to ${fallbackModel}.`);
        return cacheDecision(cacheKey, {
            providerOverride: 'openai',
            modelOverride: fallbackModel,
        });
    } finally {
        clearTimeout(timer);
    }
}

/** Inject direct-answer context when an escalation agent resolves to simple-model. */
export async function resolveSimpleFastPathContext(event, ctx, options = {}) {
    const decision = await resolveModelOverride(event, ctx, options);
    if (decision?.modelOverride !== 'simple-model') {
        return null;
    }
    return { prependSystemContext: SIMPLE_DIRECT_CONTEXT };
}

/** Register simple fast-path prompt guard and before_model_resolve hook. */
export default function register(api, options = {}) {
    api.on('before_prompt_build', async (event, ctx) => {
        try {
            return await resolveSimpleFastPathContext(event, ctx, options);
        } catch (err) {
            logLine(`[ROUTING] Unhandled before_prompt_build error: ${err.message}`);
            return null;
        }
    });

    api.on('before_model_resolve', async (event, ctx) => {
        try {
            return await resolveModelOverride(event, ctx, options);
        } catch (err) {
            logLine(`[ROUTING] Unhandled before_model_resolve error: ${err.message}`);
            return null;
        }
    });
}

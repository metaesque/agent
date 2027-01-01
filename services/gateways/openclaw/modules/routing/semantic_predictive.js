// MetaClaw Native Workspace Plugin: Semantic Skill Matching + Predictive Routing

import crypto from 'crypto';
import fs from 'fs';
import os from 'os';
import path from 'path';

import {
    extractPromptText,
    isEscalationTarget,
    loadRoutingMeta,
    logLine,
    resolveAgentId,
    resolveModelOverride,
    resolveProxyConfig,
} from './lexical_predictive.js';

const memoryVectorCache = new Map();

/** Compute cosine similarity in [-1, 1] across two equal-length numeric vectors. */
export function cosineSimilarity(vecA, vecB) {
    if (!Array.isArray(vecA) || !Array.isArray(vecB) || vecA.length === 0 || vecA.length !== vecB.length) {
        return 0;
    }
    let dot = 0;
    let normA = 0;
    let normB = 0;
    for (let idx = 0; idx < vecA.length; idx += 1) {
        const a = Number(vecA[idx]) || 0;
        const b = Number(vecB[idx]) || 0;
        dot += a * b;
        normA += a * a;
        normB += b * b;
    }
    const denom = Math.sqrt(normA) * Math.sqrt(normB);
    return denom > 0 ? dot / denom : 0;
}

/** Clear in-memory skill embedding cache for deterministic test isolation. */
export function clearEmbeddingCache() {
    memoryVectorCache.clear();
}

/** Request embedding vectors from LiteLLM proxy for an ordered array of texts. */
async function requestEmbeddings(texts, proxyUrl, apiKey, embedModel, fetchFn) {
    const response = await fetchFn(`${proxyUrl}/embeddings`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${apiKey}`,
        },
        body: JSON.stringify({ model: embedModel, input: texts }),
    });
    if (!response.ok) {
        throw new Error(`Embedding HTTP ${response.status}`);
    }
    const payload = await response.json();
    const rows = Array.isArray(payload?.data) ? [...payload.data] : [];
    rows.sort((lhs, rhs) => (lhs.index ?? 0) - (rhs.index ?? 0));
    return rows.map((row) => row.embedding);
}

/** Load or compute cached skill-signature vectors keyed by SHA-256 digest. */
export async function getSkillEmbeddings(routingMeta, options = {}) {
    const entries = Object.entries(routingMeta || {})
        .filter(([, meta]) => typeof meta?.skill_signature === 'string' && meta.skill_signature.trim())
        .sort(([idA], [idB]) => idA.localeCompare(idB));
    if (entries.length === 0) return [];

    const env = options.env || process.env;
    const logFn = options.logFn || logLine;
    const rawModel = String(env.OPENCLAW_ROUTER_EMBEDDING_MODEL || 'prompt-embedding-model').trim();
    const embedModel = rawModel.replace(/^litellm\//, '');
    const digest = crypto
        .createHash('sha256')
        .update(JSON.stringify({ embedModel, entries }))
        .digest('hex');

    if (memoryVectorCache.has(digest)) {
        return memoryVectorCache.get(digest);
    }

    const cacheFile = options.cacheFile || path.join(os.tmpdir(), 'metaclaw_skill_vectors.json');
    try {
        const disk = JSON.parse(fs.readFileSync(cacheFile, 'utf8'));
        if (disk?.digest === digest && Array.isArray(disk.records)) {
            memoryVectorCache.set(digest, disk.records);
            return disk.records;
        }
    } catch (_err) {
        // Compute fresh embeddings below.
    }

    const proxyCfg = resolveProxyConfig(env);
    const fetchFn = options.fetchFn || globalThis.fetch;
    if (!proxyCfg.ok || typeof fetchFn !== 'function') {
        const reason = proxyCfg.ok ? 'fetch unavailable' : proxyCfg.reason;
        logFn(`[ROUTING] Fail-closed embeddings: ${reason}.`);
        return [];
    }

    const vectors = await requestEmbeddings(
        entries.map(([, meta]) => meta.skill_signature.trim()),
        proxyCfg.proxyUrl,
        proxyCfg.apiKey,
        embedModel,
        fetchFn,
    );
    const records = entries.map(([agentId, meta], idx) => ({
        agentId,
        isLead: Boolean(meta.is_lead),
        vector: vectors[idx] || [],
    }));
    memoryVectorCache.set(digest, records);
    try {
        fs.writeFileSync(cacheFile, `${JSON.stringify({ digest, records })}\n`, 'utf8');
    } catch (_err) {
        // Non-fatal if tmpdir is read-only.
    }
    return records;
}

/** Match user prompt against cached agent skill vectors above threshold. */
export async function matchSemanticAgent(event, ctx, options = {}) {
    const env = options.env || process.env;
    const logFn = options.logFn || logLine;
    const routingMeta = options.routingMeta || loadRoutingMeta(options.metaDir);
    const activeAgent = resolveAgentId(event, ctx);

    if (!isEscalationTarget(activeAgent, routingMeta)) return null;
    const userPrompt = extractPromptText(event?.currentUserMessage ?? event?.prompt ?? event);
    if (!userPrompt || /\bheartbeat\b/.test(userPrompt.toLowerCase())) return null;

    const proxyCfg = resolveProxyConfig(env);
    const fetchFn = options.fetchFn || globalThis.fetch;
    if (!proxyCfg.ok || typeof fetchFn !== 'function') {
        const reason = proxyCfg.ok ? 'fetch unavailable' : proxyCfg.reason;
        logFn(`[ROUTING] Fail-closed semantic match: ${reason}.`);
        return null;
    }

    const rawModel = String(env.OPENCLAW_ROUTER_EMBEDDING_MODEL || 'prompt-embedding-model').trim();
    const embedModel = rawModel.replace(/^litellm\//, '');
    const records = await getSkillEmbeddings(routingMeta, options);
    if (records.length === 0) return null;

    const [promptVec] = await requestEmbeddings(
        [userPrompt], proxyCfg.proxyUrl, proxyCfg.apiKey, embedModel, fetchFn,
    );
    const threshold = Number(env.OPENCLAW_SEMANTIC_THRESHOLD || 0.70) || 0.70;

    let bestId = '';
    let bestScore = -1;
    for (const rec of records) {
        const score = cosineSimilarity(promptVec, rec.vector);
        if (score > bestScore) {
            bestScore = score;
            bestId = rec.agentId;
        }
    }
    if (!bestId || bestId === activeAgent || bestScore < threshold) {
        return null;
    }
    logFn(`[ROUTING] Semantic match '${bestId}' (score=${bestScore.toFixed(3)}).`);
    return {
        matchedAgentId: bestId,
        score: bestScore,
        prependSystemContext: (
            `[MetaClaw Semantic Router] Best specialist agent match for this request is '${bestId}' `
            + `(cosine=${bestScore.toFixed(2)}). Delegate via sessions_send when domain execution is needed.`
        ),
    };
}

/** Register semantic before_prompt_build and predictive before_model_resolve hooks. */
export default function register(api, options = {}) {
    api.on('before_prompt_build', async (event, ctx) => {
        try {
            const matched = await matchSemanticAgent(event, ctx, options);
            return matched ? { prependSystemContext: matched.prependSystemContext } : null;
        } catch (err) {
            logLine(`[ROUTING] Semantic hook warning: ${err.message}`);
            return null;
        }
    });

    api.on('before_model_resolve', async (event, ctx) => {
        try {
            return await resolveModelOverride(event, ctx, options);
        } catch (err) {
            logLine(`[ROUTING] Predictive hook warning: ${err.message}`);
            return null;
        }
    });
}

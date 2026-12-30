import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';

import registerPassThrough from '../../services/gateways/openclaw/modules/routing/pass_through.js';
import registerLexical, {
    clearJudgeCache,
    extractPromptText,
    parseJudgeComplexity,
    resolveAgentId,
    resolveModelOverride,
} from '../../services/gateways/openclaw/modules/routing/lexical_predictive.js';
import registerSemantic, {
    clearEmbeddingCache,
    cosineSimilarity,
} from '../../services/gateways/openclaw/modules/routing/semantic_predictive.js';

/** Build an isolated mock OpenClaw plugin registration harness. */
function createMockApi() {
    const handlers = new Map();
    return {
        handlers,
        on(hookName, fn) {
            handlers.set(hookName, fn);
        },
    };
}

test('pass_through registers zero runtime hook interceptors', () => {
    const api = createMockApi();
    registerPassThrough(api);
    assert.equal(api.handlers.size, 0);
});

test('lexical_predictive logs empty prompt envelopes without calling judge', async () => {
    clearJudgeCache();
    assert.equal(extractPromptText({ agentId: 'main' }), '');
    assert.equal(
        extractPromptText({
            messages: [
                { role: 'assistant', content: 'Ready.' },
                { role: 'user', content: 'Check cluster conduits' },
            ],
        }),
        'Check cluster conduits',
    );

    const logs = [];
    let fetchCount = 0;
    const mockFetch = async () => {
        fetchCount += 1;
        throw new Error('Judge must not run on empty prompt');
    };

    const blankRes = await resolveModelOverride(
        { prompt: '   ' },
        { agentId: 'main' },
        { routingMeta: {}, logFn: (line) => logs.push(line), fetchFn: mockFetch },
    );
    assert.equal(blankRes, null);

    const strippedRes = await resolveModelOverride(
        { agentId: 'openclaw' },
        { agentId: 'openclaw' },
        { routingMeta: {}, logFn: (line) => logs.push(line), fetchFn: mockFetch },
    );
    assert.equal(strippedRes, null);
    assert.equal(fetchCount, 0);
    assert.equal(logs.length, 2);
    assert.ok(logs[0].includes("Empty prompt for 'main' (keys=prompt)"));
    assert.ok(logs[1].includes("Empty prompt for 'openclaw' (keys=agentId)"));
});

test('lexical_predictive injects simple fast-path context and deduplicates judge', async () => {
    clearJudgeCache();
    let judgeCalls = 0;
    const mockFetch = async () => {
        judgeCalls += 1;
        return {
            ok: true,
            async json() {
                return { choices: [{ message: { content: '{"complexity":"simple"}' } }] };
            },
        };
    };
    const api = createMockApi();
    registerLexical(api, {
        routingMeta: { orchestrator_lead: { is_lead: true } },
        logFn: () => {},
        fetchFn: mockFetch,
        env: {
            ACTIVE_PROXY_KEY: 'sk-unit',
            OPENAI_BASE_URL: 'http://127.0.0.1:4000/v1',
            OPENCLAW_JUDGE_MODEL: 'judge-model',
        },
    });
    const promptHook = api.handlers.get('before_prompt_build');
    const modelHook = api.handlers.get('before_model_resolve');
    const ctxOut = await promptHook(
        { prompt: 'What is the capital of Alberta?' },
        { agentId: 'orchestrator_lead' },
    );
    const modelOut = await modelHook(
        { prompt: 'What is the capital of Alberta?' },
        { agentId: 'orchestrator_lead' },
    );
    assert.ok(ctxOut?.prependSystemContext.includes('Do NOT invoke sessions_send'));
    assert.deepEqual(modelOut, {
        providerOverride: 'openai',
        modelOverride: 'simple-model',
    });
    assert.equal(judgeCalls, 1);
});

test('lexical_predictive resolves ctx.agentId, fences, and leaf bypass', async () => {
    clearJudgeCache();
    assert.equal(resolveAgentId({ prompt: 'hi' }, { agentId: 'generalist' }), 'generalist');
    assert.equal(
        extractPromptText([{ type: 'text', text: 'First' }, { type: 'text', text: 'Second' }]),
        'First\nSecond',
    );
    assert.equal(
        parseJudgeComplexity('```json\n{"complexity": "complex"}\n```'),
        'complex',
    );

    const routingMeta = {
        software_lead: { is_lead: true },
        self_integrator: { is_lead: false },
    };
    const silent = () => {};

    const leafRes = await resolveModelOverride(
        { prompt: 'Schedule my afternoon' },
        { agentId: 'self_integrator' },
        { routingMeta, logFn: silent },
    );
    assert.equal(leafRes, null);

    const hbRes = await resolveModelOverride(
        { prompt: 'Run system heartbeat check' },
        { agentId: 'unknown' },
        { routingMeta, logFn: silent },
    );
    assert.deepEqual(hbRes, {
        providerOverride: 'openai',
        modelOverride: 'simple-model',
    });

    const api = createMockApi();
    const mockFetch = async () => ({
        ok: true,
        async json() {
            return {
                choices: [{ message: { content: '```json\n{"complexity":"frontier"}\n```' } }],
            };
        },
    });
    registerLexical(api, {
        routingMeta,
        logFn: silent,
        fetchFn: mockFetch,
        env: {
            ACTIVE_PROXY_KEY: 'sk-unit',
            OPENAI_BASE_URL: 'http://127.0.0.1:4000/v1',
            OPENCLAW_JUDGE_MODEL: 'ollama/gemma4:e4b',
        },
    });
    const hook = api.handlers.get('before_model_resolve');
    const judged = await hook(
        { prompt: [{ type: 'text', text: 'Synthesize multi-cluster formal verification DAG' }] },
        { agentId: 'software_lead' },
    );
    assert.deepEqual(judged, {
        providerOverride: 'openai',
        modelOverride: 'frontier-model',
    });
});

test('semantic_predictive caches skill embeddings and injects specialist hint', async () => {
    clearEmbeddingCache();
    clearJudgeCache();
    assert.ok(Math.abs(cosineSimilarity([1, 0], [1, 0]) - 1.0) < 1e-9);

    const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'mxy-routing-'));
    try {
        const routingMeta = {
            finance_lead: { is_lead: true, skill_signature: 'tax portfolio dcf analysis' },
            sre_lead: { is_lead: true, skill_signature: 'tailscale thermal cluster monitoring' },
        };
        let embedCalls = 0;
        const mockFetch = async (url, init) => {
            const body = JSON.parse(init.body);
            if (url.endsWith('/embeddings')) {
                embedCalls += 1;
                const data = body.input.map((txt, index) => ({
                    index,
                    embedding: txt.includes('tax') ? [0.98, 0.02] : [0.05, 0.95],
                }));
                return { ok: true, async json() { return { data }; } };
            }
            return {
                ok: true,
                async json() {
                    return { choices: [{ message: { content: '{"complexity":"complex"}' } }] };
                },
            };
        };

        const api = createMockApi();
        registerSemantic(api, {
            routingMeta,
            cacheFile: path.join(tmpDir, 'vectors.json'),
            logFn: () => {},
            fetchFn: mockFetch,
            env: {
                ACTIVE_PROXY_KEY: 'sk-unit',
                OPENAI_BASE_URL: 'http://127.0.0.1:4000/v1',
                OPENCLAW_SEMANTIC_THRESHOLD: '0.70',
            },
        });

        const promptHook = api.handlers.get('before_prompt_build');
        const modelHook = api.handlers.get('before_model_resolve');
        const first = await promptHook(
            { currentUserMessage: 'Run tax portfolio projection' },
            { agentId: 'generalist' },
        );
        assert.ok(first?.prependSystemContext.includes('finance_lead'));
        assert.equal(embedCalls, 2);

        const second = await promptHook(
            { currentUserMessage: 'Compute bracketed tax exposure' },
            { agentId: 'generalist' },
        );
        assert.ok(second?.prependSystemContext.includes('finance_lead'));
        assert.equal(embedCalls, 3);

        const routedModel = await modelHook(
            { prompt: 'Compute bracketed tax exposure' },
            { agentId: 'generalist' },
        );
        assert.deepEqual(routedModel, {
            providerOverride: 'openai',
            modelOverride: 'complex-model',
        });
    } finally {
        fs.rmSync(tmpDir, { recursive: true, force: true });
    }
});

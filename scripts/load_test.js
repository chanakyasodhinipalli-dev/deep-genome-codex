// =============================================================================
// Deep Genome Research — k6 Load Test Suite
// =============================================================================
// Comprehensive load testing for all critical API endpoints.
//
// Usage:
//   k6 run scripts/load_test.js
//   k6 run --env K6_BASE_URL=https://staging.deepgenome.ai scripts/load_test.js
//   k6 run --env K6_API_TOKEN=<token> scripts/load_test.js
//
// Environment variables:
//   K6_BASE_URL   — API gateway base URL (default: http://localhost:8080)
//   K6_API_TOKEN  — Bearer token for authenticated endpoints
// =============================================================================

import http from "k6/http";
import { check, sleep, group, fail } from "k6";
import { Counter, Trend, Rate } from "k6/metrics";
import ws from "k6/ws";
import { SharedArray } from "k6/data";
import { FormData } from "https://jslib.k6.io/formdata/0.0.2/index.js";
import { randomString, randomIntBetween } from "https://jslib.k6.io/k6-utils/1.4.0/index.js";

// =============================================================================
//  Configuration
// =============================================================================

const BASE_URL = __ENV.K6_BASE_URL || "http://localhost:8080";
const API_TOKEN = __ENV.K6_API_TOKEN || "";

// =============================================================================
//  Custom Metrics
// =============================================================================

// Service-level latency trends
const authLatency = new Trend("auth_request_duration", true);
const sequenceLatency = new Trend("sequence_request_duration", true);
const structureLatency = new Trend("structure_request_duration", true);
const pathwayLatency = new Trend("pathway_request_duration", true);
const ragLatency = new Trend("rag_request_duration", true);
const mcpLatency = new Trend("mcp_request_duration", true);
const workflowLatency = new Trend("workflow_request_duration", true);
const reportLatency = new Trend("report_request_duration", true);
const datasetLatency = new Trend("dataset_request_duration", true);
const healthLatency = new Trend("health_request_duration", true);

// Error counters per service
const authErrors = new Counter("auth_errors");
const sequenceErrors = new Counter("sequence_errors");
const structureErrors = new Counter("structure_errors");
const pathwayErrors = new Counter("pathway_errors");
const ragErrors = new Counter("rag_errors");
const mcpErrors = new Counter("mcp_errors");
const workflowErrors = new Counter("workflow_errors");
const reportErrors = new Counter("report_errors");
const datasetErrors = new Counter("dataset_errors");

// Success rates
const authSuccess = new Rate("auth_success_rate");
const sequenceSuccess = new Rate("sequence_success_rate");
const structureSuccess = new Rate("structure_success_rate");
const pathwaySuccess = new Rate("pathway_success_rate");
const ragSuccess = new Rate("rag_success_rate");
const mcpSuccess = new Rate("mcp_success_rate");
const workflowSuccess = new Rate("workflow_success_rate");
const datasetSuccess = new Rate("dataset_success_rate");

// WebSocket metrics
const wsConnections = new Counter("ws_connections_total");
const wsMessages = new Counter("ws_messages_received");
const wsErrors = new Counter("ws_connection_errors");

// File upload metrics
const uploadLatency = new Trend("upload_request_duration", true);
const uploadSuccess = new Rate("upload_success_rate");

// =============================================================================
//  Test Data
// =============================================================================

const sampleSequences = new SharedArray("sequences", function () {
  return [
    "MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSH",
    "MNIFEMLRIDEGLRLKIYKDTEGYYTIGIGHLLTKSPSLNAAKSELDKAIGRNTNGVITKDEAEKLFNQDVDAAVRGILRNAKLKPVYDSLDAVRRAALINMVFQMGETGVAGFTNSLRMLQQKRWDEAAVNLAKSRWYNQTPNRAKRVITTFRTGTWDAYKNL",
    "ATGAAAGCAATTTTCGTACTGAAAACCTGCCTTGCAGGCCGTCAGTTGCAA",
    "AUGAAAGCAAUUUUCGUACUGAAAACCUGCCUUGCAGGCCGUCAGUUGCAA",
    "MKWVTFISLLFLFSSAYSRGVFRRDAHKSEVAHRFKDLGEENFKALVLIAFA",
  ];
});

const sampleGeneIds = new SharedArray("geneIds", function () {
  return [
    "BRCA1", "TP53", "EGFR", "KRAS", "MYC",
    "PIK3CA", "BRAF", "PTEN", "RB1", "APC",
  ];
});

const samplePdbIds = new SharedArray("pdbIds", function () {
  return ["1CRN", "1UBQ", "2PTC", "3HHB", "4HHB", "1MBO", "2JHO", "3NIR"];
});

const ragQueries = new SharedArray("ragQueries", function () {
  return [
    "What is the role of BRCA1 in DNA repair?",
    "Explain the mechanism of action of imatinib in CML",
    "What are the known variants in TP53 associated with Li-Fraumeni syndrome?",
    "How does CRISPR-Cas9 achieve target specificity?",
    "Describe the structure and function of the proteasome",
    "What is the relationship between KRAS mutations and lung adenocarcinoma?",
    "Explain the role of PD-L1 in immune evasion",
    "What are the latest findings on mRNA vaccine technology?",
  ];
});

const sampleVariants = new SharedArray("variants", function () {
  return [
    { gene: "BRCA1", position: 5382, ref: "C", alt: "T" },
    { gene: "TP53", position: 248, ref: "G", alt: "A" },
    { gene: "EGFR", position: 858, ref: "T", alt: "G" },
    { gene: "KRAS", position: 12, ref: "G", alt: "D" },
    { gene: "BRAF", position: 600, ref: "V", alt: "E" },
  ];
});

// =============================================================================
//  k6 Options
// =============================================================================

export const options = {
  stages: [
    { duration: "2m", target: 50 },   // Ramp up to 50 users
    { duration: "5m", target: 100 },   // Hold at 100 users
    { duration: "2m", target: 150 },   // Spike to 150 users
    { duration: "2m", target: 0 },     // Ramp down
  ],
  thresholds: {
    // Global thresholds
    http_req_duration: ["p(95)<2000"],
    http_req_failed: ["rate<0.01"],
    checks: ["rate>0.95"],

    // Read endpoints: p95 < 500ms
    "auth_request_duration": ["p(95)<500"],
    "health_request_duration": ["p(95)<500"],
    "mcp_request_duration": ["p(95)<500"],

    // Search/query endpoints: p95 < 1000ms
    "sequence_request_duration": ["p(95)<1000"],
    "rag_request_duration": ["p(95)<1000"],
    "dataset_request_duration": ["p(95)<1000"],

    // Write/prediction endpoints: p95 < 2000ms
    "structure_request_duration": ["p(95)<2000"],
    "pathway_request_duration": ["p(95)<2000"],
    "workflow_request_duration": ["p(95)<2000"],
    "report_request_duration": ["p(95)<2000"],

    // Upload latency: p95 < 5000ms (file uploads are heavier)
    "upload_request_duration": ["p(95)<5000"],

    // Service success rates
    "auth_success_rate": ["rate>0.95"],
    "sequence_success_rate": ["rate>0.95"],
    "structure_success_rate": ["rate>0.95"],
    "pathway_success_rate": ["rate>0.95"],
    "rag_success_rate": ["rate>0.95"],
    "mcp_success_rate": ["rate>0.95"],
    "workflow_success_rate": ["rate>0.95"],
    "dataset_success_rate": ["rate>0.95"],

    // Upload success rate
    "upload_success_rate": ["rate>0.90"],

    // WebSocket
    "ws_connection_errors": ["count<50"],
  },
};

// =============================================================================
//  Helpers
// =============================================================================

function getHeaders() {
  const headers = {
    "Content-Type": "application/json",
    "Accept": "application/json",
    "X-Request-ID": `k6-${randomString(16)}`,
  };
  if (API_TOKEN) {
    headers["Authorization"] = `Bearer ${API_TOKEN}`;
  }
  return headers;
}

function getRandomElement(arr) {
  return arr[Math.floor(Math.random() * arr.length)];
}

function trackResponse(res, latencyMetric, successMetric, errorCounter, expectedStatus) {
  const status = expectedStatus || 200;
  latencyMetric.add(res.timings.duration);
  const ok = res.status === status || res.status === 201 || res.status === 202;
  successMetric.add(ok);
  if (!ok) {
    errorCounter.add(1);
  }
  return ok;
}

// =============================================================================
//  Test Scenarios
// =============================================================================

export default function () {
  const headers = getHeaders();

  // -------------------------------------------------------------------------
  //  Health Check
  // -------------------------------------------------------------------------
  group("Health Check", function () {
    const res = http.get(`${BASE_URL}/health`, { headers, tags: { endpoint: "health" } });
    healthLatency.add(res.timings.duration);
    check(res, {
      "health: status is 200": (r) => r.status === 200,
      "health: response has status field": (r) => {
        try {
          const body = JSON.parse(r.body);
          return body.status !== undefined;
        } catch (_) {
          return false;
        }
      },
    });
  });

  // -------------------------------------------------------------------------
  //  Auth Service
  // -------------------------------------------------------------------------
  group("Auth Service", function () {
    // GET /api/v1/auth/me
    const meRes = http.get(`${BASE_URL}/api/v1/auth/me`, {
      headers,
      tags: { endpoint: "auth_me" },
    });
    trackResponse(meRes, authLatency, authSuccess, authErrors, 200);
    check(meRes, {
      "auth/me: status is 200": (r) => r.status === 200,
      "auth/me: has user id": (r) => {
        try {
          return JSON.parse(r.body).id !== undefined;
        } catch (_) {
          return false;
        }
      },
    });

    sleep(0.5);

    // GET /api/v1/auth/organizations
    const orgRes = http.get(`${BASE_URL}/api/v1/auth/organizations`, {
      headers,
      tags: { endpoint: "auth_organizations" },
    });
    trackResponse(orgRes, authLatency, authSuccess, authErrors, 200);
    check(orgRes, {
      "auth/organizations: status is 200": (r) => r.status === 200,
      "auth/organizations: returns array": (r) => {
        try {
          return Array.isArray(JSON.parse(r.body));
        } catch (_) {
          return false;
        }
      },
    });
  });

  sleep(0.5);

  // -------------------------------------------------------------------------
  //  Sequence Analysis Service
  // -------------------------------------------------------------------------
  group("Sequence Analysis", function () {
    const sequence = getRandomElement(sampleSequences);

    // POST /api/v1/sequences/search — BLAST-like search
    const searchPayload = JSON.stringify({
      sequence: sequence,
      database: "uniprot",
      e_value_threshold: 0.001,
      max_results: 20,
      algorithm: "blastp",
    });

    const searchRes = http.post(`${BASE_URL}/api/v1/sequences/search`, searchPayload, {
      headers,
      tags: { endpoint: "sequences_search" },
    });
    trackResponse(searchRes, sequenceLatency, sequenceSuccess, sequenceErrors, 200);
    check(searchRes, {
      "sequences/search: accepted or ok": (r) => r.status === 200 || r.status === 202,
      "sequences/search: has results or job_id": (r) => {
        try {
          const body = JSON.parse(r.body);
          return body.results !== undefined || body.job_id !== undefined;
        } catch (_) {
          return false;
        }
      },
    });
  });

  sleep(0.5);

  // -------------------------------------------------------------------------
  //  Structure Prediction Service
  // -------------------------------------------------------------------------
  group("Structure Prediction", function () {
    const sequence = getRandomElement(sampleSequences);

    // POST /api/v1/structures/predict
    const predictPayload = JSON.stringify({
      sequence: sequence,
      method: "esmfold",
      output_format: "pdb",
      include_confidence: true,
    });

    const predictRes = http.post(`${BASE_URL}/api/v1/structures/predict`, predictPayload, {
      headers,
      tags: { endpoint: "structures_predict" },
      timeout: "30s",
    });
    trackResponse(predictRes, structureLatency, structureSuccess, structureErrors, 202);
    check(predictRes, {
      "structures/predict: accepted": (r) => r.status === 200 || r.status === 202,
      "structures/predict: returns job_id": (r) => {
        try {
          const body = JSON.parse(r.body);
          return body.job_id !== undefined || body.prediction_id !== undefined;
        } catch (_) {
          return false;
        }
      },
    });
  });

  sleep(1);

  // -------------------------------------------------------------------------
  //  Pathway Analysis Service
  // -------------------------------------------------------------------------
  group("Pathway Analysis", function () {
    const genes = [];
    for (let i = 0; i < 5; i++) {
      genes.push(getRandomElement(sampleGeneIds));
    }

    // POST /api/v1/pathways/analyze
    const analyzePayload = JSON.stringify({
      gene_list: [...new Set(genes)],
      databases: ["kegg", "reactome"],
      organism: "homo_sapiens",
      p_value_cutoff: 0.05,
      include_interactions: true,
    });

    const analyzeRes = http.post(`${BASE_URL}/api/v1/pathways/analyze`, analyzePayload, {
      headers,
      tags: { endpoint: "pathways_analyze" },
      timeout: "30s",
    });
    trackResponse(analyzeRes, pathwayLatency, pathwaySuccess, pathwayErrors, 200);
    check(analyzeRes, {
      "pathways/analyze: accepted or ok": (r) => r.status === 200 || r.status === 202,
      "pathways/analyze: has results or job_id": (r) => {
        try {
          const body = JSON.parse(r.body);
          return body.pathways !== undefined || body.job_id !== undefined;
        } catch (_) {
          return false;
        }
      },
    });
  });

  sleep(0.5);

  // -------------------------------------------------------------------------
  //  RAG / Literature Mining Service
  // -------------------------------------------------------------------------
  group("RAG Query", function () {
    const query = getRandomElement(ragQueries);

    // POST /api/v1/rag/query
    const ragPayload = JSON.stringify({
      query: query,
      top_k: 10,
      retrieval_strategy: "hybrid",
      include_citations: true,
      filters: {
        date_from: "2020-01-01",
        source: ["pubmed", "biorxiv"],
      },
    });

    const ragRes = http.post(`${BASE_URL}/api/v1/rag/query`, ragPayload, {
      headers,
      tags: { endpoint: "rag_query" },
      timeout: "15s",
    });
    trackResponse(ragRes, ragLatency, ragSuccess, ragErrors, 200);
    check(ragRes, {
      "rag/query: status is 200": (r) => r.status === 200,
      "rag/query: has answer": (r) => {
        try {
          const body = JSON.parse(r.body);
          return body.answer !== undefined || body.response !== undefined;
        } catch (_) {
          return false;
        }
      },
      "rag/query: has citations": (r) => {
        try {
          const body = JSON.parse(r.body);
          return body.citations !== undefined || body.sources !== undefined;
        } catch (_) {
          return false;
        }
      },
    });
  });

  sleep(0.5);

  // -------------------------------------------------------------------------
  //  Workflow Service
  // -------------------------------------------------------------------------
  group("Workflow Service", function () {
    const variant = getRandomElement(sampleVariants);

    // GET /api/v1/workflows — list workflows
    const listRes = http.get(`${BASE_URL}/api/v1/workflows`, {
      headers,
      tags: { endpoint: "workflows_list" },
    });
    trackResponse(listRes, workflowLatency, workflowSuccess, workflowErrors, 200);
    check(listRes, {
      "workflows/list: status is 200": (r) => r.status === 200,
    });

    sleep(0.3);

    // POST /api/v1/workflows — create a new workflow
    const workflowPayload = JSON.stringify({
      name: `Load Test Workflow ${randomString(8)}`,
      type: "variant_analysis",
      parameters: {
        gene: variant.gene,
        variant: `${variant.ref}${variant.position}${variant.alt}`,
        analyses: ["structure_impact", "pathway_impact", "literature_review"],
      },
    });

    const createRes = http.post(`${BASE_URL}/api/v1/workflows`, workflowPayload, {
      headers,
      tags: { endpoint: "workflows_create" },
    });
    trackResponse(createRes, workflowLatency, workflowSuccess, workflowErrors, 201);
    check(createRes, {
      "workflows/create: created": (r) => r.status === 201 || r.status === 200 || r.status === 202,
      "workflows/create: has workflow_id": (r) => {
        try {
          const body = JSON.parse(r.body);
          return body.id !== undefined || body.workflow_id !== undefined;
        } catch (_) {
          return false;
        }
      },
    });
  });

  sleep(0.5);

  // -------------------------------------------------------------------------
  //  Report Service
  // -------------------------------------------------------------------------
  group("Report Service", function () {
    // GET /api/v1/reports — list reports
    const reportsRes = http.get(`${BASE_URL}/api/v1/reports`, {
      headers,
      tags: { endpoint: "reports_list" },
    });
    trackResponse(reportsRes, reportLatency, workflowSuccess, workflowErrors, 200);
    check(reportsRes, {
      "reports/list: status is 200": (r) => r.status === 200,
    });
  });

  sleep(0.5);

  // -------------------------------------------------------------------------
  //  MCP Tools Service
  // -------------------------------------------------------------------------
  group("MCP Tools", function () {
    // GET /api/v1/mcp/tools — list available MCP tools
    const toolsRes = http.get(`${BASE_URL}/api/v1/mcp/tools`, {
      headers,
      tags: { endpoint: "mcp_tools_list" },
    });
    trackResponse(toolsRes, mcpLatency, mcpSuccess, mcpErrors, 200);
    check(toolsRes, {
      "mcp/tools: status is 200": (r) => r.status === 200,
      "mcp/tools: returns tools array": (r) => {
        try {
          const body = JSON.parse(r.body);
          return body.tools !== undefined || Array.isArray(body);
        } catch (_) {
          return false;
        }
      },
    });
  });

  sleep(0.5);

  // -------------------------------------------------------------------------
  //  Dataset Service
  // -------------------------------------------------------------------------
  group("Dataset Service", function () {
    // GET /api/v1/datasets — list datasets
    const listRes = http.get(`${BASE_URL}/api/v1/datasets`, {
      headers,
      tags: { endpoint: "datasets_list" },
    });
    trackResponse(listRes, datasetLatency, datasetSuccess, datasetErrors, 200);
    check(listRes, {
      "datasets/list: status is 200": (r) => r.status === 200,
    });
  });

  sleep(0.5);

  // -------------------------------------------------------------------------
  //  WebSocket — Real-time Workflow Updates
  // -------------------------------------------------------------------------
  group("WebSocket Workflow Updates", function () {
    const wsUrl = BASE_URL.replace("http://", "ws://").replace("https://", "wss://");
    const wsEndpoint = `${wsUrl}/api/v1/workflows/ws`;

    const res = ws.connect(wsEndpoint, { headers: { Authorization: API_TOKEN ? `Bearer ${API_TOKEN}` : "" } }, function (socket) {
      wsConnections.add(1);

      socket.on("open", function () {
        socket.send(JSON.stringify({
          type: "subscribe",
          channel: "workflow_updates",
        }));
      });

      socket.on("message", function (msg) {
        wsMessages.add(1);
        try {
          const data = JSON.parse(msg);
          check(data, {
            "ws: message has type": (d) => d.type !== undefined,
          });
        } catch (_) {
          // Non-JSON messages (ping/pong) are acceptable
        }
      });

      socket.on("error", function () {
        wsErrors.add(1);
      });

      // Stay connected for 3-5 seconds to receive potential updates
      socket.setTimeout(function () {
        socket.close();
      }, randomIntBetween(3000, 5000));
    });

    if (res && res.status !== 101) {
      wsErrors.add(1);
    }
  });

  sleep(0.5);

  // -------------------------------------------------------------------------
  //  Concurrent File Uploads — Dataset Service
  // -------------------------------------------------------------------------
  group("Dataset File Upload", function () {
    // Only run file uploads for ~20% of iterations to avoid overwhelming the system
    if (Math.random() > 0.2) {
      return;
    }

    // Generate a synthetic FASTA file payload
    const fastaContent = generateFastaContent(randomIntBetween(5, 20));
    const boundary = "----k6FormBoundary" + randomString(16);

    const uploadBody =
      `--${boundary}\r\n` +
      `Content-Disposition: form-data; name="file"; filename="test_sequences_${randomString(8)}.fasta"\r\n` +
      `Content-Type: application/octet-stream\r\n\r\n` +
      `${fastaContent}\r\n` +
      `--${boundary}\r\n` +
      `Content-Disposition: form-data; name="name"\r\n\r\n` +
      `Load Test Dataset ${randomString(8)}\r\n` +
      `--${boundary}\r\n` +
      `Content-Disposition: form-data; name="description"\r\n\r\n` +
      `Automated load test dataset\r\n` +
      `--${boundary}\r\n` +
      `Content-Disposition: form-data; name="type"\r\n\r\n` +
      `fasta\r\n` +
      `--${boundary}--\r\n`;

    const uploadHeaders = Object.assign({}, headers, {
      "Content-Type": `multipart/form-data; boundary=${boundary}`,
    });

    const uploadRes = http.post(`${BASE_URL}/api/v1/datasets`, uploadBody, {
      headers: uploadHeaders,
      tags: { endpoint: "datasets_upload" },
      timeout: "30s",
    });
    uploadLatency.add(uploadRes.timings.duration);
    const ok = uploadRes.status === 200 || uploadRes.status === 201 || uploadRes.status === 202;
    uploadSuccess.add(ok);
    if (!ok) {
      datasetErrors.add(1);
    }
    check(uploadRes, {
      "datasets/upload: accepted": (r) => r.status === 200 || r.status === 201 || r.status === 202,
      "datasets/upload: has dataset_id": (r) => {
        try {
          const body = JSON.parse(r.body);
          return body.id !== undefined || body.dataset_id !== undefined;
        } catch (_) {
          return false;
        }
      },
    });
  });

  // Pacing: small random delay between iterations
  sleep(randomIntBetween(1, 3));
}

// =============================================================================
//  Data Generators
// =============================================================================

function generateFastaContent(numSequences) {
  const aminoAcids = "ACDEFGHIKLMNPQRSTVWY";
  let fasta = "";

  for (let i = 0; i < numSequences; i++) {
    const seqLength = randomIntBetween(50, 200);
    let sequence = "";
    for (let j = 0; j < seqLength; j++) {
      sequence += aminoAcids.charAt(Math.floor(Math.random() * aminoAcids.length));
    }
    fasta += `>seq_${i + 1}_loadtest_${randomString(6)}\n`;
    // Wrap sequence at 80 characters per line
    for (let k = 0; k < sequence.length; k += 80) {
      fasta += sequence.substring(k, k + 80) + "\n";
    }
  }

  return fasta;
}

// =============================================================================
//  Summary Handler
// =============================================================================

export function handleSummary(data) {
  const now = new Date().toISOString().replace(/[:.]/g, "-");
  const summary = {
    metadata: {
      timestamp: new Date().toISOString(),
      base_url: BASE_URL,
      test_name: "Deep Genome Research Load Test",
    },
    overview: {
      total_requests: data.metrics.http_reqs ? data.metrics.http_reqs.values.count : 0,
      failed_requests: data.metrics.http_req_failed ? data.metrics.http_req_failed.values.passes : 0,
      avg_duration_ms: data.metrics.http_req_duration ? data.metrics.http_req_duration.values.avg.toFixed(2) : 0,
      p95_duration_ms: data.metrics.http_req_duration ? data.metrics.http_req_duration.values["p(95)"].toFixed(2) : 0,
      p99_duration_ms: data.metrics.http_req_duration ? data.metrics.http_req_duration.values["p(99)"].toFixed(2) : 0,
      max_vus: data.metrics.vus_max ? data.metrics.vus_max.values.value : 0,
    },
    service_latencies: {},
    thresholds: {},
  };

  // Collect service-level p95 latencies
  const serviceMetrics = [
    { key: "auth_request_duration", name: "Auth" },
    { key: "sequence_request_duration", name: "Sequence Analysis" },
    { key: "structure_request_duration", name: "Structure Prediction" },
    { key: "pathway_request_duration", name: "Pathway Analysis" },
    { key: "rag_request_duration", name: "RAG Query" },
    { key: "mcp_request_duration", name: "MCP Tools" },
    { key: "workflow_request_duration", name: "Workflow" },
    { key: "report_request_duration", name: "Report" },
    { key: "dataset_request_duration", name: "Dataset" },
    { key: "health_request_duration", name: "Health" },
    { key: "upload_request_duration", name: "File Upload" },
  ];

  for (const svc of serviceMetrics) {
    if (data.metrics[svc.key]) {
      summary.service_latencies[svc.name] = {
        avg_ms: data.metrics[svc.key].values.avg.toFixed(2),
        p95_ms: data.metrics[svc.key].values["p(95)"].toFixed(2),
        p99_ms: data.metrics[svc.key].values["p(99)"].toFixed(2),
        max_ms: data.metrics[svc.key].values.max.toFixed(2),
        count: data.metrics[svc.key].values.count,
      };
    }
  }

  // Collect threshold results
  if (data.thresholds) {
    for (const [name, result] of Object.entries(data.thresholds)) {
      summary.thresholds[name] = result.ok ? "PASS" : "FAIL";
    }
  }

  // Build text report for console
  let textReport = "\n";
  textReport += "=".repeat(72) + "\n";
  textReport += "  DEEP GENOME RESEARCH — LOAD TEST REPORT\n";
  textReport += "=".repeat(72) + "\n\n";
  textReport += `  Timestamp:  ${summary.metadata.timestamp}\n`;
  textReport += `  Target:     ${BASE_URL}\n`;
  textReport += `  Max VUs:    ${summary.overview.max_vus}\n\n`;
  textReport += "-".repeat(72) + "\n";
  textReport += "  OVERVIEW\n";
  textReport += "-".repeat(72) + "\n";
  textReport += `  Total Requests:   ${summary.overview.total_requests}\n`;
  textReport += `  Failed Requests:  ${summary.overview.failed_requests}\n`;
  textReport += `  Avg Duration:     ${summary.overview.avg_duration_ms} ms\n`;
  textReport += `  P95 Duration:     ${summary.overview.p95_duration_ms} ms\n`;
  textReport += `  P99 Duration:     ${summary.overview.p99_duration_ms} ms\n\n`;
  textReport += "-".repeat(72) + "\n";
  textReport += "  SERVICE LATENCIES (ms)\n";
  textReport += "-".repeat(72) + "\n";
  textReport += "  Service".padEnd(28) + "Avg".padEnd(10) + "P95".padEnd(10) + "P99".padEnd(10) + "Count\n";
  textReport += "  " + "-".repeat(68) + "\n";

  for (const [name, values] of Object.entries(summary.service_latencies)) {
    textReport += `  ${name.padEnd(26)}${values.avg_ms.padEnd(10)}${values.p95_ms.padEnd(10)}${values.p99_ms.padEnd(10)}${values.count}\n`;
  }

  textReport += "\n" + "-".repeat(72) + "\n";
  textReport += "  THRESHOLDS\n";
  textReport += "-".repeat(72) + "\n";

  for (const [name, result] of Object.entries(summary.thresholds)) {
    const icon = result === "PASS" ? "[PASS]" : "[FAIL]";
    textReport += `  ${icon} ${name}\n`;
  }

  textReport += "\n" + "=".repeat(72) + "\n";

  return {
    stdout: textReport,
    [`./load_test_report_${now}.json`]: JSON.stringify(summary, null, 2),
  };
}

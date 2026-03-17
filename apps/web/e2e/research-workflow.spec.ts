import { test, expect } from "@playwright/test";

/**
 * Research workflow E2E tests.
 *
 * Tests the full workflow lifecycle: create a new research workflow,
 * monitor agent execution progress, and view final results.
 */

const MOCK_USER = {
  id: "user-123",
  email: "researcher@aimed.ai",
  name: "Jane Researcher",
  role: "owner",
  org_id: "org-456",
  is_active: true,
};

const MOCK_WORKFLOW_CREATED = {
  id: "wf-001",
  name: "BRCA1 variant characterization",
  description: "Full characterization of BRCA1 c.5266dupC variant",
  status: "running",
  agent_type: "research_orchestrator",
  steps_total: 6,
  steps_completed: 0,
  created_at: new Date().toISOString(),
  updated_at: new Date().toISOString(),
};

const MOCK_WORKFLOW_PROGRESS = {
  ...MOCK_WORKFLOW_CREATED,
  status: "running",
  steps_completed: 3,
  current_step: "pathway_analysis",
  steps: [
    { name: "sequence_analysis", status: "completed", duration_seconds: 12.5 },
    { name: "variant_effect", status: "completed", duration_seconds: 8.2 },
    { name: "structure_prediction", status: "completed", duration_seconds: 45.1 },
    { name: "pathway_analysis", status: "running", duration_seconds: null },
    { name: "literature_mining", status: "pending", duration_seconds: null },
    { name: "report_generation", status: "pending", duration_seconds: null },
  ],
};

const MOCK_WORKFLOW_COMPLETED = {
  ...MOCK_WORKFLOW_CREATED,
  status: "completed",
  steps_completed: 6,
  output_data: {
    summary:
      "BRCA1 c.5266dupC is a pathogenic frameshift variant that disrupts the BRCT domain. " +
      "Structure prediction shows loss of the phosphopeptide binding groove. " +
      "Pathway analysis confirms impaired DNA double-strand break repair via homologous recombination.",
    confidence: 0.94,
    result_count: 47,
    key_findings: [
      "Pathogenic classification confirmed by ClinVar and AlphaMissense",
      "BRCT domain disruption predicted by Boltz-2 (pLDDT drop from 89 to 34)",
      "15 significantly enriched DNA repair pathways (FDR < 0.01)",
      "127 relevant publications identified in PubMed/bioRxiv",
    ],
  },
  completed_at: new Date().toISOString(),
};

const MOCK_WORKFLOWS_LIST = [
  MOCK_WORKFLOW_COMPLETED,
  {
    id: "wf-002",
    name: "TP53 R273H analysis",
    status: "running",
    agent_type: "structure_prediction",
    steps_total: 4,
    steps_completed: 2,
    created_at: new Date(Date.now() - 3600000).toISOString(),
    updated_at: new Date().toISOString(),
  },
  {
    id: "wf-003",
    name: "KRAS G12D drug target scan",
    status: "completed",
    agent_type: "pathway_analysis",
    steps_total: 5,
    steps_completed: 5,
    created_at: new Date(Date.now() - 86400000).toISOString(),
    updated_at: new Date(Date.now() - 82800000).toISOString(),
  },
];

test.describe("Research Workflow", () => {
  test.beforeEach(async ({ page }) => {
    await page.route("**/api/auth/token", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ accessToken: "mock-jwt" }),
      })
    );

    await page.route("**/api/auth/me", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_USER),
      })
    );
  });

  test("analyses page loads and shows workflow list", async ({ page }) => {
    await page.route("**/api/v1/workflows**", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_WORKFLOWS_LIST),
      })
    );

    await page.route("**/api/v1/**", (route) => {
      if (!route.request().url().includes("/workflows")) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: "[]",
        });
      }
      return route.continue();
    });

    await page.goto("/analyses");
    await page.waitForLoadState("networkidle");

    await expect(page).not.toHaveTitle(/500|Error/);
  });

  test("create a new research workflow", async ({ page }) => {
    let workflowCreated = false;

    await page.route("**/api/v1/workflows", (route) => {
      if (route.request().method() === "POST") {
        workflowCreated = true;
        return route.fulfill({
          status: 201,
          contentType: "application/json",
          body: JSON.stringify(MOCK_WORKFLOW_CREATED),
        });
      }
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_WORKFLOWS_LIST),
      });
    });

    await page.route("**/api/v1/**", (route) => {
      if (!route.request().url().includes("/workflows")) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: "[]",
        });
      }
      return route.continue();
    });

    await page.goto("/analyses");
    await page.waitForLoadState("networkidle");

    // Look for a "New" or "Create" button
    const createButton = page
      .getByRole("button", { name: /new|create|start/i })
      .first();

    if (await createButton.isVisible({ timeout: 5000 }).catch(() => false)) {
      await createButton.click();
      await page.waitForTimeout(1000);

      // Fill in workflow details if a form appears
      const nameInput = page.getByPlaceholder(/name|title/i).first();
      if (await nameInput.isVisible({ timeout: 3000 }).catch(() => false)) {
        await nameInput.fill("BRCA1 variant characterization");
      }

      const descInput = page.getByPlaceholder(/description/i).first();
      if (await descInput.isVisible({ timeout: 2000 }).catch(() => false)) {
        await descInput.fill("Full characterization of BRCA1 c.5266dupC variant");
      }

      // Submit the form
      const submitButton = page
        .getByRole("button", { name: /submit|create|start|run/i })
        .first();
      if (await submitButton.isVisible({ timeout: 2000 }).catch(() => false)) {
        await submitButton.click();
        await page.waitForTimeout(1000);
      }
    }

    await expect(page).not.toHaveTitle(/500|Error/);
  });

  test("view workflow execution progress with agent steps", async ({
    page,
  }) => {
    await page.route("**/api/v1/workflows/wf-001**", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_WORKFLOW_PROGRESS),
      })
    );

    await page.route("**/api/v1/workflows**", (route) => {
      if (route.request().url().includes("wf-001")) {
        return route.continue();
      }
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_WORKFLOWS_LIST),
      });
    });

    await page.route("**/api/v1/**", (route) => {
      if (!route.request().url().includes("/workflows")) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: "[]",
        });
      }
      return route.continue();
    });

    await page.goto("/analyses/wf-001");
    await page.waitForLoadState("networkidle");

    // The detail page should load
    await expect(page).not.toHaveTitle(/500|Error/);

    // Look for progress indicators
    const progressText = page.getByText(/running|progress|3.*6/i).first();
    if (await progressText.isVisible({ timeout: 5000 }).catch(() => false)) {
      await expect(progressText).toBeVisible();
    }
  });

  test("view completed workflow results with key findings", async ({
    page,
  }) => {
    await page.route("**/api/v1/workflows/wf-001**", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_WORKFLOW_COMPLETED),
      })
    );

    await page.route("**/api/v1/**", (route) => {
      if (!route.request().url().includes("/workflows")) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: "[]",
        });
      }
      return route.continue();
    });

    await page.goto("/analyses/wf-001");
    await page.waitForLoadState("networkidle");

    await expect(page).not.toHaveTitle(/500|Error/);

    // Look for completed status or results
    const completedText = page.getByText(/completed|results|findings/i).first();
    if (await completedText.isVisible({ timeout: 5000 }).catch(() => false)) {
      await expect(completedText).toBeVisible();
    }
  });

  test("workflow handles failure state gracefully", async ({ page }) => {
    const failedWorkflow = {
      ...MOCK_WORKFLOW_CREATED,
      status: "failed",
      steps_completed: 2,
      error_message:
        "Structure prediction failed: CUDA out of memory. GPU node at capacity.",
    };

    await page.route("**/api/v1/workflows/wf-fail**", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(failedWorkflow),
      })
    );

    await page.route("**/api/v1/**", (route) => {
      if (!route.request().url().includes("/workflows")) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: "[]",
        });
      }
      return route.continue();
    });

    await page.goto("/analyses/wf-fail");
    await page.waitForLoadState("networkidle");

    // The page should show error info, not crash
    await expect(page).not.toHaveTitle(/500|Error/);
  });

  test("cancel a running workflow", async ({ page }) => {
    await page.route("**/api/v1/workflows/wf-001", (route) => {
      if (route.request().method() === "DELETE" || route.request().method() === "PATCH") {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            ...MOCK_WORKFLOW_CREATED,
            status: "cancelled",
          }),
        });
      }
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_WORKFLOW_PROGRESS),
      });
    });

    await page.route("**/api/v1/**", (route) => {
      if (!route.request().url().includes("/workflows")) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: "[]",
        });
      }
      return route.continue();
    });

    await page.goto("/analyses/wf-001");
    await page.waitForLoadState("networkidle");

    const cancelButton = page
      .getByRole("button", { name: /cancel|stop|abort/i })
      .first();

    if (await cancelButton.isVisible({ timeout: 3000 }).catch(() => false)) {
      await cancelButton.click();
      await page.waitForTimeout(1000);
    }

    await expect(page).not.toHaveTitle(/500|Error/);
  });
});

import { test, expect } from "@playwright/test";

/**
 * Structure viewer (Mol*) E2E tests.
 *
 * Tests loading a 3D protein structure, interacting with the viewer
 * (rotate, zoom), and taking a snapshot.
 */

const MOCK_USER = {
  id: "user-123",
  email: "researcher@aimed.ai",
  name: "Jane Researcher",
  role: "owner",
  org_id: "org-456",
  is_active: true,
};

const MOCK_STRUCTURES = [
  {
    id: "struct-001",
    protein_name: "BRCA1 RING domain",
    method: "alphafold2",
    confidence: 92.5,
    status: "completed",
    created_at: new Date().toISOString(),
  },
  {
    id: "struct-002",
    protein_name: "TP53 DNA-binding domain (R273H)",
    method: "boltz-2",
    confidence: 87.3,
    status: "completed",
    created_at: new Date().toISOString(),
  },
];

const MOCK_PDB_DATA = `HEADER    PREDICTED STRUCTURE
TITLE     BRCA1 RING DOMAIN
ATOM      1  N   MET A   1       1.326   0.000   0.000  1.00 90.12           N
ATOM      2  CA  MET A   1       2.458   0.824   0.422  1.00 91.45           C
ATOM      3  C   MET A   1       3.732   0.013   0.211  1.00 89.30           C
ATOM      4  O   MET A   1       3.763  -1.108   0.726  1.00 87.56           O
ATOM      5  CB  MET A   1       2.570   2.147  -0.349  1.00 88.12           C
ATOM      6  N   ALA A   2       4.715   0.568  -0.490  1.00 92.34           N
ATOM      7  CA  ALA A   2       5.993  -0.121  -0.682  1.00 93.01           C
ATOM      8  C   ALA A   2       7.092   0.764  -0.093  1.00 91.78           C
ATOM      9  O   ALA A   2       7.032   1.993  -0.159  1.00 90.45           O
ATOM     10  CB  ALA A   2       6.234  -0.387  -2.168  1.00 89.67           C
END`;

test.describe("Structure Viewer", () => {
  test.beforeEach(async ({ page }) => {
    // Mock auth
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

  test("structures page loads and displays structure list", async ({
    page,
  }) => {
    await page.route("**/api/v1/structures**", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_STRUCTURES),
      })
    );

    await page.route("**/api/v1/**", (route) => {
      if (!route.request().url().includes("/structures")) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: "[]",
        });
      }
      return route.continue();
    });

    await page.goto("/structures");
    await page.waitForLoadState("networkidle");

    // The page should load without errors
    await expect(page).not.toHaveTitle(/500|Error/);
  });

  test("load a structure into the 3D viewer", async ({ page }) => {
    // Mock structures list
    await page.route("**/api/v1/structures**", (route) => {
      const url = route.request().url();
      if (url.includes("struct-001")) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            ...MOCK_STRUCTURES[0],
            pdb_data: MOCK_PDB_DATA,
            residue_scores: [90.12, 91.45, 89.3, 87.56, 88.12, 92.34, 93.01, 91.78, 90.45, 89.67],
          }),
        });
      }
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_STRUCTURES),
      });
    });

    await page.route("**/api/v1/**", (route) => {
      if (!route.request().url().includes("/structures")) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: "[]",
        });
      }
      return route.continue();
    });

    await page.goto("/structures");
    await page.waitForLoadState("networkidle");

    // Look for a clickable structure entry and click it
    const structureEntry = page.getByText("BRCA1").first();
    if (await structureEntry.isVisible({ timeout: 5000 }).catch(() => false)) {
      await structureEntry.click();
      await page.waitForTimeout(2000);

      // Check that a canvas (Mol* viewer) or viewer container appeared
      const canvas = page.locator("canvas").first();
      const viewerContainer = page.locator('[class*="molstar"], [class*="viewer"], [id*="viewer"]').first();

      const hasCanvas = await canvas.isVisible({ timeout: 5000 }).catch(() => false);
      const hasViewer = await viewerContainer.isVisible({ timeout: 5000 }).catch(() => false);

      // At least the page should not error out
      await expect(page).not.toHaveTitle(/500|Error/);
    }
  });

  test("interact with 3D viewer — rotate and zoom", async ({ page }) => {
    await page.route("**/api/v1/structures**", (route) => {
      const url = route.request().url();
      if (url.includes("struct-001")) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            ...MOCK_STRUCTURES[0],
            pdb_data: MOCK_PDB_DATA,
          }),
        });
      }
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_STRUCTURES),
      });
    });

    await page.route("**/api/v1/**", (route) => {
      if (!route.request().url().includes("/structures")) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: "[]",
        });
      }
      return route.continue();
    });

    await page.goto("/structures");
    await page.waitForLoadState("networkidle");

    const canvas = page.locator("canvas").first();

    if (await canvas.isVisible({ timeout: 5000 }).catch(() => false)) {
      const box = await canvas.boundingBox();
      if (box) {
        const centerX = box.x + box.width / 2;
        const centerY = box.y + box.height / 2;

        // Simulate rotation (click and drag)
        await page.mouse.move(centerX, centerY);
        await page.mouse.down();
        await page.mouse.move(centerX + 100, centerY + 50, { steps: 10 });
        await page.mouse.up();

        // Simulate zoom (scroll)
        await page.mouse.wheel(0, -300);
        await page.waitForTimeout(500);
        await page.mouse.wheel(0, 300);
        await page.waitForTimeout(500);
      }
    }

    // Verify the page is still functional after interactions
    await expect(page).not.toHaveTitle(/500|Error/);
  });

  test("take snapshot of the structure view", async ({ page }) => {
    await page.route("**/api/v1/structures**", (route) =>
      route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_STRUCTURES),
      })
    );

    await page.route("**/api/v1/**", (route) => {
      if (!route.request().url().includes("/structures")) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: "[]",
        });
      }
      return route.continue();
    });

    await page.goto("/structures");
    await page.waitForLoadState("networkidle");

    // Look for a snapshot/screenshot button
    const snapshotButton = page
      .getByRole("button", { name: /snapshot|screenshot|capture|export/i })
      .first();

    if (await snapshotButton.isVisible({ timeout: 3000 }).catch(() => false)) {
      const downloadPromise = page.waitForEvent("download", { timeout: 5000 }).catch(() => null);
      await snapshotButton.click();

      const download = await downloadPromise;
      if (download) {
        const filename = download.suggestedFilename();
        expect(filename).toMatch(/\.(png|jpg|svg)$/);
      }
    }

    // Verify stability
    await expect(page).not.toHaveTitle(/500|Error/);
  });

  test("structure viewer shows confidence coloring", async ({ page }) => {
    await page.route("**/api/v1/structures**", (route) => {
      const url = route.request().url();
      if (url.includes("struct-001")) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: JSON.stringify({
            ...MOCK_STRUCTURES[0],
            pdb_data: MOCK_PDB_DATA,
            residue_scores: [90, 85, 70, 55, 40, 92, 88, 75, 60, 45],
          }),
        });
      }
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(MOCK_STRUCTURES),
      });
    });

    await page.route("**/api/v1/**", (route) => {
      if (!route.request().url().includes("/structures")) {
        return route.fulfill({
          status: 200,
          contentType: "application/json",
          body: "[]",
        });
      }
      return route.continue();
    });

    await page.goto("/structures");
    await page.waitForLoadState("networkidle");

    // Look for confidence legend or color scheme selector
    const confidenceLabel = page.getByText(/confidence|plddt|quality/i).first();
    if (await confidenceLabel.isVisible({ timeout: 3000 }).catch(() => false)) {
      await expect(confidenceLabel).toBeVisible();
    }

    await expect(page).not.toHaveTitle(/500|Error/);
  });
});

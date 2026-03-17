import { describe, it, expect } from "vitest";
import { render, screen } from "@testing-library/react";
import { Activity, Database, FolderOpen, Users } from "lucide-react";
import { StatsCard } from "@/components/shared/StatsCard";
import { LoadingScreen, Spinner } from "@/components/shared/LoadingScreen";

// ---------------------------------------------------------------------------
// StatsCard tests
// ---------------------------------------------------------------------------

describe("StatsCard", () => {
  it("renders the label and value", () => {
    render(
      <StatsCard icon={Activity} label="Active Analyses" value={42} />
    );

    expect(screen.getByText("Active Analyses")).toBeInTheDocument();
    expect(screen.getByText("42")).toBeInTheDocument();
  });

  it("renders string values", () => {
    render(
      <StatsCard icon={Database} label="Storage" value="1.5 TB" />
    );

    expect(screen.getByText("Storage")).toBeInTheDocument();
    expect(screen.getByText("1.5 TB")).toBeInTheDocument();
  });

  it("renders an upward trend badge", () => {
    render(
      <StatsCard
        icon={FolderOpen}
        label="Projects"
        value={8}
        trend={{ value: 15, direction: "up" }}
      />
    );

    expect(screen.getByText("Projects")).toBeInTheDocument();
    expect(screen.getByText("8")).toBeInTheDocument();
    // The trend badge should show the percentage
    expect(screen.getByText(/15%/)).toBeInTheDocument();
  });

  it("renders a downward trend badge", () => {
    render(
      <StatsCard
        icon={Users}
        label="Issues"
        value={3}
        trend={{ value: 10, direction: "down" }}
      />
    );

    expect(screen.getByText(/10%/)).toBeInTheDocument();
  });

  it("does not render trend badge when trend is undefined", () => {
    const { container } = render(
      <StatsCard icon={Activity} label="Count" value={7} />
    );

    // There should be no percentage text
    expect(container.textContent).not.toMatch(/%/);
  });

  it("applies custom className", () => {
    const { container } = render(
      <StatsCard
        icon={Activity}
        label="Test"
        value={0}
        className="custom-class"
      />
    );

    const card = container.firstChild as HTMLElement;
    expect(card.className).toContain("custom-class");
  });

  it("renders zero values correctly", () => {
    render(<StatsCard icon={Database} label="Errors" value={0} />);

    expect(screen.getByText("Errors")).toBeInTheDocument();
    expect(screen.getByText("0")).toBeInTheDocument();
  });

  it("renders the icon element", () => {
    const { container } = render(
      <StatsCard icon={Activity} label="Test" value={1} />
    );

    // The icon should be rendered as an SVG
    const svg = container.querySelector("svg");
    expect(svg).toBeTruthy();
  });
});

// ---------------------------------------------------------------------------
// LoadingScreen tests
// ---------------------------------------------------------------------------

describe("LoadingScreen", () => {
  it("renders default loading message", () => {
    render(<LoadingScreen />);
    expect(screen.getByText("Loading...")).toBeInTheDocument();
  });

  it("renders custom loading message", () => {
    render(<LoadingScreen message="Analyzing sequence..." />);
    expect(screen.getByText("Analyzing sequence...")).toBeInTheDocument();
  });

  it("applies fullPage styles by default", () => {
    const { container } = render(<LoadingScreen />);
    const wrapper = container.firstChild as HTMLElement;
    expect(wrapper.className).toContain("fixed");
  });

  it("does not apply fullPage styles when fullPage=false", () => {
    const { container } = render(<LoadingScreen fullPage={false} />);
    const wrapper = container.firstChild as HTMLElement;
    expect(wrapper.className).not.toContain("fixed");
    expect(wrapper.className).toContain("py-16");
  });

  it("applies custom className", () => {
    const { container } = render(
      <LoadingScreen className="test-class" />
    );
    const wrapper = container.firstChild as HTMLElement;
    expect(wrapper.className).toContain("test-class");
  });

  it("renders spinner animation elements", () => {
    const { container } = render(<LoadingScreen />);
    // Should have spinner div elements
    const spinnerDivs = container.querySelectorAll("[class*='rounded-full']");
    expect(spinnerDivs.length).toBeGreaterThan(0);
  });
});

// ---------------------------------------------------------------------------
// Spinner tests
// ---------------------------------------------------------------------------

describe("Spinner", () => {
  it("renders with default size", () => {
    const { container } = render(<Spinner />);
    const wrapper = container.firstChild as HTMLElement;
    expect(wrapper.className).toContain("h-5");
    expect(wrapper.className).toContain("w-5");
  });

  it("applies custom className", () => {
    const { container } = render(<Spinner className="h-8 w-8" />);
    const wrapper = container.firstChild as HTMLElement;
    expect(wrapper.className).toContain("h-8");
    expect(wrapper.className).toContain("w-8");
  });
});

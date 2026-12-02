import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { rampFor } from "../theme/tokens";
import fixture from "./fixture.json";

afterEach(() => vi.restoreAllMocks());
const ok = () => new Response(JSON.stringify(fixture));

describe("dashboard", () => {
  it("shows a skeleton, then every section", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(ok());
    render(<App />);
    expect(screen.getAllByLabelText("Loading results").length).toBeGreaterThan(0);
    await waitFor(() => expect(screen.getByText(/Autopilot switches on dossier by dossier/)).toBeTruthy());
    for (const h of [/Coverage grows/, /A year of purchase invoices/, /A threshold each firm has earned/, /simplest reader/, /Bank lines matched/, /Year-end review/]) {
      expect(screen.getByRole("heading", { name: h })).toBeTruthy();
    }
    expect(screen.getByRole("img", { name: /Coverage by dossier and month/ })).toBeTruthy();
  });

  it("explains a failed load and retries", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(new Response("", { status: 503 })).mockResolvedValue(ok());
    render(<App />);
    await waitFor(() => expect(screen.getByRole("alert")).toBeTruthy());
    fireEvent.click(screen.getByText("Try again"));
    await waitFor(() => expect(screen.getByText(/Autopilot switches on/)).toBeTruthy());
    expect(spy).toHaveBeenCalledTimes(2);
  });

  it("shows an empty state", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ ...fixture, table: [] })));
    render(<App />);
    await waitFor(() => expect(screen.getByText("No results yet")).toBeTruthy());
  });

  it("opens the ablations on request", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(ok());
    render(<App />);
    const b = await screen.findByRole("button", { name: /ablations/ });
    fireEvent.click(b);
    await waitFor(() => expect(screen.getByText("Engine without memory")).toBeTruthy());
  });
});

describe("ramp", () => {
  it("maps coverage to the five steps", () => {
    expect(rampFor(0)).toBe("var(--ramp-0)");
    expect(rampFor(0.5)).toBe("var(--ramp-2)");
    expect(rampFor(1)).toBe("var(--ramp-4)");
  });
});

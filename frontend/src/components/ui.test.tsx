import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { RecordCard } from "./RecordDrawer";
import { ErrorBox, RecordChip } from "./ui";
import { ApiError } from "../api/client";
import { txu, utc, ratio, fromInput } from "../lib/format";

describe("format", () => {
  it("formats integer minor units and UTC", () => {
    expect(txu(30000)).toBe("300 TXU");
    expect(txu(30050)).toBe("300.50 TXU");
    expect(utc("2026-03-14T13:05:00Z")).toBe("2026-03-14 13:05 UTC");
    expect(fromInput("2026-03-14T12:00")).toBe("2026-03-14T12:00:00Z");
    expect(ratio({ num: 0, den: 0 })).toMatch(/n\/a/);
  });
});

describe("safe rendering", () => {
  it("renders untrusted record text as text, never HTML", () => {
    render(<ul><RecordCard r={{ record_id: "R05", record_type: "context", kind: "context", wallet_id: "W-H", category: "payment_processor",
      summary: "<img src=x onerror=alert(1)>", source: "fixture", observed_utc: "2026-03-14T00:00:00Z", received_utc: "2026-03-14T00:00:00Z",
      details: {}, introduced_version: 2 }} /></ul>);
    expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
    expect(document.querySelector("img")).toBeNull();
  });

  it("shows denied errors with code and request id", () => {
    render(<ErrorBox error={new ApiError(403, "PASSPORT_DENIED", "Denied before execution", {}, "req-9")} />);
    expect(screen.getByRole("alert")).toHaveTextContent("Denied.");
    expect(screen.getByRole("alert")).toHaveTextContent("PASSPORT_DENIED · req-9");
  });

  it("record chips are keyboard-operable buttons", async () => {
    const opened: string[] = [];
    render(<MemoryRouter><RecordChip id="T01" onOpen={(id) => opened.push(id)} /></MemoryRouter>);
    const chip = screen.getByRole("button", { name: "Open record T01" });
    chip.focus();
    await userEvent.keyboard("{Enter}");
    expect(opened).toEqual(["T01"]);
  });
});

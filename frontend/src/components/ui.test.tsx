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

  it("renders a fetched public reference as text with unlinked, pinned sources", () => {
    render(<ul><RecordCard r={{ record_id: "P01", record_type: "reference", kind: "reference", wallet_id: null,
      category: "typology_payment_processing", summary: "Legitimate payment processing", source: "olostep:/v1/answers",
      observed_utc: "2026-12-19T09:00:00Z", received_utc: "2026-12-19T09:00:00Z", introduced_version: 2,
      details: { topic: "payment_processing", title: "Legitimate payment processing", task: "generic question",
        provider: "olostep", endpoint: "POST /v1/answers", answer_id: "answer_1", retrieved_utc: "2026-12-19T09:00:00Z",
        summary: "<b onmouseover=alert(1)>bold</b>", legitimate_indicators: ["Merchant agreement"],
        distinguishing_records: ["Settlement report"], limitations: null, not_found_fields: ["limitations"],
        sources: [{ url: "https://www.fatf-gafi.org/guidance", title: "Guidance", status_code: 200, scrape_id: "s1",
          markdown_sha256: "a".repeat(64), markdown_chars: 10 }], entry_sha256: "b".repeat(64) } }} /></ul>);
    expect(screen.getByText("<b onmouseover=alert(1)>bold</b>")).toBeInTheDocument();
    expect(document.querySelector("b")).toBeNull();
    expect(screen.getByText(/https:\/\/www\.fatf-gafi\.org\/guidance/)).toBeInTheDocument();
    expect(document.querySelector("a")).toBeNull();
    expect(screen.getByText(/never counted as support/)).toBeInTheDocument();
    expect(screen.getByText(/NOT_FOUND\): limitations/)).toBeInTheDocument();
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

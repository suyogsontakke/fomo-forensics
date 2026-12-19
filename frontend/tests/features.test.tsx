// @vitest-environment jsdom
import { it, expect, vi } from "vitest";
import { render, cleanup } from "@testing-library/react";
import { total } from "../src/motion/Network";
import { stamps, Envelope, Modal } from "../src/motion/Signature";
it.each(["revoked", "expired", "rotated"])(
  "Valid signature on %s credential",
  (status) =>
    expect(
      stamps({ signature_valid: true, authorized: false, status }),
    ).toEqual(["SIGNATURE VALID", status.toUpperCase()]),
);
it("invalid credential", () =>
  expect(stamps({ signature_valid: false, authorized: false })).toEqual([
    "SIGNATURE INVALID",
    "INELIGIBLE",
  ]));
it("inflow derives from observed amounts", () => {
  let rows = [
    { target: "H", amount_minor: 10000 },
    { target: "Z", amount_minor: 300 },
  ];
  expect(total(rows, "H")).toBe(100);
  rows[0].amount_minor = 25000;
  expect(total(rows, "H")).toBe(250);
});
it("envelope excludes secrets", () => {
  let args = {
    name: "Lee",
    password: "secret",
    invite_code: "INV",
    done: vi.fn(),
  };
  let ui = render(<Envelope {...args} />);
  expect(ui.container.innerHTML).not.toMatch(/secret|INV|<input/);
  cleanup();
});
it("modal restores focus", () => {
  HTMLDialogElement.prototype.showModal = vi.fn();
  HTMLDialogElement.prototype.close = vi.fn();
  let b = document.createElement("button");
  document.body.append(b);
  b.focus();
  let ui = render(
    <Modal close={() => {}} title="T04">
      <button>Next</button>
    </Modal>,
  );
  ui.getByText("Next").focus();
  cleanup();
  expect(document.activeElement).toBe(b);
});

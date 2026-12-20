import { describe, expect, it } from "vitest";

import { artifactEntries } from "@/lib/artifacts";
import { compactNumber, formatCurrency, providerConfigured, toErrorMessage } from "@/lib/format";
import type { StudyArtifactRead, SystemStatusRead } from "@/types/api";

function artifact(items: unknown[]): StudyArtifactRead {
  return { id: "a1", video_id: "v1", artifact_type: "flashcards", language: "vi", content: { items }, model_name: "m", created_at: "" };
}

describe("format helpers", () => {
  it("formats numbers and money", () => {
    expect(formatCurrency(19.99)).toBe("$19.99");
    expect(compactNumber(18420)).toBe("18K");
  });

  it("reads error messages", () => {
    expect(toErrorMessage(new Error("boom"))).toBe("boom");
    expect(toErrorMessage("nope")).toBe("Unexpected error");
  });

  it("checks provider configuration", () => {
    const status = { groq_configured: true, openai_configured: false } as SystemStatusRead;
    expect(providerConfigured(status, "groq")).toBe(true);
    expect(providerConfigured(status, "openai")).toBe(false);
    expect(providerConfigured(null, "groq")).toBe(false);
  });
});

describe("artifactEntries", () => {
  it("maps every artifact shape to title and body", () => {
    const entries = artifactEntries(
      artifact([
        { front: "Q1", back: "A1" },
        { term: "Gradient", explanation: "Slope" },
        { question: "2+2?", answer: "4" },
        { title: "Intro", bullets: ["one", "two"] },
        "plain text",
      ]),
    );
    expect(entries).toEqual([
      { title: "Q1", body: "A1" },
      { title: "Gradient", body: "Slope" },
      { title: "2+2?", body: "4" },
      { title: "Intro", body: "one • two" },
      { title: "Item 5", body: "plain text" },
    ]);
  });

  it("limits the list and tolerates missing items", () => {
    expect(artifactEntries(artifact(Array.from({ length: 20 }, (_, index) => ({ front: `Q${index}`, back: "A" }))))).toHaveLength(12);
    expect(artifactEntries({ ...artifact([]), content: {} })).toEqual([]);
  });
});

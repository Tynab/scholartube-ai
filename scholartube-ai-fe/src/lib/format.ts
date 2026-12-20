import type { AIProvider, SystemStatusRead } from "@/types/api";

export function toErrorMessage(exception: unknown): string {
  return exception instanceof Error && exception.message ? exception.message : "Unexpected error";
}

export function providerConfigured(status: SystemStatusRead | null, provider: AIProvider): boolean {
  if (!status) return false;
  return provider === "openai" ? status.openai_configured : status.groq_configured;
}

export function providerLabel(provider: AIProvider): string {
  return provider === "openai" ? "OpenAI" : "Groq";
}

export function compactNumber(value: number): string {
  return new Intl.NumberFormat("en", { notation: "compact" }).format(value);
}

export function formatCurrency(value: number): string {
  return new Intl.NumberFormat("en", { style: "currency", currency: "USD" }).format(value);
}

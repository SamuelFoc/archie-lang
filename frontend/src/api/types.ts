// Friendly aliases over the types generated from the backend's OpenAPI schema
// (src/api/schema.ts — regenerate with `npm run generate:api`). The backend
// is authoritative; do not hand-write model types here.
import { archieTypeValues } from "./schema";
import type { components } from "./schema";

type Schemas = components["schemas"];

export type ArchieType = Schemas["ArchieType"];
export type Parameter = Schemas["Parameter"];
export type Method = Schemas["Method-Output"];
export type Dependency = Schemas["Dependency"];
export type Component = Schemas["Component-Output"];
export type Project = Schemas["Project-Output"];
export type ProjectInput = Schemas["Project-Input"];
export type ProjectSummary = Schemas["ProjectSummaryOut"];
export type ProjectResponse = Schemas["ProjectOut"];
export type ValidationIssue = Schemas["ValidationError"];

export const ARCHIE_TYPES: readonly ArchieType[] = archieTypeValues;
// Editor convenience only: the backend still rejects Void parameters.
export const PARAMETER_TYPES = ARCHIE_TYPES.filter((t) => t !== "Void");

export type Diagnostic = Schemas["Diagnostic"];
export type ValidationResponse = Schemas["ValidationOut"];
export type BuildResponse = Schemas["BuildOut"];
export type Build = Schemas["Build"];
export type RunResult = Schemas["RunResult"];
export type Provider = Schemas["ProviderOut"];
export type Providers = Schemas["ProvidersOut"];
export type Job = Schemas["JobOut"];
export type JobEvent = Schemas["JobEventOut"];
export type Graph = Schemas["GraphOut"];
export type GraphComponent = Schemas["GraphComponentOut"];

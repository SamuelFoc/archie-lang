// Friendly aliases over the types generated from the backend's OpenAPI schema
// (src/api/schema.ts — regenerate with `npm run generate:api`). The backend
// is authoritative; do not hand-write model types here.
import { archieTypeValues } from "./schema";
import type { components } from "./schema";

type Schemas = components["schemas"];

/** A built-in type. Type references in general are strings (see typeOptions). */
export type ArchieType = Schemas["ArchieType"];
/** A type reference: built-in type, dataclass ID or List[...]. */
export type TypeRef = string;
export type Parameter = Schemas["Parameter"];
export type Method = Schemas["Method-Output"];
export type Dependency = Schemas["Dependency"];
export type Component = Schemas["Component-Output"];
export type Dataclass = Schemas["Dataclass-Output"];
export type DataclassField = Schemas["DataclassField-Output"];
export type EnumType = Schemas["EnumType-Output"];
export type EnumValue = Schemas["EnumValue-Output"];
export type ErrorType = Schemas["ErrorType-Output"];
/** Anything with an ID and a name: dataclasses, enums, errors, interfaces. */
export interface Named {
  id: string;
  name: string;
}
export type StateField = Schemas["StateField-Output"];
export type SettingField = Schemas["SettingField-Output"];
export type Interface = Schemas["Interface-Output"];
export type Composition = Schemas["Composition-Output"];
export type Instance = Schemas["Instance-Output"];
export type Binding = Schemas["Binding-Output"];
export type MethodTest = Schemas["MethodTest-Output"];
export type TestReport = Schemas["TestReport"];
export type TestResult = Schemas["TestResult"];
export type StateUse = Schemas["StateUse-Output"];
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
export type BuildManifest = Schemas["BuildManifest"];
export type RunResult = Schemas["RunResult"];
export type Provider = Schemas["ProviderOut"];
export type Providers = Schemas["ProvidersOut"];
export type Job = Schemas["JobOut"];
export type JobEvent = Schemas["JobEventOut"];
export type Graph = Schemas["GraphOut"];
export type GraphComponent = Schemas["GraphComponentOut"];
export type DataclassShape = Schemas["DataclassShape"];
export type Language = Schemas["LanguageOut"];

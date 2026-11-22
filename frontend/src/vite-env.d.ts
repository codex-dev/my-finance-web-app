/// <reference types="vite/client" />

// Explicit side-effect import typing for the global stylesheet.
declare module "*.css";

interface ImportMetaEnv {
  readonly VITE_SUPABASE_URL: string;
  readonly VITE_SUPABASE_PUBLISHABLE_KEY: string;
  readonly VITE_API_URL?: string;
}
interface ImportMeta { readonly env: ImportMetaEnv; }

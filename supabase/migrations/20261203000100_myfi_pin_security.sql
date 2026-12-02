-- MyFi shared Accounts PIN and multi-device session security.
-- Apply this migration to the Supabase PostgreSQL database before deploying the backend.

CREATE TABLE IF NOT EXISTS public.myfi_pin_security (
    user_id uuid PRIMARY KEY,
    pin_salt text,
    pin_hash text,
    failed_attempts integer NOT NULL DEFAULT 0 CHECK (failed_attempts BETWEEN 0 AND 3),
    must_change_pin boolean NOT NULL DEFAULT false,
    revoked_before timestamptz,
    updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.myfi_pin_security ADD COLUMN IF NOT EXISTS must_change_pin boolean NOT NULL DEFAULT false;

CREATE TABLE IF NOT EXISTS public.myfi_auth_sessions (
    session_id uuid PRIMARY KEY,
    user_id uuid NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    last_seen_at timestamptz NOT NULL DEFAULT now(),
    revoked_at timestamptz
);

CREATE INDEX IF NOT EXISTS idx_myfi_auth_sessions_user_active
    ON public.myfi_auth_sessions (user_id)
    WHERE revoked_at IS NULL;

-- These tables are accessed only by the trusted FastAPI backend using its
-- database connection. Do not expose them through the Supabase client API.
ALTER TABLE public.myfi_pin_security ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.myfi_auth_sessions ENABLE ROW LEVEL SECURITY;

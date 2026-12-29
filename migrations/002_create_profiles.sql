CREATE TABLE public.profiles (
    id UUID PRIMARY KEY
        REFERENCES auth.users(id)
        ON DELETE CASCADE,

    name TEXT NOT NULL,

    email TEXT NOT NULL UNIQUE,

    role TEXT NOT NULL DEFAULT 'employee'
        CHECK (role IN ('admin', 'employee')),

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE POLICY "Users can read own profile"
ON public.profiles
FOR SELECT
TO authenticated
USING (auth.uid() = id);

CREATE POLICY "Users can update own profile"
ON public.profiles
FOR UPDATE
TO authenticated
USING (auth.uid() = id)
WITH CHECK (auth.uid() = id);

ALTER TABLE public.profiles
ENABLE ROW LEVEL SECURITY;

REVOKE ALL ON public.profiles
FROM PUBLIC, anon, authenticated;

GRANT SELECT ON public.profiles
TO authenticated;

GRANT UPDATE (name) ON public.profiles
TO authenticated;

-- Clients cannot supply a role or create another user's profile.
GRANT INSERT (id, name, email) ON public.profiles TO authenticated;

CREATE POLICY "Create own employee profile"
ON public.profiles FOR INSERT TO authenticated
WITH CHECK (
    id = (SELECT auth.uid())
    AND email = (SELECT auth.jwt() ->> 'email')
    AND role = 'employee'
    AND length(trim(name)) BETWEEN 1 AND 100
);

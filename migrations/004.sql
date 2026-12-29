CREATE OR REPLACE FUNCTION private.change_user_role(
    p_user_id UUID,
    p_role TEXT
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = ''
AS $$
DECLARE
    updated_profile JSONB;
BEGIN
    -- Verify administrator privileges
    IF private.is_admin() IS NOT TRUE THEN
        RAISE SQLSTATE 'PT403'
        USING MESSAGE = 'Administrator access required.';
    END IF;

    -- Validate role
    IF p_role IS NULL OR p_role NOT IN ('admin', 'employee') THEN
        RAISE SQLSTATE 'PT422'
        USING MESSAGE = 'Invalid role.';
    END IF;

    -- Prevent self-demotion
    IF auth.uid() = p_user_id AND p_role = 'employee' THEN
        RAISE SQLSTATE 'PT403'
        USING MESSAGE = 'Cannot remove your own admin role.';
    END IF;

    -- Update target user
    UPDATE public.profiles AS p
    SET role = p_role
    WHERE p.id = p_user_id
    RETURNING to_jsonb(p) INTO updated_profile;

    IF NOT FOUND THEN
        RAISE SQLSTATE 'PT404'
        USING MESSAGE = 'User not found.';
    END IF;

    RETURN updated_profile;
END;
$$;
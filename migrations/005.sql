-- Create private storage bucket

INSERT INTO storage.buckets (
    id,
    name,
    public,
    file_size_limit,
    allowed_mime_types
)
VALUES (
    'documents',
    'documents',
    FALSE,
    4000000,
    ARRAY['application/pdf']
);


-- Create documents table

CREATE TABLE public.documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    title TEXT NOT NULL
        CHECK (length(trim(title)) > 0),

    file_name TEXT NOT NULL,

    storage_path TEXT NOT NULL UNIQUE,

    category TEXT NOT NULL
        CHECK (length(trim(category)) > 0),

    size_bytes BIGINT NOT NULL
        CHECK (size_bytes > 0 AND size_bytes <= 4000000),

    page_count INTEGER NOT NULL
        CHECK (page_count > 0),

    checksum TEXT NOT NULL UNIQUE
        CHECK (checksum ~ '^[a-f0-9]{64}$'),

    status TEXT NOT NULL DEFAULT 'processing'
        CHECK (status IN ('processing', 'ready', 'failed')),

    error_message TEXT,

    version INTEGER NOT NULL DEFAULT 1
        CHECK (version > 0),

    uploaded_by UUID NOT NULL
        REFERENCES public.profiles(id),

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- Indexes

CREATE INDEX idx_documents_category
ON public.documents(category);

CREATE INDEX idx_documents_status
ON public.documents(status);

CREATE INDEX idx_documents_created_at
ON public.documents(created_at DESC);

CREATE INDEX idx_documents_title
ON public.documents(title);

CREATE INDEX idx_documents_uploaded_by
ON public.documents(uploaded_by);


-- Enable Row Level Security

ALTER TABLE public.documents
ENABLE ROW LEVEL SECURITY;


-- Table permissions

REVOKE ALL ON public.documents
FROM PUBLIC, anon, authenticated;

GRANT SELECT, INSERT, UPDATE, DELETE
ON public.documents
TO authenticated;


-- Authenticated users can read documents

CREATE POLICY "Users can read documents"
ON public.documents
FOR SELECT
TO authenticated
USING (TRUE);


-- Only admins can create documents

CREATE POLICY "Admins can insert documents"
ON public.documents
FOR INSERT
TO authenticated
WITH CHECK (
    (SELECT private.is_admin())
    AND uploaded_by = (SELECT auth.uid())
);


-- Only admins can update documents

CREATE POLICY "Admins can update documents"
ON public.documents
FOR UPDATE
TO authenticated
USING ((SELECT private.is_admin()))
WITH CHECK ((SELECT private.is_admin()));


-- Only admins can delete documents

CREATE POLICY "Admins can delete documents"
ON public.documents
FOR DELETE
TO authenticated
USING ((SELECT private.is_admin()));


-- Storage policies

CREATE POLICY "Admins can upload PDFs"
ON storage.objects
FOR INSERT
TO authenticated
WITH CHECK (
    bucket_id = 'documents'
    AND (SELECT private.is_admin())
);


CREATE POLICY "Users can read PDFs"
ON storage.objects
FOR SELECT
TO authenticated
USING (
    bucket_id = 'documents'
    AND (
        (SELECT private.is_admin())
        OR EXISTS (
            SELECT 1
            FROM public.documents d
            WHERE d.storage_path = storage.objects.name
        )
    )
);


CREATE POLICY "Admins can delete PDFs"
ON storage.objects
FOR DELETE
TO authenticated
USING (
    bucket_id = 'documents'
    AND (SELECT private.is_admin())
);


NOTIFY pgrst, 'reload schema';
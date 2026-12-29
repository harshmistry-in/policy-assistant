create extension if not exists vector with schema extensions;
set search_path = public, extensions;

create table public.chunks (
    id uuid primary key default gen_random_uuid(),
    document_id uuid not null references public.documents(id) on delete cascade,
    page integer not null check (page > 0),
    chunk_index integer not null check (chunk_index >= 0),
    content text not null,
    character_count integer generated always as (length(content)) stored,
    embedding vector(768) not null,
    unique (document_id, chunk_index)
);

create index chunks_cosine_idx on public.chunks using hnsw (embedding vector_cosine_ops);
alter table public.chunks enable row level security;
revoke all on public.chunks from public, anon, authenticated;
grant select, insert, delete on public.chunks to authenticated;

create policy "Admins manage chunks" on public.chunks
for all to authenticated using ((select private.is_admin()))
with check ((select private.is_admin()));

create policy "Employees read ready chunks" on public.chunks
for select to authenticated using (
    exists (select 1 from public.documents d
            where d.id = document_id and d.status = 'ready')
);

-- One transaction. A bad vector rolls back the entire insert and status change.
create function public.save_chunks(doc_id uuid, items jsonb)
returns void language plpgsql security invoker set search_path = public, extensions as $$
begin
    if not private.is_admin() then
        raise sqlstate 'PT403' using message = 'Admin required';
    end if;

    insert into public.chunks (document_id, page, chunk_index, content, embedding)
    select doc_id, x.page, x.chunk_index, x.content, x.embedding::text::vector
    from jsonb_to_recordset(items) as x(page int, chunk_index int, content text, embedding jsonb);

    if not found then
        raise sqlstate 'PT422' using message = 'No chunks';
    end if;

    update public.documents
    set status = 'ready', error_message = null, updated_at = now()
    where id = doc_id;
end;
$$;

-- Smaller cosine distance means a better match. Return similarity to the API.
create function public.match_chunks(
    query_vector vector(768), min_score float, top_k int,
    category_filter text default null, document_filter uuid default null
)
returns table (chunk_id uuid, document_id uuid, title text, page int, content text, score float)
language sql stable security invoker set search_path = public, extensions as $$
    select c.id, d.id, d.title, c.page, c.content, 1 - (c.embedding <=> query_vector)
    from public.chunks c join public.documents d on d.id = c.document_id
    where d.status = 'ready'
      and (category_filter is null or d.category = category_filter)
      and (document_filter is null or d.id = document_filter)
      and 1 - (c.embedding <=> query_vector) >= min_score
    order by c.embedding <=> query_vector
    limit least(top_k, 20);
$$;

revoke execute on function public.save_chunks(uuid,jsonb) from public, anon;
revoke execute on function public.match_chunks(vector,float,int,text,uuid) from public, anon;
grant execute on function public.save_chunks(uuid,jsonb) to authenticated;
grant execute on function public.match_chunks(vector,float,int,text,uuid) to authenticated;
reset search_path;
notify pgrst, 'reload schema';

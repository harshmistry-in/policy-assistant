create table public.conversations (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null default auth.uid() references public.profiles(id) on delete cascade,
    title text not null,
    created_at timestamptz not null default now()
);

create table public.messages (
    id uuid primary key default gen_random_uuid(),
    conversation_id uuid not null references public.conversations(id) on delete cascade,
    role text not null check (role in ('user', 'assistant')),
    content text not null,
    sources jsonb not null default '[]',
    -- A single insert can give both messages the same timestamp.
    position bigint generated always as identity,
    created_at timestamptz not null default now()
);

create index conversations_owner_idx on public.conversations(user_id, created_at desc);
create index messages_order_idx on public.messages(conversation_id, position);
alter table public.conversations enable row level security;
alter table public.messages enable row level security;
revoke all on public.conversations, public.messages from public, anon, authenticated;
grant select, insert on public.conversations, public.messages to authenticated;

create policy "Own conversations" on public.conversations
for all to authenticated using (user_id = (select auth.uid()))
with check (user_id = (select auth.uid()));

-- The same ownership test applies to reads and inserts, even for admins.
create policy "Own messages" on public.messages
for all to authenticated using (
    exists (select 1 from public.conversations c
            where c.id = conversation_id and c.user_id = (select auth.uid()))
);
notify pgrst, 'reload schema';

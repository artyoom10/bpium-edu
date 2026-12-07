-- Run as database owner. Application connections use bpium_app, never the owner.
create schema private;
revoke all on schema private from public;
grant usage on schema private to bpium_app;
revoke create on schema public from public;

create table private.accounts (
    id uuid primary key default gen_random_uuid(),
    username text not null unique check (username ~ '^[a-z0-9_]{3,40}$'),
    password_hash text not null,
    role text not null default 'learner' check (role in ('learner', 'admin')),
    enabled boolean not null default true,
    created_at timestamptz not null default now()
);
create table private.sessions (
    token_hash text primary key check (token_hash ~ '^[a-f0-9]{64}$'),
    user_id uuid not null references private.accounts(id) on delete cascade,
    expires_at timestamptz not null default (now() + interval '30 minutes')
);
create index sessions_user_idx on private.sessions(user_id);
create index sessions_expiry_idx on private.sessions(expires_at);

create function private.register_user(p_username text, p_hash text) returns uuid
language sql security definer set search_path = '' as $$
    insert into private.accounts(username, password_hash) values (p_username, p_hash)
    returning id;
$$;
create function private.lookup_credentials(p_username text)
returns table(id uuid, password_hash text)
language sql stable security definer set search_path = '' as $$
    select id, password_hash from private.accounts where username = p_username and enabled;
$$;
create function private.create_session(p_user_id uuid, p_hash text) returns void
language plpgsql security definer set search_path = '' as $$
begin
    delete from private.sessions where expires_at <= now();
    insert into private.sessions(user_id, token_hash)
        select id, p_hash from private.accounts where id = p_user_id and enabled;
end;
$$;
create function private.resolve_session(p_hash text)
returns table(id uuid, username text, role text)
language sql stable security definer set search_path = '' as $$
    select a.id, a.username, a.role from private.accounts a
    join private.sessions s on s.user_id = a.id
    where s.token_hash = p_hash and s.expires_at > now() and a.enabled;
$$;
create function private.revoke_session(p_hash text) returns void
language sql security definer set search_path = '' as $$
    delete from private.sessions where token_hash = p_hash;
$$;
create function private.actor_id() returns uuid
language sql stable set search_path = '' as $$
    select nullif(current_setting('app.user_id', true), '')::uuid;
$$;
create function private.is_admin() returns boolean
language sql stable security definer set search_path = '' as $$
    select exists (
        select 1 from private.accounts
        where id = private.actor_id() and role = 'admin' and enabled
    );
$$;
revoke all on all tables in schema private from public, bpium_app;
revoke all on all functions in schema private from public;
grant execute on all functions in schema private to bpium_app;

create table public.courses (
    id uuid primary key default gen_random_uuid(),
    slug text not null unique check (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    title text not null check (char_length(title) between 1 and 200),
    description text not null default '' check (char_length(description) <= 5000),
    published boolean not null default false,
    created_at timestamptz not null default now()
);
create table public.topics (
    id uuid primary key default gen_random_uuid(),
    course_id uuid not null references public.courses(id),
    title text not null check (char_length(title) between 1 and 200),
    position integer not null check (position >= 0),
    body text not null default '' check (char_length(body) <= 100000),
    source_url text,
    verified_at date,
    published boolean not null default false,
    unique(course_id, position),
    check (not published or (source_url is not null and verified_at is not null))
);
create table public.competencies (
    id uuid primary key default gen_random_uuid(),
    topic_id uuid not null references public.topics(id),
    code text not null unique,
    title text not null check (char_length(title) between 1 and 200)
);
create table public.skill_progress (
    user_id uuid not null references private.accounts(id) on delete cascade,
    competency_id uuid not null references public.competencies(id),
    mastery numeric(5,4) not null default 0 check (mastery between 0 and 1),
    attempts integer not null default 0 check (attempts >= 0),
    updated_at timestamptz not null default now(),
    primary key(user_id, competency_id)
);
create index competencies_topic_idx on public.competencies(topic_id);
create index skill_progress_competency_idx on public.skill_progress(competency_id);

alter table public.courses enable row level security;
alter table public.courses force row level security;
alter table public.topics enable row level security;
alter table public.topics force row level security;
alter table public.competencies enable row level security;
alter table public.competencies force row level security;
alter table public.skill_progress enable row level security;
alter table public.skill_progress force row level security;
grant select on public.skill_progress to bpium_app;
grant select, insert, update, delete on public.courses, public.topics,
    public.competencies to bpium_app;

create policy courses_read on public.courses for select to bpium_app
using ((private.actor_id() is not null and published) or (select private.is_admin()));
create policy courses_admin on public.courses for all to bpium_app
using ((select private.is_admin())) with check ((select private.is_admin()));
create policy topics_read on public.topics for select to bpium_app using (
    (select private.is_admin()) or (
        private.actor_id() is not null and published and exists (
            select 1 from public.courses c where c.id = course_id and c.published
        )
    )
);
create policy topics_admin on public.topics for all to bpium_app
using ((select private.is_admin())) with check ((select private.is_admin()));
create policy competencies_read on public.competencies for select to bpium_app using (
    (select private.is_admin()) or exists (
        select 1 from public.topics t join public.courses c on c.id = t.course_id
        where t.id = topic_id and t.published and c.published
    )
);
create policy competencies_admin on public.competencies for all to bpium_app
using ((select private.is_admin())) with check ((select private.is_admin()));
create policy progress_read on public.skill_progress for select to bpium_app
using (user_id = (select private.actor_id()) or (select private.is_admin()));
-- No client score writes. Trusted grading and attempt recording are next (T03/T07).

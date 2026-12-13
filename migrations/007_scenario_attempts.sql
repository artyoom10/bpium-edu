create table public.scenario_attempts (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null references private.accounts(id),
    request_id uuid not null,
    mode text not null check (mode in ('fill','configure','order','connect','repair','build')),
    graph jsonb not null check (jsonb_typeof(graph)='object'),
    checks jsonb not null check (jsonb_typeof(checks)='object'),
    score integer not null check (score between 0 and 8),
    created_at timestamptz not null default now(),
    unique (user_id, request_id)
);
create index scenario_user_date_idx on public.scenario_attempts(user_id,created_at desc,id);
alter table public.scenario_attempts enable row level security;
alter table public.scenario_attempts force row level security;
grant select on public.scenario_attempts to bpium_app;
grant insert(user_id,request_id,mode,graph,checks,score) on public.scenario_attempts to bpium_app;
create policy scenario_read on public.scenario_attempts for select to bpium_app
    using (user_id=(select private.actor_id()));
create policy scenario_insert on public.scenario_attempts for insert to bpium_app
    with check (user_id=(select private.actor_id()));

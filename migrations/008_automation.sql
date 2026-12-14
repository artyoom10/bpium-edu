create table public.automation_attempts (
    user_id uuid not null references private.accounts(id),
    request_id uuid not null,
    skill text not null check (length(skill) between 1 and 40),
    answer_hash text not null check (length(answer_hash)=64),
    passed boolean not null,
    created_at timestamptz not null default now(),
    primary key(user_id,request_id)
);
alter table public.automation_attempts enable row level security;
alter table public.automation_attempts force row level security;
grant select on public.automation_attempts to bpium_app;
grant insert(user_id,request_id,skill,answer_hash,passed)
    on public.automation_attempts to bpium_app;
create policy automation_read on public.automation_attempts for select to bpium_app
    using (user_id=(select private.actor_id()));
create policy automation_insert on public.automation_attempts for insert to bpium_app
    with check (user_id=(select private.actor_id()));

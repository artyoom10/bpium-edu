create table public.tasks (
    id uuid primary key default gen_random_uuid(),
    topic_id uuid not null references public.topics(id),
    competency_id uuid not null references public.competencies(id),
    task_type text not null default 'multiple_choice' check (task_type='multiple_choice'),
    prompt text not null check (char_length(prompt) between 1 and 2000),
    options jsonb not null check (jsonb_typeof(options)='array' and jsonb_array_length(options) between 2 and 8),
    verification_status text not null default 'DRAFT'
        check (verification_status in ('DRAFT','REVIEWED','APPROVED','REJECTED')),
    source_url text not null,
    verified_at date not null,
    position integer not null default 0
);
create table private.answer_keys (
    task_id uuid primary key references public.tasks(id),
    correct_index integer not null check (correct_index between 0 and 7),
    explanation text not null
);
create table public.task_attempts (
    id uuid primary key default gen_random_uuid(),
    attempt_no bigint generated always as identity,
    request_id uuid not null,
    user_id uuid not null references private.accounts(id),
    task_id uuid not null references public.tasks(id),
    answer_index integer not null,
    score integer not null check (score in (0,1)),
    prompt text not null,
    selected_option text not null,
    correct_option text not null,
    feedback text not null,
    source_url text not null,
    created_at timestamptz not null default now(),
    unique(user_id,request_id)
);
create index tasks_topic_idx on public.tasks(topic_id);
create index tasks_competency_idx on public.tasks(competency_id);
create index attempts_user_task_idx on public.task_attempts(user_id,task_id,attempt_no desc);
alter table public.tasks enable row level security;
alter table public.tasks force row level security;
alter table public.task_attempts enable row level security;
alter table public.task_attempts force row level security;
grant select on public.tasks,public.task_attempts to bpium_app;
create policy tasks_read on public.tasks for select to bpium_app using (
    (select private.is_admin()) or (
        verification_status='APPROVED' and exists (
            select 1 from public.topics t join public.courses c on c.id=t.course_id
            where t.id=topic_id and t.published and c.published
        )
    )
);
create policy attempts_read on public.task_attempts for select to bpium_app
using (user_id=(select private.actor_id()) or (select private.is_admin()));

create function private.submit_answer(p_task uuid,p_answer integer,p_request uuid)
returns public.task_attempts
language plpgsql security definer set search_path='' as $$
declare
    actor uuid := private.actor_id();
    question public.tasks;
    answer private.answer_keys;
    previous public.task_attempts;
    result public.task_attempts;
begin
    if actor is null or not exists(select 1 from private.accounts where id=actor and enabled) then
        raise insufficient_privilege;
    end if;
    perform pg_advisory_xact_lock(hashtextextended(actor::text||p_request::text,0));
    select * into previous from public.task_attempts where user_id=actor and request_id=p_request;
    if found then
        if previous.task_id<>p_task or previous.answer_index<>p_answer then
            raise exception 'Idempotency key already used' using errcode='22023';
        end if;
        return previous;
    end if;
    select q.* into question from public.tasks q
    join public.topics t on t.id=q.topic_id join public.courses c on c.id=t.course_id
    where q.id=p_task and q.verification_status='APPROVED' and t.published and c.published;
    if not found then
        raise no_data_found;
    end if;
    if p_answer<0 or p_answer>=jsonb_array_length(question.options) then
        raise exception 'Invalid answer index' using errcode='22023';
    end if;
    select * into strict answer from private.answer_keys where task_id=p_task;
    if answer.correct_index>=jsonb_array_length(question.options) then
        raise exception 'Invalid task key' using errcode='22023';
    end if;
    -- Serialize a learner's updates to one competency across different tasks.
    perform pg_advisory_xact_lock(hashtextextended(actor::text||question.competency_id::text,1));
    insert into public.task_attempts(
        request_id,user_id,task_id,answer_index,score,prompt,selected_option,correct_option,feedback,source_url
    ) values (
        p_request,actor,p_task,p_answer,(p_answer=answer.correct_index)::integer,question.prompt,
        question.options->>p_answer,question.options->>answer.correct_index,
        answer.explanation,question.source_url
    ) returning * into result;
    insert into public.skill_progress(user_id,competency_id,mastery,attempts,updated_at)
    select actor,question.competency_id,
        coalesce((select avg(coalesce(last_answer.score,0))
            from public.tasks q join public.topics t on t.id=q.topic_id
            join public.courses c on c.id=t.course_id
            left join lateral (
                select a.score from public.task_attempts a
                where a.user_id=actor and a.task_id=q.id order by a.attempt_no desc limit 1
            ) last_answer on true
            where q.competency_id=question.competency_id and q.verification_status='APPROVED'
                and t.published and c.published),0),
        (select count(*) from public.task_attempts a join public.tasks q on q.id=a.task_id
            where a.user_id=actor and q.competency_id=question.competency_id),now()
    on conflict(user_id,competency_id) do update set
        mastery=excluded.mastery,attempts=excluded.attempts,updated_at=excluded.updated_at;
    return result;
end;
$$;
revoke all on function private.submit_answer(uuid,integer,uuid) from public;
grant execute on function private.submit_answer(uuid,integer,uuid) to bpium_app;

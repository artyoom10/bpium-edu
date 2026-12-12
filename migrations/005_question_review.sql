-- Drafts and answer keys are never readable through learner policies.
create table private.question_reviews (
    id uuid primary key default gen_random_uuid(),
    competency_id uuid not null references public.competencies(id),
    original jsonb not null,
    question jsonb not null,
    model text not null,
    revision text not null,
    prompt_version text not null,
    difficulty integer not null check (difficulty between 1 and 5),
    source_url text not null,
    verified_at date not null,
    material_hash text not null,
    status text not null default 'DRAFT'
        check (status in ('DRAFT','REVIEWED','APPROVED','REJECTED')),
    created_by uuid not null default private.actor_id() references private.accounts(id),
    reviewed_by uuid references private.accounts(id),
    decided_by uuid references private.accounts(id),
    created_at timestamptz not null default now(),
    reviewed_at timestamptz,
    decided_at timestamptz,
    review_note text,
    decision_note text,
    task_id uuid unique references public.tasks(id),
    check ((status='APPROVED')=(task_id is not null))
);
create index question_reviews_queue_idx on private.question_reviews(status,created_at desc);
alter table private.question_reviews enable row level security;
alter table private.question_reviews force row level security;
grant select on private.question_reviews to bpium_app;
grant insert(competency_id,original,question,model,revision,prompt_version,difficulty,
    source_url,verified_at,material_hash) on private.question_reviews to bpium_app;
create policy reviews_read on private.question_reviews for select to bpium_app
using ((select private.is_admin()));
create policy reviews_insert on private.question_reviews for insert to bpium_app
with check ((select private.is_admin()) and status='DRAFT' and original=question);

create function private.material_hash(t public.topics)
returns text language sql stable set search_path='' as $$
    select encode(sha256(convert_to(jsonb_build_array(t.id,t.course_id,t.title,t.body,
        t.source_url,t.verified_at)::text,'UTF8')),'hex');
$$;
revoke all on function private.material_hash(public.topics) from public;
grant execute on function private.material_hash(public.topics) to bpium_app;

create function private.decide_question(
    p_id uuid,p_expected text,p_next text,p_note text,p_question jsonb
) returns private.question_reviews
language plpgsql security definer set search_path='' as $$
declare
    r private.question_reviews;
    topic public.topics;
    new_task uuid;
begin
    if not private.is_admin() then raise insufficient_privilege; end if;
    select * into strict r from private.question_reviews where id=p_id for update;
    if r.status<>p_expected or r.status not in ('DRAFT','REVIEWED') then
        raise exception 'Decision stale' using errcode='40001';
    end if;
    if btrim(coalesce(p_note,''))='' or char_length(p_note)>500 then
        raise exception 'Missing reason' using errcode='22023';
    end if;
    if p_next='REJECTED' then
        update private.question_reviews set status=p_next,decision_note=p_note,
            decided_by=private.actor_id(),decided_at=now() where id=p_id returning * into r;
        return r;
    end if;
    select t.* into strict topic from public.topics t
        join public.competencies k on k.topic_id=t.id join public.courses c on c.id=t.course_id
        where k.id=r.competency_id and t.published and c.published for update of t for share of c,k;
    if r.material_hash<>private.material_hash(topic) then
        raise exception 'Material changed' using errcode='40001';
    end if;
    if p_next='REVIEWED' and r.status='DRAFT' and p_question is not null then
        update private.question_reviews set status=p_next,review_note=p_note,
            reviewed_by=private.actor_id(),reviewed_at=now(),question=p_question
            where id=p_id returning * into r;
        return r;
    end if;
    if p_next<>'APPROVED' or r.status<>'REVIEWED' or p_question is not null then
        raise exception 'Invalid transition' using errcode='22023';
    end if;
    if exists (select 1 from public.tasks where topic_id=topic.id
               and verification_status='APPROVED'
               and lower(prompt collate pg_c_utf8)=lower((r.question->>'prompt') collate pg_c_utf8))
       or (select count(*) from public.tasks where topic_id=topic.id
           and verification_status='APPROVED')>=100 then
        raise exception 'Question already exists or topic is full' using errcode='23505';
    end if;
    insert into public.tasks(topic_id,competency_id,prompt,options,verification_status,
        source_url,verified_at,position)
    select topic.id,r.competency_id,r.question->>'prompt',r.question->'options','APPROVED',
        topic.source_url,topic.verified_at,coalesce(max(q.position),-1)+1
        from public.tasks q where q.topic_id=topic.id returning id into new_task;
    insert into private.answer_keys(task_id,correct_index,explanation)
    values(new_task,(r.question->>'correct_index')::integer,r.question->>'explanation');
    update private.question_reviews set status=p_next,decision_note=p_note,
        decided_by=private.actor_id(),decided_at=now(),task_id=new_task
        where id=p_id returning * into r;
    return r;
end;
$$;
revoke all on function private.decide_question(uuid,text,text,text,jsonb) from public;
grant execute on function private.decide_question(uuid,text,text,text,jsonb) to bpium_app;

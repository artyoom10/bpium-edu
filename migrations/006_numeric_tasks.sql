-- Extend the choice-only constraints atomically, retaining every existing row.
alter table public.tasks
    drop constraint tasks_task_type_check,
    drop constraint tasks_options_check,
    add constraint task_response_format check (
        jsonb_typeof(options)='array' and (
            (task_type='multiple_choice' and jsonb_array_length(options) between 2 and 8)
            or (task_type='numeric' and options='[]'::jsonb)
        )
    );
alter table private.answer_keys
    alter column correct_index drop not null,
    add column correct_value integer,
    add constraint exactly_one_key check (num_nonnulls(correct_index,correct_value)=1);
alter table public.task_attempts
    alter column answer_index drop not null,
    add column answer_value integer,
    add constraint exactly_one_response check (num_nonnulls(answer_index,answer_value)=1);

create function private.submit_task(p_task uuid,p_answer integer,p_value integer,p_request uuid)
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
        if previous.task_id is distinct from p_task
           or previous.answer_index is distinct from p_answer
           or previous.answer_value is distinct from p_value then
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
    select * into strict answer from private.answer_keys where task_id=p_task;
    if question.task_type='numeric' then
        if p_value is null or p_answer is not null or answer.correct_value is null then
            raise exception 'Expected numeric value' using errcode='22023';
        end if;
    elsif p_value is not null or p_answer is null or p_answer<0
          or p_answer>=jsonb_array_length(question.options) or answer.correct_index is null
          or answer.correct_index>=jsonb_array_length(question.options) then
        raise exception 'Invalid answer index' using errcode='22023';
    end if;
    -- Serialize a learner's updates to one competency across different tasks.
    perform pg_advisory_xact_lock(hashtextextended(actor::text||question.competency_id::text,1));
    insert into public.task_attempts(
        request_id,user_id,task_id,answer_index,answer_value,score,prompt,selected_option,correct_option,feedback,source_url
    ) values (
        p_request,actor,p_task,p_answer,p_value,
        coalesce(p_value=answer.correct_value,p_answer=answer.correct_index)::integer,
        question.prompt,
        coalesce(p_value::text,question.options->>p_answer),
        coalesce(answer.correct_value::text,question.options->>answer.correct_index),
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
revoke all on function private.submit_task(uuid,integer,integer,uuid) from public;
grant execute on function private.submit_task(uuid,integer,integer,uuid) to bpium_app;

-- Keep the previous callable for existing clients. It cannot answer numeric tasks.
create or replace function private.submit_answer(p_task uuid,p_answer integer,p_request uuid)
returns public.task_attempts
language sql security invoker set search_path='' as $$
    select * from private.submit_task(p_task,p_answer,null,p_request);
$$;

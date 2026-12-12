-- Derived search data only. Original materials, attempts and users are preserved.
create table public.material_chunks (
    id uuid primary key default gen_random_uuid(),
    topic_id uuid not null references public.topics(id),
    position integer not null,
    title text not null,
    content text not null check (char_length(content) between 1 and 700),
    search_vector tsvector generated always as (
        setweight(to_tsvector('russian'::regconfig,title),'A') ||
        setweight(to_tsvector('russian'::regconfig,content),'B')
    ) stored,
    unique(topic_id,position)
);
create index material_chunks_search_idx on public.material_chunks using gin(search_vector);
alter table public.material_chunks enable row level security;
alter table public.material_chunks force row level security;
grant select on public.material_chunks to bpium_app;
create policy material_chunks_read on public.material_chunks for select to bpium_app using (
    private.actor_id() is not null and exists (
        select 1 from public.topics t join public.courses c on c.id=t.course_id
        where t.id=topic_id and t.published and c.published
            and t.source_url is not null and t.verified_at is not null
    )
);

create function private.split_material(body text)
returns table(chunk_position integer,content text)
language plpgsql immutable set search_path='' as $$
declare
    paragraph text;
    word text;
    buffer text := '';
begin
    chunk_position := 0;
    foreach paragraph in array regexp_split_to_array(body,E'\n[[:space:]]*\n') loop
        foreach word in array regexp_split_to_array(paragraph,'[[:space:]]+') loop
            if word='' then continue; end if;
            if char_length(buffer)+char_length(word)+1>700 and buffer<>'' then
                content := buffer; return next;
                chunk_position := chunk_position+1; buffer := '';
            end if;
            -- Bound unusual long tokens too (e.g. pasted identifiers).
            while char_length(word)>700 loop
                content := left(word,700); return next;
                chunk_position := chunk_position+1; word := substr(word,701);
            end loop;
            buffer := concat_ws(' ',nullif(buffer,''),word);
        end loop;
        if buffer<>'' then
            content := buffer; return next;
            chunk_position := chunk_position+1; buffer := '';
        end if;
    end loop;
end;
$$;
revoke all on function private.split_material(text) from public;

create function private.refresh_material_chunks()
returns trigger language plpgsql security definer set search_path='' as $$
begin
    delete from public.material_chunks where topic_id=new.id;
    insert into public.material_chunks(topic_id,position,title,content)
    select new.id,s.chunk_position,new.title,s.content from private.split_material(new.body) s;
    return new;
end;
$$;
revoke all on function private.refresh_material_chunks() from public;
create trigger topics_search_refresh after insert or update of title,body on public.topics
for each row execute function private.refresh_material_chunks();
insert into public.material_chunks(topic_id,position,title,content)
select t.id,s.chunk_position,t.title,s.content
from public.topics t cross join lateral private.split_material(t.body) s;

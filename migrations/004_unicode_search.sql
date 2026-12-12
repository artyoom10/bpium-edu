-- The portable Windows cluster uses locale C, which folds ASCII only.
-- Normalize Unicode case and quotation marks before the Russian stemmer.
create function public.search_normalize(value text) returns text
language sql immutable strict parallel safe set search_path='' as $$
    select translate(lower(value collate pg_catalog.pg_c_utf8), '«»“”', '    ')
$$;
alter table public.material_chunks alter column search_vector set expression as (
    setweight(to_tsvector('russian'::regconfig,public.search_normalize(title)),'A') ||
    setweight(to_tsvector('russian'::regconfig,public.search_normalize(content)),'B')
);

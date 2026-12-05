-- Fitwell designer community · run once in Supabase → SQL Editor → New query → Run.
-- Demo setup: anyone can read, post, like, follow and comment with a display name (no sign-in yet).
create table if not exists posts (id text primary key, handle text not null, name text not null, items jsonb not null default '[]', line text, photo text, created_at timestamptz not null default now());
create table if not exists likes (post_id text not null, handle text not null, created_at timestamptz not null default now(), primary key (post_id, handle));
create table if not exists follows (follower text not null, followee text not null, created_at timestamptz not null default now(), primary key (follower, followee));
create table if not exists comments (id bigserial primary key, post_id text not null, handle text not null, body text not null check (length(body) <= 500), created_at timestamptz not null default now());

alter table posts enable row level security;
alter table likes enable row level security;
alter table follows enable row level security;
alter table comments enable row level security;

drop policy if exists "read posts" on posts;       create policy "read posts" on posts for select using (true);
drop policy if exists "add posts" on posts;        create policy "add posts" on posts for insert with check (length(name) <= 80 and (photo is null or length(photo) < 400000));
drop policy if exists "read likes" on likes;       create policy "read likes" on likes for select using (true);
drop policy if exists "add likes" on likes;        create policy "add likes" on likes for insert with check (true);
drop policy if exists "remove likes" on likes;     create policy "remove likes" on likes for delete using (true);
drop policy if exists "read follows" on follows;   create policy "read follows" on follows for select using (true);
drop policy if exists "add follows" on follows;    create policy "add follows" on follows for insert with check (true);
drop policy if exists "remove follows" on follows; create policy "remove follows" on follows for delete using (true);
drop policy if exists "read comments" on comments; create policy "read comments" on comments for select using (true);
drop policy if exists "add comments" on comments;  create policy "add comments" on comments for insert with check (true);

-- New Supabase projects do not give the public (anon) role access to new tables: allow exactly what the site needs.
grant usage on schema public to anon;
grant select, insert on posts to anon;
grant select, insert, delete on likes to anon;
grant select, insert, delete on follows to anon;
grant select, insert on comments to anon;
grant usage, select on sequence comments_id_seq to anon;

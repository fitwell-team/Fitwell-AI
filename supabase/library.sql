-- Fitwell · My library with accounts. Run once in Supabase → SQL Editor → New query → Run.
-- Each signed-in user sees and changes only their own items (row level security on auth.uid()).
-- Pictures are stored inside the row as a small JPEG (max ~512 px), so no storage bucket is needed.

create table if not exists library_items (
  user_id    uuid not null default auth.uid() references auth.users (id) on delete cascade,
  id         text not null,                       -- 'img:…' a saved picture, 'tex:…' a library texture, 'p:…' a product
  state      text not null check (state in ('saved', 'rejected')),
  item       jsonb not null,                      -- name, picture, AI reading, estimates, closest products, source
  updated_at timestamptz not null default now(),
  primary key (user_id, id),
  check (length(item::text) < 600000)
);

alter table library_items enable row level security;

drop policy if exists "own items: read"   on library_items; create policy "own items: read"   on library_items for select using (auth.uid() = user_id);
drop policy if exists "own items: add"    on library_items; create policy "own items: add"    on library_items for insert with check (auth.uid() = user_id);
drop policy if exists "own items: change" on library_items; create policy "own items: change" on library_items for update using (auth.uid() = user_id) with check (auth.uid() = user_id);
drop policy if exists "own items: remove" on library_items; create policy "own items: remove" on library_items for delete using (auth.uid() = user_id);

-- signed-in users only; the public (anon) role gets nothing on this table
revoke all on library_items from anon;
grant select, insert, update, delete on library_items to authenticated;

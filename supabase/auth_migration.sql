-- Run once in Supabase SQL Editor, after schema.sql. Safe to run again.

alter table conversations   add column if not exists user_id uuid references auth.users(id) on delete cascade;
alter table notes           add column if not exists user_id uuid references auth.users(id) on delete cascade;
alter table saved_responses add column if not exists user_id uuid references auth.users(id) on delete cascade;

create index if not exists conversations_user_idx   on conversations (user_id, updated_at desc);
create index if not exists notes_user_idx           on notes (user_id, updated_at desc);
create index if not exists saved_responses_user_idx on saved_responses (user_id, created_at desc);

-- One settings/profile row per user (replaces the single-row "settings" table)
create table if not exists user_settings (
  user_id       uuid primary key references auth.users(id) on delete cascade,
  name          text not null default '',
  about         text not null default '',
  answer_style  text not null default 'Bullet points',
  code_language text not null default 'Python'
);
alter table user_settings enable row level security;
grant select, insert, update, delete on user_settings to service_role;

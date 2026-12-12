-- Run once in Supabase: SQL Editor -> New query -> paste -> Run

create table if not exists conversations (
  id          uuid primary key default gen_random_uuid(),
  title       text not null default 'New chat',
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create table if not exists messages (
  id              bigint generated always as identity primary key,
  conversation_id uuid not null references conversations(id) on delete cascade,
  role            text not null check (role in ('user', 'assistant')),
  content         text not null,
  created_at      timestamptz not null default now()
);
create index if not exists messages_conversation_idx on messages (conversation_id, id);

create table if not exists notes (
  id          uuid primary key default gen_random_uuid(),
  title       text not null,
  content     text not null default '',
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now()
);

create table if not exists feedback (
  message_id  bigint primary key references messages(id) on delete cascade,
  rating      text not null check (rating in ('like', 'dislike')),
  created_at  timestamptz not null default now()
);

-- A saved response keeps its own copy of the text, so it survives chat deletion
create table if not exists saved_responses (
  id          uuid primary key default gen_random_uuid(),
  message_id  bigint unique references messages(id) on delete set null,
  content     text not null,
  created_at  timestamptz not null default now()
);

-- Single-user app: one row holds both profile and preferences
create table if not exists settings (
  id            int primary key default 1 check (id = 1),
  name          text not null default '',
  about         text not null default '',
  answer_style  text not null default 'Bullet points',
  code_language text not null default 'Python'
);
insert into settings (id) values (1) on conflict (id) do nothing;

-- Lock the tables: only the backend (secret key -> service_role) can use them
alter table conversations   enable row level security;
alter table messages        enable row level security;
alter table notes           enable row level security;
alter table feedback        enable row level security;
alter table saved_responses enable row level security;
alter table settings        enable row level security;

grant select, insert, update, delete
  on conversations, messages, notes, feedback, saved_responses, settings
  to service_role;

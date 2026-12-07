-- ============================================================================
-- Boardroom of Devil's Advocates (v3 Capstone) — Supabase PostgreSQL Schema
-- Run this script in your Supabase Dashboard -> SQL Editor.
-- ============================================================================

create extension if not exists "pgcrypto";

-- 1. User Profiles & Role-Based Access Control (RBAC: analyst | admin)
create table if not exists public.profiles (
    id uuid primary key,
    email text unique not null,
    full_name text not null default '',
    role text not null default 'analyst' check (role in ('analyst', 'admin')),
    created_at timestamptz not null default now()
);

-- 2. Characters (Starter Roster + User Custom Critics + Favourites)
create table if not exists public.characters (
    id uuid primary key default gen_random_uuid(),
    user_id uuid null references public.profiles(id) on delete set null,
    slug text unique not null,
    name text not null,
    lens text not null,
    system_instructions text not null,
    is_favourite boolean not null default false,
    is_custom boolean not null default false,
    created_at timestamptz not null default now()
);

-- 3. Debate Sessions (Full CRUD + Scorecard + Fact-Checks)
create table if not exists public.debate_sessions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid null references public.profiles(id) on delete set null,
    user_email text not null default '',
    doc_name text not null,
    pdf_storage_path text not null default '',
    selected_personas jsonb not null default '[]'::jsonb,
    scorecard_json jsonb not null default '{}'::jsonb,
    fact_checks_json jsonb not null default '{}'::jsonb,
    verdict text not null default '',
    rewritten_section text not null default '',
    created_at timestamptz not null default now()
);

-- 4. Debate Messages (Round 1 & Round 2 Transcripts + Citations)
create table if not exists public.debate_messages (
    id uuid primary key default gen_random_uuid(),
    session_id uuid not null references public.debate_sessions(id) on delete cascade,
    round_number integer not null,
    speaker text not null,
    target text not null default '',
    content text not null,
    citations_json jsonb not null default '[]'::jsonb,
    created_at timestamptz not null default now()
);

create index if not exists idx_characters_user_id on public.characters(user_id);
create index if not exists idx_sessions_user_id on public.debate_sessions(user_id);
create index if not exists idx_messages_session_id on public.debate_messages(session_id);

-- 5. Storage Bucket for Uploaded Briefing PDFs
insert into storage.buckets (id, name, public)
values ('pitch-pdfs', 'pitch-pdfs', false)
on conflict (id) do nothing;

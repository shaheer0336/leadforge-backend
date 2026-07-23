-- LeadForge AI - Module 02 schema (Supabase/PostgreSQL)
-- Source of truth: plan.md + doc/agents.md

create extension if not exists "pgcrypto";
create extension if not exists "citext";

-- ============================================================================
-- Core identity and tenancy
-- ============================================================================

create table if not exists clients (
    id uuid primary key default gen_random_uuid(),
    name text not null,
    slug text unique,
    contact_email citext unique,
    is_active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists users (
    id uuid primary key default gen_random_uuid(),
    email citext not null unique,
    full_name text,
    role text not null check (role in ('admin', 'client')),
    client_id uuid references clients(id) on delete set null,
    is_active boolean not null default true,
    last_login_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- ============================================================================
-- Verticals and leads
-- ============================================================================

create table if not exists verticals (
    id uuid primary key default gen_random_uuid(),
    client_id uuid not null references clients(id) on delete cascade,
    name text,
    skills text not null,
    service_type text not null,
    target_location text not null,
    target_niche text not null,
    strategy_json jsonb,
    created_by uuid references users(id) on delete set null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists leads (
    id uuid primary key default gen_random_uuid(),
    client_id uuid not null references clients(id) on delete cascade,
    vertical_id uuid references verticals(id) on delete set null,
    company_name text not null,
    contact_name text,
    email citext,
    domain text,
    website text,
    location text,
    source text,
    phone text,
    rating numeric(3, 1),
    place_id text,

    -- Module 02 required lead intelligence fields
    score integer,
    confidence text,
    is_hot boolean not null default false,
    is_duplicate boolean not null default false,
    duplicate_of_id uuid references leads(id) on delete set null,
    status text not null default 'new',
    reason text,

    -- Future modules (kept nullable for forward compatibility)
    relevance_score integer,
    relevance_reason text,
    final_score numeric(5,2),

    approved_at timestamptz,
    queued_at timestamptz,
    rejected_at timestamptz,
    sent_at timestamptz,
    replied_at timestamptz,
    converted_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),

    constraint leads_status_check check (
        status in ('new', 'approved', 'queued', 'rejected', 'sent', 'replied', 'converted')
    ),
    constraint leads_score_check check (score is null or score between 0 and 10)
);

-- Enforces dedup key for non-null contact records: (client_id + domain + email)
create unique index if not exists uq_leads_client_domain_email
    on leads(client_id, domain, email)
    where domain is not null and email is not null;

create unique index if not exists uq_leads_client_email
    on leads(client_id, email)
    where email is not null;

-- ============================================================================
-- Job tracking
-- ============================================================================

create table if not exists jobs (
    id uuid primary key default gen_random_uuid(),
    client_id uuid not null references clients(id) on delete cascade,
    vertical_id uuid references verticals(id) on delete set null,
    triggered_by uuid references users(id) on delete set null,
    job_type text not null default 'lead_generation',
    status text not null default 'pending',
    leads_found integer not null default 0,
    leads_processed integer not null default 0,
    error_message text,
    summary jsonb,
    started_at timestamptz,
    completed_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),

    constraint jobs_status_check check (status in ('pending', 'running', 'completed', 'failed')),
    constraint jobs_leads_found_check check (leads_found >= 0),
    constraint jobs_leads_processed_check check (leads_processed >= 0)
);

-- ============================================================================
-- Module 08 — raw scan rows (Tab 1 on /leads)
-- ============================================================================

create table if not exists discovered_businesses (
    id uuid primary key default gen_random_uuid(),
    client_id uuid not null references clients(id) on delete cascade,
    vertical_id uuid references verticals(id) on delete set null,
    job_id uuid not null references jobs(id) on delete cascade,
    company_name text not null,
    contact_name text,
    email citext,
    phone text,
    domain text,
    website text,
    location text,
    rating numeric(3, 1),
    place_id text,
    source text not null,
    search_query text,
    promoted_to_lead_id uuid references leads(id) on delete set null,
    created_at timestamptz not null default now()
);

create index if not exists idx_discovered_client_id on discovered_businesses(client_id);
create index if not exists idx_discovered_vertical_id on discovered_businesses(vertical_id);
create index if not exists idx_discovered_job_id on discovered_businesses(job_id);
create index if not exists idx_discovered_created_at on discovered_businesses(created_at desc);

create unique index if not exists uq_discovered_job_place_id
    on discovered_businesses(job_id, place_id)
    where place_id is not null;

-- ============================================================================
-- Email templates and logging
-- ============================================================================

create table if not exists email_templates (
    id uuid primary key default gen_random_uuid(),
    client_id uuid not null references clients(id) on delete cascade,
    vertical_id uuid references verticals(id) on delete cascade,
    name text not null,
    subject_template text not null,
    body_template text not null,
    is_active boolean not null default true,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists email_logs (
    id uuid primary key default gen_random_uuid(),
    client_id uuid not null references clients(id) on delete cascade,
    lead_id uuid references leads(id) on delete set null,
    template_id uuid references email_templates(id) on delete set null,
    gmail_thread_id text,
    gmail_message_id text,
    subject text,
    body text not null,
    status text not null default 'draft',
    error_message text,
    sent_at timestamptz,
    replied_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),

    constraint email_logs_status_check check (
        status in ('draft', 'queued', 'sent', 'failed', 'replied')
    )
);

-- ============================================================================
-- Authentication/session controls
-- ============================================================================

create table if not exists otp_attempts (
    id uuid primary key default gen_random_uuid(),
    client_id uuid references clients(id) on delete cascade,
    user_id uuid references users(id) on delete cascade,
    email citext not null,
    otp_hash text not null,
    purpose text not null default 'login',
    attempts integer not null default 0,
    max_attempts integer not null default 5,
    is_verified boolean not null default false,
    expires_at timestamptz not null,
    verified_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists sessions (
    id uuid primary key default gen_random_uuid(),
    client_id uuid references clients(id) on delete cascade,
    user_id uuid not null references users(id) on delete cascade,
    jwt_id text not null unique,
    refresh_token_hash text,
    ip_address inet,
    user_agent text,
    is_revoked boolean not null default false,
    expires_at timestamptz not null,
    revoked_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- ============================================================================
-- Agent execution logs (required by doc/agents.md shared rules)
-- ============================================================================

create table if not exists agent_logs (
    id uuid primary key default gen_random_uuid(),
    agent_id varchar(10) not null,
    client_id uuid not null references clients(id) on delete cascade,
    vertical_id uuid references verticals(id) on delete set null,
    lead_id uuid references leads(id) on delete set null,
    input_tokens integer,
    output_tokens integer,
    latency_ms integer,
    success boolean not null default false,
    error_message text,
    created_at timestamptz not null default now()
);

-- ============================================================================
-- Performance and tenancy indexes
-- ============================================================================

create index if not exists idx_users_client_id on users(client_id);
create index if not exists idx_verticals_client_id on verticals(client_id);
create index if not exists idx_leads_client_id on leads(client_id);
create index if not exists idx_leads_vertical_id on leads(vertical_id);
create index if not exists idx_leads_status on leads(status);
create index if not exists idx_jobs_client_id on jobs(client_id);
create index if not exists idx_jobs_status on jobs(status);
create index if not exists idx_email_templates_client_id on email_templates(client_id);
create index if not exists idx_email_logs_client_id on email_logs(client_id);
create index if not exists idx_otp_attempts_email on otp_attempts(email);
create index if not exists idx_sessions_user_id on sessions(user_id);
create index if not exists idx_agent_logs_client_id on agent_logs(client_id);

